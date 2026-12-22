"""Panel 2.1 : l'assistant « Nouveau site » (Authentik simulé). « essai-2 » créé puis supprimé : tout part."""

from __future__ import annotations

import json

import pytest

X = {"X-Hub": "1"}


class FausseSynchro:
    def __init__(self):
        self.crees, self.supprimes = [], []

    def creer(self, s):
        self.crees.append(s.sous_domaine)
        return 41, f"site-{s.sous_domaine}"

    def modifier(self, prov, slug, s):
        return prov, slug

    def supprimer(self, prov, slug):
        self.supprimes.append((prov, slug))

    def etat(self):
        return {}


@pytest.fixture()
def ak(monkeypatch):
    from hub.modules import sites
    f = FausseSynchro()
    monkeypatch.setattr(sites, "synchro", lambda: f)
    return f


FORM = {"nom": "Essai 2", "sous_domaine": "essai-2", "cible": "192.168.0.52:8102", "icone": "sparkle",
        "langage": "node", "code": "neuf", "depot": "https://github.com/SuperNon0/Essai2.git",
        "dossier": "", "service": "", "utilisateur": "", "branche": "", "instance": "", "personnes": []}


def test_page(client, adm, membre):
    assert client.get("/panel/nouveau", headers=membre).status_code in (302, 403)
    r = client.get("/panel/nouveau", headers=adm)
    assert r.status_code == 200 and "Créer le site" in r.get_data(as_text=True)


def test_creer_puis_supprimer(app, client, adm, ak):
    r = client.post("/api/panel/nouveau", json=FORM, headers={**adm, **X})
    d = r.get_json()
    assert r.status_code == 200, d
    sid = d["id"]
    assert ak.crees == ["essai-2"]
    assert d["lien"] == "https://essai-2.super-nono.cc"
    assert "--dossier /opt/essai-2" in d["commande"] and "--jeton " in d["commande"]

    pj = json.loads(d["passerelle_json"])
    assert pj["nom"] == "Essai 2" and pj["langage"] == "node"
    assert pj["service"] == {"type": "systemd", "nom": "essai-2"} and pj["utilisateur"] == "essai-2"
    assert pj["sante"] == "http://127.0.0.1:8102/sante"
    assert pj["sauvegarde"]["chemins"] == ["donnees/"]       # copiées juste avant chaque mise à jour
    # Tous les modules sont annoncés : Claude les code (ou non) avec les réponses de Noë (17/12/2026).
    for m in ("parametres", "apparence", "identite", "ecran_accueil", "donnees", "statut", "maj", "version",
              "journal", "aide", "maintenance", "mcp"):
        assert m in pj["modules"]
    assert "notifications" not in pj["modules"]

    p = d["prompt"]
    assert "SuperNon0/Essai2" in p and "https://essai-2.super-nono.cc" in p
    assert "/kit/node/passerelle-kit.ts" in p and "Moi seul" in p and "site **neuf**" in p
    assert "pose ces questions à Noë" in p and "modules-nouveau-site.md" in p
    assert "kit.terminer()" in p and d["passerelle_json"] in p

    with app.app_context():
        from hub.db import get_db
        db = get_db()
        a = db.execute("SELECT * FROM agents WHERE site_id = ?", (sid,)).fetchone()
        assert a and a["dossier"] == "/opt/essai-2" and a["jeton"] in d["commande"]
        assert db.execute("SELECT acces FROM sites WHERE id = ?", (sid,)).fetchone()[0] == "admins"   # « Moi seul »
        assert db.execute("SELECT COUNT(*) FROM site_modules WHERE site_id = ?", (sid,)).fetchone()[0] == 0
        db.execute("INSERT INTO maintenance (site_id, message) VALUES (?, 'essai')", (sid,))
        db.commit()

    # La fiche du panel s'ouvre (agent « en attente »).
    assert client.get(f"/panel/sites/{sid}", headers=adm).status_code == 200

    r = client.delete(f"/api/sites/{sid}", headers={**adm, **X})
    assert r.status_code == 200, r.get_json()
    assert ak.supprimes == [(41, "site-essai-2")]
    with app.app_context():
        from hub.db import get_db
        db = get_db()
        assert db.execute("SELECT 1 FROM sites WHERE id = ?", (sid,)).fetchone() is None
        for (table,) in db.execute("SELECT name FROM sqlite_master WHERE type = 'table' AND name NOT LIKE 'sqlite_%'"):
            cols = {c["name"] for c in db.execute(f'PRAGMA table_info("{table}")')}
            if "site_id" in cols:
                assert db.execute(f'SELECT COUNT(*) FROM "{table}" WHERE site_id = ?', (sid,)).fetchone()[0] == 0, table


def test_erreurs(client, adm, ak):
    r = client.post("/api/panel/nouveau", json={**FORM, "langage": "cobol", "instance": "Pas Bon", "depot": "x"},
                    headers={**adm, **X})
    assert r.status_code == 422
    assert set(r.get_json()["erreurs"]) >= {"langage", "instance", "depot"}
    assert ak.crees == []                     # rien créé dans Authentik tant que le formulaire est faux

    r = client.post("/api/panel/nouveau", json={**FORM, "cible": "pas une adresse"}, headers={**adm, **X})
    assert r.status_code == 422 and "cible" in r.get_json()["erreurs"]

    assert client.post("/api/panel/nouveau", json=FORM, headers={**adm, **X}).status_code == 200
    r = client.post("/api/panel/nouveau", json=FORM, headers={**adm, **X})
    assert r.status_code == 422 and "sous_domaine" in r.get_json()["erreurs"]


