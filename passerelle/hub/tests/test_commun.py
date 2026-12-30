"""Étape 3 : interface commune servie par le hub (1.2), relais des sites, fiche → site (2.2), lanceur (2.6)."""

from __future__ import annotations

import hashlib
from pathlib import Path

import pytest

from test_agents import X, bat, brancher, sans_authentik, site  # noqa: F401 (fixtures)


def test_manifeste_et_fichiers(client):
    r = client.get("/commun/v1/manifeste.json")
    assert r.status_code == 200
    m = r.get_json()
    assert m["version"] == "v1" and len(m["empreinte"]) == 16
    for f in ("commun.css", "commun.js", "rendu.js", "rendu.css", "icones.svg", "marque.json", "sw.js",
              "polices/archivo-latin.woff2"):
        assert f in m["fichiers"], f
    # Chaque fichier servi a bien l'empreinte annoncée (l'agent la vérifie avant de garder le fichier).
    for chemin, info in m["fichiers"].items():
        b = client.get(f"/commun/v1/{chemin}")
        assert b.status_code == 200, chemin
        assert hashlib.sha256(b.data).hexdigest() == info["sha256"] and len(b.data) == info["taille"]
    js = client.get("/commun/v1/commun.js")
    assert js.headers["Content-Type"].startswith("text/javascript")
    corps = js.data.decode()
    # Les deux lignes suffisent : début (apparence avant l'affichage), Encre, dessin commun, démarrage.
    assert corps.index("encre-apparence") < corps.index("encre.js — les comportements") < corps.index("window.Commun") \
        < corps.index("démarrage sur un site")
    css = client.get("/commun/v1/commun.css").data.decode()
    assert "@font-face" in css and ".cm-bandeau" in css
    # Revalidation : 304 si rien n'a changé.
    etag = js.headers["ETag"]
    assert client.get("/commun/v1/commun.js", headers={"If-None-Match": etag}).status_code == 304
    # Rien d'autre n'est servi.
    for mauvais in ("/commun/v1/../config.py", "/commun/v1/inconnu.js", "/commun/v9/manifeste.json", "/commun/x/commun.js"):
        assert client.get(mauvais).status_code == 404, mauvais


def test_polices_demandees_avec_leur_empreinte(client):
    """commun.css et commun.js demandent chaque police avec son empreinte : gardée tant qu'elle ne change pas."""
    import re
    m = client.get("/commun/v1/manifeste.json").get_json()["fichiers"]
    css = client.get("/commun/v1/commun.css").text
    demandes = re.findall(r"url\((polices/[^)?]+)(?:\?v=([0-9a-f]+))?\)", css)
    assert demandes and all(v and m[p]["sha256"].startswith(v) for p, v in demandes)
    p, v = next(d for d in demandes if d[0] == "polices/archivo-latin.woff2")
    assert f'"/commun/v1/{p}?v={v}"' in client.get("/commun/v1/commun.js").text      # la même adresse, sinon prise deux fois
    assert "immutable" in client.get(f"/commun/v1/{p}?v={v}").headers["Cache-Control"]
    assert client.get(f"/commun/v1/{p}?v={'0' * 16}").headers["Cache-Control"] == "no-cache"
    assert client.get(f"/commun/v1/{p}?v={v[:4]}").headers["Cache-Control"] == "no-cache"


def test_changement_de_couleur_change_l_empreinte(client, monkeypatch, tmp_path):
    """Une couleur changée dans Encre → nouvelle empreinte → les agents copient (1.2)."""
    from hub.modules import commun
    faux = tmp_path / "encre"
    faux.mkdir()
    for f in commun.ENCRE.iterdir():
        if f.is_file():
            (faux / f.name).write_bytes(f.read_bytes())
    (faux / "polices").mkdir()
    monkeypatch.setattr(commun, "ENCRE", faux)
    avant = client.get("/commun/v1/manifeste.json").get_json()["empreinte"]
    css = (faux / "encre.css").read_text()
    (faux / "encre.css").write_text(css + "\n:root { --essai-couleur: #c084fc; }\n")
    apres = client.get("/commun/v1/manifeste.json").get_json()["empreinte"]
    assert apres != avant
    assert b"--essai-couleur" in client.get("/commun/v1/commun.css").data


