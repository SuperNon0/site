"""Tests du hub rangé en modules (cahier du panel, étape 1 : 1.1, 1.7, 2.10)."""

from __future__ import annotations

import sqlite3
from pathlib import Path

from conftest import entetes

X = {"X-Hub": "1"}
MODULES_DIR = Path(__file__).resolve().parent.parent / "hub" / "modules"


def test_chaque_module_se_charge(app):
    from hub.modules import MODULES
    charges = app.extensions["modules"]
    assert list(charges) == MODULES
    for mid in MODULES:
        assert (MODULES_DIR / mid / "LISEZMOI.md").is_file(), f"{mid} : LISEZMOI.md manquant"
        assert charges[mid].description, f"{mid} : description vide"


def test_js_des_modules_servi(client, app):
    for c in app.extensions["modules"].values():
        if c.js:
            r = client.get(f"/static/m/{c.id}/{c.id}.js")
            assert r.status_code == 200, c.id
            assert b"Hub" in r.data


def test_pages_chargent_le_js_des_modules(client, adm):
    page = client.get("/", headers=adm).get_data(as_text=True)
    assert "/static/modules.js?v=" in page and "/static/m/" not in page
    r = client.get("/static/modules.js?v=" + client.application.config["VERSION"])
    js = r.get_data(as_text=True)
    assert r.mimetype == "text/javascript" and "max-age=31536000" in r.headers["Cache-Control"]
    for mid in ("apparence", "sites", "demandes", "maj"):
        assert f"/* === {mid} === */" in js


def test_parametres_groupes_dans_l_ordre(client, adm):
    page = client.get("/parametres", headers=adm).get_data(as_text=True)
    page = page[page.index("data-encre-parametres"):]   # la page elle-même, pas le menu
    ordre = ['href="#apparence"', 'href="#compte"', 'href="#installer"', 'href="#connexions"', 'href="#avance"',
             'href="#notifications"', 'href="#maj"', 'href="#journal"', 'href="#nouveautes"', 'href="#aide"',
             'href="/deconnexion"']
    positions = [page.index(o) for o in ordre]
    assert positions == sorted(positions)
    for titre in ("Mon compte", "Ce site", "Administration"):
        assert f'<div class="reg-g">{titre}</div>' in page
    assert "data-encre-taille" in page and 'data-encre-interrupteur="contraste"' in page


def test_parametres_membre_sans_administration(client, membre):
    page = client.get("/parametres", headers=membre).get_data(as_text=True)
    assert 'href="#apparence"' in page and 'href="#aide"' in page
    for cache in ('href="#connexions"', 'href="#notifications"', 'href="#maj"', 'href="#journal"',
                  '<div class="reg-g">Administration</div>', 'href="/admin/sites"'):
        assert cache not in page


def test_ancienne_adresse_reglages(client, adm):
    r = client.get("/reglages", headers=adm)
    assert r.status_code == 301 and r.headers["Location"].endswith("/parametres")


def test_menu_construit_par_les_modules(client, adm, membre):
    a = client.get("/", headers=adm).get_data(as_text=True)
    for lien in ('href="/panel"', 'href="/admin/demandes"', 'href="/panel/acces"', 'href="/admin/journal"',
                 'href="/parametres"'):
        assert lien in a
    m = client.get("/", headers=membre).get_data(as_text=True)
    assert 'href="/parametres"' in m and 'href="/admin/' not in m


def test_statut_du_hub(client):
    r = client.get("/statut")   # ouvert : relevé comme celui d'un site
    d = r.get_json()
    assert r.status_code == 200 and d["ok"] is True and d["problemes"] == []
    assert {"site", "fichiers", "depuis_s", "disque_libre_pct"} <= set(d)


def test_apparence_confort(client, adm):
    h = {**adm, **X}
    r = client.put("/api/apparence", json={"accent": "or", "theme": "clair", "taille": "tres-grande",
                                           "contraste": "renforce", "mouvement": "reduit", "t": 1000}, headers=h)
    assert r.status_code == 200
    a = client.get("/api/apparence", headers=adm).get_json()["apparence"]
    assert (a["taille"], a["contraste"], a["mouvement"]) == ("tres-grande", "renforce", "reduit")
    # Un site encore en Encre 1.4 n'envoie que la couleur et le thème : le confort est gardé.
    client.put("/api/apparence", json={"accent": "rose", "theme": "sombre", "t": 2000}, headers=h)
    a = client.get("/api/apparence", headers=adm).get_json()["apparence"]
    assert a["accent"] == "rose" and a["taille"] == "tres-grande" and a["mouvement"] == "reduit"
    # Valeur inconnue refusée.
    assert client.put("/api/apparence", json={"accent": "rose", "theme": "sombre", "taille": "geante", "t": 3000},
                      headers=h).status_code == 422
    # Chaque personne a son choix.
    autre = entetes("autre@exemple.fr", admin=False)
    assert client.get("/api/apparence", headers=autre).get_json()["apparence"] is None