def test_python_existant(client, adm, ak):
    r = client.post("/api/panel/nouveau", json={**FORM, "langage": "python", "code": "existant", "instance": "essai-b",
                                                "dossier": "/opt/autre", "modules": []}, headers={**adm, **X})
    d = r.get_json()
    assert r.status_code == 200, d
    assert "--instance essai-b" in d["commande"] and "--dossier /opt/autre" in d["commande"]
    assert "déjà écrit" in d["prompt"] and "/kit/python/passerelle_auth.py" in d["prompt"]
    assert ".venv/bin/pip" in d["passerelle_json"]
    pj = json.loads(d["passerelle_json"])
    assert "mcp" in pj["modules"] and "donnees" in pj["modules"]      # rien de coché : tout est là, à la carte coupé


def test_multioutils_dans_parametres(client, adm, ak):
    """Plus de « Logiciel PC » dans Nouveau site : « Connecter Multi-outils » dans Paramètres (17/12/2026)."""
    page = client.get("/panel/nouveau", headers=adm).get_data(as_text=True)
    assert "Logiciel PC" not in page and "3 · Les modules" not in page
    assert "Connecter Multi-outils" in client.get("/parametres", headers=adm).get_data(as_text=True)
    r = client.get("/panel/logiciel", headers=adm)
    assert r.status_code == 200 and 'id="form-logiciel"' in r.get_data(as_text=True)
    d = client.post("/api/panel/nouveau", json={"genre": "logiciel", "nom": "Multi-outils", "icone": "wrench",
                                               "dossier_pc": r"%LOCALAPPDATA%\Programs\MultiOutils\resources",
                                               "nouveautes": "src/common/changelog.json"}, headers={**adm, **X})
    assert d.status_code == 200, d.get_json()
    assert client.get("/panel/logiciel", headers=adm).status_code == 302       # un seul logiciel
    assert "Ouvrir sa fiche" in client.get("/parametres", headers=adm).get_data(as_text=True)


def test_meme_page_que_modifier(app, client, adm, ak):
    """Noë, 18/12/2026 : « Nouveau site » et « Modifier » = la même page, avec tous les réglages dès la création."""
    r = client.get("/admin/sites/nouveau?type=lien", headers=adm)
    assert r.status_code == 302 and r.headers["Location"].endswith("/panel/nouveau?type=lien")
    html = client.get("/panel/nouveau", headers=adm).get_data(as_text=True)
    for morceau in ('id="form-site"', 'name="chemins_publics"', 'name="seulement_proteges"', 'name="ordre"',
                    'name="categorie"', 'name="langage"', 'name="logo"', 'data-type="lien"', 'id="ns-resultat"'):
        assert morceau in html, morceau
    r = client.post("/api/panel/nouveau", headers={**adm, **X}, json={
        **FORM, "categorie": "Perso", "ordre": "3", "chemins_publics": "/api/notify", "description": "Essai"})
    assert r.status_code == 200, r.get_json()
    sid = r.get_json()["id"]
    with app.app_context():
        from hub.db import get_db
        l = get_db().execute("SELECT * FROM sites WHERE id=?", (sid,)).fetchone()
        assert (l["categorie"], l["ordre"], l["description"]) == ("Perso", 3, "Essai")
        assert l["chemins_publics"].strip() == "/api/notify"
    page = client.get(f"/admin/sites/{sid}", headers=adm).get_data(as_text=True)
    assert 'id="form-site"' in page and 'name="chemins_publics"' in page and 'id="ns-resultat"' not in page


def test_logo_seul_ne_touche_pas_authentik(app, client, adm, ak, monkeypatch):
    """Noë, 19/12/2026 : changer le logo s'enregistre tout de suite (Authentik n'est appelé que si besoin)."""
    sid = client.post("/api/panel/nouveau", json=FORM, headers={**adm, **X}).get_json()["id"]
    appels = []
    monkeypatch.setattr(ak, "modifier", lambda *a: appels.append("modifier") or (41, "site-essai-2"), raising=False)
    monkeypatch.setattr(ak, "modifier_appli", lambda *a: appels.append("appli"), raising=False)
    base = {"type": "protege", "nom": "Essai 2", "sous_domaine": "essai-2", "cible": "192.168.0.52:8102",
            "description": "", "categorie": "", "acces": "admins", "groupes": "", "ordre": "0",
            "chemins_publics": "/api/notify\n/api/mcp$\n/api/mcp/oauth/inscription\n/api/mcp/oauth/jeton\n"
                               "/.well-known/oauth-protected-resource\n/.well-known/oauth-authorization-server\n/mcp"}
    r = client.put(f"/api/sites/{sid}", json={**base, "logo": {"symbole": "cine"}, "ordre": "4"}, headers={**adm, **X})
    assert r.status_code == 200, r.get_json()
    assert appels == []
    client.put(f"/api/sites/{sid}", json={**base, "categorie": "Perso"}, headers={**adm, **X})
    assert appels == ["appli"]
    client.put(f"/api/sites/{sid}", json={**base, "categorie": "Perso", "cible": "192.168.0.53:8102"}, headers={**adm, **X})
    assert appels == ["appli", "modifier"]