def test_v2_publiee_v1_reste(client, monkeypatch):
    from hub.modules import commun
    v1 = client.get("/commun/v1/manifeste.json").get_json()
    monkeypatch.setitem(commun.VERSIONS, "v2", lambda: commun.Version("v2", {"commun.js": [lambda: b"/* v2 */"]}))
    monkeypatch.setattr(commun, "DERNIERE", "v2")
    assert client.get("/commun/v2/commun.js").data == b"/* v2 */"
    assert client.get("/commun/v1/manifeste.json").get_json() == v1
    assert client.get("/commun/v1/commun.js").status_code == 200


def test_site_json_annonce_l_interface(app, client, adm, site, sans_authentik):  # noqa: F811
    jeton = brancher(client, adm, site)
    cfg = client.get("/api/agent/v1/config", headers={"Authorization": f"Bearer {jeton}"}).get_json()
    m = client.get("/commun/v1/manifeste.json").get_json()
    assert cfg["commun"]["version"] == "v1" and cfg["commun"]["empreinte"] == m["empreinte"]
    assert cfg["commun"]["versions"]["v1"] == m["empreinte"]
    assert cfg["groupes"]["admins"] == "authentik Admins"


def test_relais_mes_sites_et_apparence(app, client, adm, site, sans_authentik):  # noqa: F811
    from hub.db import get_db
    with app.app_context():
        db = get_db()
        db.execute("INSERT INTO sites (nom, sous_domaine, cible, lien, type, acces) VALUES "
                   "('Secret', 'secret', 'http://1.2.3.4:1', 'https://secret.super-nono.cc', 'protege', 'admins')")
        db.execute("INSERT INTO sites (nom, sous_domaine, cible, lien, type, groupes) VALUES "
                   "('Famille', 'famille', 'http://1.2.3.5:1', 'https://famille.super-nono.cc', 'protege', 'famille')")
        db.commit()
    jeton = brancher(client, adm, site)
    b = {"Authorization": f"Bearer {jeton}"}
    # Sans jeton, ou sans personne : refusé.
    assert client.get("/api/site/v1/mes-sites", headers={"X-Passerelle-Pour": "a@b.fr"}).status_code == 401
    assert client.get("/api/site/v1/mes-sites", headers=b).status_code == 422
    noms = lambda r: [s["nom"] for s in r.get_json()["sites"]]  # noqa: E731
    r = client.get("/api/site/v1/mes-sites", headers={**b, "X-Passerelle-Pour": "ami@exemple.fr", "X-Passerelle-Groupes": "Membres"})
    assert noms(r) == ["Passerelle", "Essai"]                          # ni Secret (admins) ni Famille
    assert [s["actuel"] for s in r.get_json()["sites"]] == [False, True]
    r = client.get("/api/site/v1/mes-sites", headers={**b, "X-Passerelle-Pour": "ami@exemple.fr", "X-Passerelle-Groupes": "Membres|famille"})
    assert "Famille" in noms(r) and "Secret" not in noms(r)
    r = client.get("/api/site/v1/mes-sites", headers={**b, "X-Passerelle-Pour": "noe@exemple.fr", "X-Passerelle-Groupes": "authentik Admins"})
    assert "Secret" in noms(r)
    # Apparence : écrite par le relais d'un site, lue par le hub pour la même personne.
    p = {**b, "X-Passerelle-Pour": "noe@exemple.fr"}
    assert client.put("/api/site/v1/apparence", json={"accent": "vert", "theme": "auto", "t": 5}, headers=p).status_code == 422
    assert client.put("/api/site/v1/apparence", json={"accent": "rose", "theme": "sombre", "t": 10}, headers=p).status_code == 200
    assert client.get("/api/apparence", headers=adm).get_json()["apparence"]["accent"] == "rose"
    assert client.get("/api/site/v1/apparence", headers=p).get_json()["apparence"]["theme"] == "sombre"
    # Jeton révoqué : plus de relais.
    client.post(f"/api/panel/sites/{site}/agent/revoquer", headers={**adm, **X})
    assert client.get("/api/site/v1/mes-sites", headers=p).status_code == 401


