"""Les corrections de la critique du reste du hub (1/1/2027) : demandes et sites partagés, formulaire, Journal, Alertes, Erreurs, Claude."""

from __future__ import annotations

import re

import pytest

from conftest import entetes
from test_acces import FauxAk
from test_agents import X, site  # noqa: F401


@pytest.fixture()
def ak(app, monkeypatch):
    from hub.modules import acces
    from hub.modules.demandes import logique
    faux = FauxAk()
    faux.premier = lambda chemin, **p: next((u for u in faux.users.values() if u["email"] == p["email"]), None)
    faux.delete = lambda *_a, **_k: None
    monkeypatch.setattr(acces, "ak", lambda *_a: faux)
    monkeypatch.setattr(logique, "ak", lambda *_a: faux)
    monkeypatch.setattr(logique, "_creer_invitation", lambda d: ("inv", "2099-01-01T00:00:00+00:00"))
    monkeypatch.setattr(logique, "_envoyer_invitation", lambda d, pk: logique.Resultat(True, "parti", ""))
    return faux


def _demande(app, email="zoe@exemple.fr", statut="en_attente"):
    from hub.db import get_db
    with app.app_context():
        db = get_db()
        i = db.execute("INSERT INTO demandes (email, prenom, nom, statut, jeton_suivi) VALUES (?, 'Zoé', 'B', ?, ?)",
                       (email, statut, email)).lastrowid
        db.commit()
        return i


def test_accepter_avec_ses_sites(app, client, adm, site, ak, faux_authentik):  # noqa: F811
    from hub.db import get_db
    from hub.modules.demandes import logique
    with app.app_context():
        get_db().execute("UPDATE sites SET acces = 'admins', groupes = ''")
        get_db().commit()
    i = _demande(app)
    url = f"/api/demandes/{i}/accepter"
    assert client.post(url, json={"sites": [999]}, headers={**adm, **X}).status_code == 422
    assert client.post(url, json={"sites": [site]}, headers={**entetes("a@b.fr", admin=False), **X}).status_code == 403
    assert client.post(url, json={"sites": [site]}, headers={**adm, **X}).get_json()["ok"]
    with app.app_context():
        logique.rafraichir_inscrites()
        assert logique.par_id(i)["statut"] == "acceptee"            # pas encore de compte : rien d'ouvert
        ak.users[9] = {"pk": 9, "username": "zoe", "name": "Zoé", "email": "zoe@exemple.fr", "is_active": True, "groups": []}
        logique.rafraichir_inscrites()
        assert logique.par_id(i)["statut"] == "inscrite" and not logique.sans_sites()
    d = client.get("/api/panel/acces", headers=adm).get_json()
    assert next(s for s in d["sites"] if s["id"] == site)["invites"] == [9]


def test_accepter_depuis_discord_demande_les_sites(app, client, adm, site, ak):  # noqa: F811
    from hub.modules.demandes import logique
    i = _demande(app)
    with app.app_context():
        assert logique.accepter(i, "discord").ok
    assert "Choisis les sites de" in client.get("/admin/demandes", headers=adm).get_data(as_text=True)
    assert "Choisis les sites de Zoé" in client.get("/", headers=adm).get_data(as_text=True)
    assert client.put(f"/api/demandes/{i}/sites", json={"sites": []}, headers={**adm, **X}).get_json()["ok"]
    assert "Choisis les sites de Zoé" not in client.get("/", headers=adm).get_data(as_text=True)


def test_sites_regles_dans_personnes_ne_sont_plus_demandes(app, client, adm, site, ak):  # noqa: F811
    from hub.modules.demandes import logique
    _demande(app, "lea@exemple.fr", "inscrite")
    with app.app_context():
        assert len(logique.sans_sites()) == 1
    assert client.put("/api/panel/acces/personnes/3", json={"sites": [site]}, headers={**adm, **X}).status_code == 200
    with app.app_context():
        assert not logique.sans_sites()


def test_anciennes_demandes_pas_redemandees(app):
    import sqlite3

    from hub.modules.demandes import migrer
    db = sqlite3.connect(":memory:")
    db.execute("CREATE TABLE demandes (id INTEGER, statut TEXT)")
    db.execute("INSERT INTO demandes VALUES (1, 'inscrite'), (2, 'en_attente')")
    migrer(db)
    migrer(db)
    assert db.execute("SELECT sites FROM demandes ORDER BY id").fetchall() == [("[]",), (None,)]


def test_nouveau_site_dit_tout_ce_qui_manque(client, adm):
    r = client.post("/api/panel/nouveau", json={"langage": "python"}, headers={**adm, **X})
    e = r.get_json()["erreurs"]
    assert r.status_code == 422 and {"nom", "sous_domaine", "cible"} <= set(e)
    assert not {"dossier", "service", "utilisateur"} & set(e)


def test_journal_lisible():
    from hub.modules.journal import presenter
    def une(qui, quoi):
        return presenter([{"qui": qui, "quoi": quoi, "quand": "2026-12-08 10:00:00"}], "noe@exemple.fr")[0]
    l = une("noe@exemple.fr", "a modifié le site Ciné")
    assert (l["quoi"], l["qui"], l["genre"], l["heure"]) == ("Modifié le site Ciné", "Toi", "sites", "11 h 00")
    assert une("Claude (noe@exemple.fr)", "x")["qui"] == "Claude"
    assert une("surveillance", "Ciné en panne : muet")["genre"] == "pannes"
    assert une("surveillance", "x")["qui"] == "Le hub"


def test_journal_filtre(app, client, adm):
    from hub.db import get_db, journaliser
    with app.app_context():
        journaliser("noe@exemple.fr", "a ajouté le site Docs")
        get_db().commit()
    assert "Ajouté le site" in client.get("/admin/journal?genre=sites", headers=adm).get_data(as_text=True)
    assert "Rien de ce genre" in client.get("/admin/journal?genre=pannes", headers=adm).get_data(as_text=True)


@pytest.mark.parametrize("message,attendu", [
    ("OperationalError : database is locked", "La base de données était occupée"),
    ("requests.ReadTimeout: read timed out", "Un autre service a mis trop de temps à répondre"),
    ("TypeError: x is not a function", "Un bug dans le code du site"),
    ("Recette introuvable", ""),
])
def test_erreurs_en_francais(message, attendu):
    from hub.modules.erreurs import phrase
    assert phrase(message) == attendu


def test_claude_connecte_ou_pas(app, client, adm, monkeypatch, tmp_path):
    from hub.modules import mcp
    monkeypatch.setenv("PASSERELLE_MCP_FICHIER", str(tmp_path / "gen.json"))
    with app.app_context():
        assert mcp.etat()["connecte"] is None
        mcp._noter_vu()
        assert mcp.etat()["connecte"] is True and mcp.etat()["vu"]
    assert client.post("/api/panel/mcp/deconnecter", headers={**adm, **X}).status_code == 200
    with app.app_context():
        assert mcp.etat()["connecte"] is False


def test_alertes_en_entier(app, client, adm):
    from hub.db import get_db
    from hub.modules.alertes import RETENUE
    with app.app_context():
        db = get_db()
        db.execute("INSERT INTO alertes (site_id, site, type, message, envoyee, raison) VALUES (0, 'Passerelle', 'panne', 'long', 0, ?)", (RETENUE,))
        db.commit()
    html = client.get("/panel/alertes?site=0", headers=adm).get_data(as_text=True)
    assert 'class="al-m">long' in html and "#i-moon" in html and "alerte-ratee" not in html
    assert re.search(r'<option value="0" selected>', html)