def test_apparence_base_d_avant(tmp_path, monkeypatch):
    """Une base créée avant Encre 1.5 (sans les colonnes du confort) est mise à jour au démarrage."""
    db = sqlite3.connect(tmp_path / "hub.db")
    db.executescript("CREATE TABLE apparence (email TEXT PRIMARY KEY, accent TEXT NOT NULL, theme TEXT NOT NULL,"
                     " t INTEGER NOT NULL DEFAULT 0);"
                     "INSERT INTO apparence VALUES ('noe@exemple.fr', 'rose', 'sombre', 5);")
    db.commit()
    db.close()
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    monkeypatch.setenv("PASSERELLE_CLE", "cle-de-test-" + "x" * 40)
    monkeypatch.setenv("HUB_SURVEILLANCE", "0")
    from hub import create_app
    c = create_app().test_client()
    a = c.get("/api/apparence", headers=entetes()).get_json()["apparence"]
    assert a == {"accent": "rose", "theme": "sombre", "taille": "normale", "contraste": "normal",
                 "mouvement": "normal", "t": 5}


def test_notification_essai(client, adm, membre, app, monkeypatch):
    h = {**adm, **X}
    assert client.post("/api/notifications/essai", json={"slug": "essai"}, headers={**membre, **X}).status_code == 403
    assert client.post("/api/notifications/essai", json={"slug": "essai"}, headers=h).status_code == 409  # pas réglé
    envoyes = []
    import hub.modules.notifications as N
    monkeypatch.setattr(N, "notifier", lambda slug, **v: envoyes.append((slug, v)) or True)
    client.post("/api/reglages", json={"BOTPANEL_URL": "http://192.168.0.170:8080"}, headers=h)
    r = client.post("/api/notifications/essai", json={"slug": "essai"}, headers=h)
    assert r.status_code == 200 and envoyes[0][0] == "essai" and envoyes[0][1]["qui"] == "noe@exemple.fr"
    assert client.post("/api/notifications/essai", json={"slug": "pas bon !"}, headers=h).status_code == 422


def test_version_et_nouveautes(client, adm):
    from hub.modules.version import toutes, version
    assert toutes() and version() == toutes()[0]["version"]
    page = client.get("/parametres", headers=adm).get_data(as_text=True)
    assert f"Version {version()}" in page


def test_journal_dans_parametres(client, adm, faux_authentik):
    client.post("/api/sites", json={"type": "lien", "nom": "Docs", "lien": "https://exemple.fr"}, headers={**adm, **X})
    page = client.get("/parametres", headers=adm).get_data(as_text=True)
    assert "a ajouté le site Docs" in page


def test_pages_soeurs_a_onglets(client, adm):
    """Journal, Sites et Personnes : une seule entrée du menu, les pages sœurs en onglets."""
    menu = client.get("/", headers=adm).get_data(as_text=True)
    menu = menu[menu.index('<aside class="side"'):menu.index("</aside>")]
    assert 'href="/telephone/"' not in menu          # l'appli téléphone est dans Paramètres (17/12/2026)
    for parti in ('href="/panel/alertes"', 'href="/panel/erreurs"', 'href="/admin/sites"', 'href="/admin/membres"'):
        assert parti not in menu
    for adresse, rubrique, onglets in [
            ("/admin/journal", "journal", ("/panel/alertes", "/panel/erreurs")),
            ("/panel/alertes", "journal", ("/admin/journal", "/panel/erreurs")),
            ("/admin/sites", "panel", ("/panel",))]:
        page = client.get(adresse, headers=adm).get_data(as_text=True)
        assert f'data-rubrique="{rubrique}"' in page and 'class="chips hub-onglets"' in page, adresse
        assert 'aria-current="page"' in page
        for o in onglets:
            assert f'href="{o}"' in page, (adresse, o)
    assert client.get("/admin/membres", headers=adm).headers["Location"].endswith("/panel/acces")