def test_lanceur_du_hub(client, adm, membre, site):  # noqa: F811
    r = client.get("/api/lanceur", headers=membre).get_json()
    assert r["sites"][0]["actuel"] is True and r["sites"][0]["id"] == 0


class FauxSite:
    """Le kit d'un site, vu du hub : note les appels (adresse, jeton) et rend des réponses."""
    def __init__(self):
        self.appels, self.reglages = [], {"essai_titre": "Bonjour"}

    def request(self, methode, url, json=None, timeout=None, headers=None, allow_redirects=None):  # noqa: A002
        self.appels.append((methode, url, headers.get("Authorization")))
        if methode == "PUT":
            self.reglages.update(json["valeurs"])
        corps = {"ok": True, "site": {"nom": "Essai"}, "valeurs": self.reglages}

        class R:
            status_code = 200
            def json(self_):  # noqa: N805
                return corps
        return R()


def test_fiche_passe_par_le_site(app, client, adm, membre, site, sans_authentik, monkeypatch):  # noqa: F811
    from hub.modules import commun
    assert client.get(f"/api/panel/sites/{site}/commun/contrat", headers=adm).status_code == 502   # pas d'agent
    jeton = brancher(client, adm, site)
    faux = FauxSite()
    monkeypatch.setattr(commun.requests, "request", faux.request)
    assert client.get(f"/api/panel/sites/{site}/commun/contrat", headers=membre).status_code == 403
    r = client.get(f"/api/panel/sites/{site}/commun/contrat", headers=adm)
    assert r.status_code == 200 and r.get_json()["valeurs"]["essai_titre"] == "Bonjour"
    assert faux.appels[-1] == ("GET", "http://192.168.0.50:8000/api/commun/contrat", f"Bearer {jeton}")
    r = client.put(f"/api/panel/sites/{site}/commun/reglages", json={"valeurs": {"essai_titre": "Salut"}}, headers={**adm, **X})
    assert r.status_code == 200 and faux.reglages["essai_titre"] == "Salut"
    # Le hub n'en garde aucune copie : rien dans sa base.
    from hub.db import get_db
    with app.app_context():
        assert not get_db().execute("SELECT 1 FROM reglages WHERE valeur LIKE '%Salut%'").fetchone()


@pytest.mark.parametrize("chemin", ["/commun/v1/commun.js", "/api/site/v1/mes-sites"])
def test_chemins_ouverts_dans_authentik(chemin):
    import re
    from hub.sites import SKIP_HUB
    assert any(re.match(rx, chemin) for rx in SKIP_HUB.split("\n"))


def test_manifeste_du_kit(client):
    """Les agents recopient le kit du hub dans chaque site : empreintes des 4 fichiers + version du kit."""
    import hashlib
    r = client.get("/kit/node/manifeste.json")
    assert r.status_code == 200
    m = r.get_json()
    assert m["format"] == 1 and m["version"].count(".") == 2
    assert set(m["fichiers"]) == {"python/passerelle_kit.py", "python/passerelle_auth.py",
                                  "node/passerelle-kit.ts", "node/passerelle-auth.ts"}
    corps = client.get("/kit/node/passerelle-kit.ts").data
    assert m["fichiers"]["node/passerelle-kit.ts"] == hashlib.sha256(corps).hexdigest()


def test_connexion_expiree_et_adresse_abimee(client):
    """Un seul message « connexion expirée », commun ; un # abîmé n'arrête pas le script (Ciné, 24/12/2026)."""
    js = client.get("/commun/v1/commun.js").text
    assert js.count("Ta connexion a expiré.</b>") == 1 and "commun:connexion-expiree" in js
    assert "decodeURIComponent(location.hash" in js and js.count("decodeURIComponent(location.hash") == 1


def test_rien_en_ligne_dans_le_html_commun(client):
    """Un site à la sécurité stricte (CSP, Multi Outils) ignore style="…" et onclick="…" : la barre d'une mise à jour y
    restait pleine (25/12/2026). Des classes, ou element.style posé par le script."""
    import re
    js = client.get("/commun/v1/commun.js").text
    code = re.sub(r"(?ms)^\s*/\*.*?\*/|^\s*//[^\n]*$", "", js)          # sans les commentaires
    trouves = re.findall(r"""<[a-z][^<>]*?\s(?:style|on[a-z]+)=\\?["'][^\n]{0,60}|<style[\s>]|<script[\s>]""", code)
    assert trouves == []
    assert "/icone-192.png" in js and "cm-logo-image" in js       # le logo du site, si le hub ne peut pas être appelé


def test_animations_dans_la_base_commune(client):
    """Noë, 26/12/2026 : les animations sont des blocs communs, envoyés à tous les sites, dans le bon ordre."""
    fichiers = client.get("/commun/v1/manifeste.json").get_json()["fichiers"]
    for f in ("anim.js", "anim.css", "gestes.js"):
        assert f in fichiers
    js, css = client.get("/commun/v1/commun.js").text, client.get("/commun/v1/commun.css").text
    places = [js.index(client.get(f"/commun/v1/{f}").text[:200]) for f in ("anim.js", "gestes.js", "rendu.js")]
    assert places == sorted(places)      # rendu.js se sert des blocs
    assert client.get("/commun/v1/anim.css").text[:200] in css


def test_barre_d_actions_centree_et_temps_pour_annuler(client):
    """Multi Outils, 28/12/2026 : l'arrivée anime « transform », donc le centrage passe par « translate » ; avec « Moins
    d'animations », le temps qui reste pour annuler se voit toujours."""
    css = client.get("/static/encre/encre.css").text
    centre = [l for l in css.splitlines() if "{ .barre-act { left: 50%" in l]
    assert len(centre) == 1 and "translate: -50%" in centre[0] and "transform" not in centre[0]
    assert css.count("minuteur 5s steps(5) forwards !important") == 2


def test_animations_ne_retiennent_pas(client):
    """Noë, 27/12/2026 : menus comme avant (sans verre) ; aucun effet de page dans le logiciel, qui cache la page."""
    css = client.get("/static/encre/encre.css").text
    assert ".tabbar, .pop" not in css and "backdrop-filter" not in css.split(".pop {")[1].split("}")[0]
    assert "@view-transition { navigation: none; }" in client.get("/commun/v1/integre.js").text
    js = client.get("/commun/v1/gestes.js").text
    assert "limiter(e.viewTransition)" in js and "passerelleHote" in js


def test_pret_sans_attendre_le_contrat(client):
    """Noë, 27/12/2026 : latence dans Multi-outils. Un site déjà connu dit « pret » tout de suite, avec son dernier nom."""
    js = client.get("/commun/v1/rendu.js").text
    assert js.index("pret({ site: connu }, false)") < js.index('addEventListener("commun:pret", (e) => pret(e.detail)')


def test_les_nombres_comptent_tout_seuls(client):
    """Noë, 27/12/2026 : FuelLog n'animait aucun nombre. C'est le hub qui le fait, sur tous les sites."""
    js = client.get("/commun/v1/gestes.js").text
    assert ".tuile .v" in js and "[data-nombre]" in js and "surveiller" in js


def test_la_barre_du_bas_laisse_voir_la_page():
    """Noë, 29/12/2026 : barre plus transparente ; ses noms restent lisibles, et le fond redevient plein si on le demande."""
    css = (Path(__file__).parents[1] / "hub/static/encre/encre.css").read_text(encoding="utf-8")
    verre = css.split("@supports ((-webkit-backdrop-filter")[1]
    assert "var(--v-fond) 56%, transparent" in verre and "blur(7px)" in verre
    assert ".tabbar .tab:not(.on) { color: var(--text); }" in verre
    assert ':root[data-contraste="renforce"] .tabbar { background: var(--pop)' in verre
    assert "prefers-reduced-transparency: reduce" in verre
