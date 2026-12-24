"""Claude crée et modifie un site (outil « sites ») : rien sans aperçu ni accord, avec ou sans agent."""

from __future__ import annotations

import json

import pytest

from test_agents import X  # noqa: F401
from test_mcp import _jeton
from test_nouveau import ak  # noqa: F401

SEUL = {"nom": "PDF", "sous_domaine": "pdf", "cible": "192.168.0.20:8080"}
GENS = [{"pk": 5, "nom": "Léa", "email": "lea@exemple.fr", "actif": True, "admin": False}]


@pytest.fixture()
def outil(app, client, ak, monkeypatch):  # noqa: F811
    from hub.modules import acces
    from hub.modules.mcp import gerer
    poses = []
    monkeypatch.setattr(ak, "modifier_appli", lambda *a: None, raising=False)
    monkeypatch.setattr(gerer, "_joignable", lambda c: "")
    monkeypatch.setattr(acces, "_lire", lambda: {"personnes": GENS, "sites": [
        {"id": i, "invites": [], "tout_le_monde": False} for i in range(1, 50)]})
    monkeypatch.setattr(acces, "appliquer", lambda sid, pks: poses.append((sid, pks)) or "posé")
    A = {"Authorization": f"Bearer {_jeton(app)}"}

    def appel(**args):
        r = client.post("/api/mcp", json={"jsonrpc": "2.0", "id": 1, "method": "tools/call",
                                          "params": {"name": "sites", "arguments": args}}, headers=A).get_json()["result"]
        t = r["content"][0]["text"]
        return r["isError"], (json.loads(t) if t.startswith("{") else t)
    appel.poses, appel.ak = poses, ak
    return appel


def _faire(outil, **args):
    err, d = outil(**args)
    assert not err, d
    return outil(**args, apercu=d["apercu"], confirm="OUI")


def _lignes(app, sql):
    with app.app_context():
        from hub.db import get_db
        return [dict(x) for x in get_db().execute(sql).fetchall()]


def test_creer_sans_agent(app, outil):
    err, d = outil(action="creer", champs=SEUL)
    assert not err and d["changements"]["Type"] == "protégé, sans agent"
    assert d["changements"]["Adresse"] == "https://pdf.super-nono.cc"
    assert d["changements"]["Qui peut l'ouvrir"] == "moi seul"
    # « OUI » sans le numéro, ou avec le numéro d'une autre demande : rien n'est fait
    assert outil(action="creer", champs=SEUL, confirm="OUI")[1]["attention"]
    autre = {**SEUL, "chemins_ouverts": ["/tout"]}
    err, a = outil(action="creer", champs=autre, apercu=d["apercu"], confirm="OUI")
    assert a["attention"] and any("SANS connexion : /tout" in x for x in a["a_savoir"])
    assert outil.ak.crees == [] and _lignes(app, "SELECT * FROM sites") == []

    err, r = outil(action="creer", champs=SEUL, apercu=d["apercu"], confirm="OUI")
    assert not err and r["lien"] == "https://pdf.super-nono.cc" and "agent" not in json.dumps(r)
    s = _lignes(app, "SELECT * FROM sites")[0]
    assert s["sans_agent"] == 1 and s["acces"] == "admins" and outil.ak.crees == ["pdf"]
    assert _lignes(app, "SELECT * FROM agents") == []
    assert _lignes(app, "SELECT qui FROM journal ORDER BY id DESC LIMIT 1")[0]["qui"] == "Claude (noe@exemple.fr)"
    assert outil(action="etat", site="pdf")[1]["agent"] == "aucun, ce site n'en a pas besoin"
    err, t = outil(action="creer", champs=SEUL)
    assert err and "déjà ce sous-domaine" in t


def test_creer_avec_agent(app, outil):
    champs = {**SEUL, "langage": "python", "depot": "SuperNon0/PDF"}
    err, r = _faire(outil, action="creer", champs=champs)
    assert not err and "SuperNon0/PDF" in r["prompt_pour_le_projet_du_site"]
    a = _lignes(app, "SELECT * FROM agents")[0]
    assert a["dossier"] == "/opt/pdf"
    assert a["jeton"] not in json.dumps(r) and a["cle"] not in json.dumps(r)
    assert _lignes(app, "SELECT sans_agent FROM sites")[0]["sans_agent"] == 0


def test_modifier(app, outil):
    _faire(outil, action="creer", champs=SEUL)
    avant = _lignes(app, "SELECT * FROM sites")[0]
    err, d = outil(action="modifier", site="PDF", champs={"cible": "192.168.0.21:8080", "logo": "livre"})
    assert d["changements"] == {"IP et port": {"avant": "http://192.168.0.20:8080", "après": "http://192.168.0.21:8080"},
                                "Logo": {"avant": "lettre", "après": "livre"}}
    # Le site a changé entre-temps : le numéro ne vaut plus rien
    err, r = _faire(outil, action="modifier", site="pdf", champs={"description": "Mes PDF"})
    assert not err, r
    err, r = outil(action="modifier", site="PDF", champs={"cible": "192.168.0.21:8080", "logo": "livre"},
                   apercu=d["apercu"], confirm="OUI")
    assert r["attention"]
    err, r = _faire(outil, action="modifier", site="PDF", champs={"cible": "192.168.0.21:8080", "logo": "livre"})
    assert not err
    s = _lignes(app, "SELECT * FROM sites")[0]
    assert s["cible"] == "http://192.168.0.21:8080" and json.loads(s["logo"])["symbole"] == "livre"
    for k in ("nom", "sous_domaine", "chemins_publics", "acces", "type", "sans_agent"):
        assert s[k] == avant[k], k                        # le reste ne bouge pas
    assert outil(action="modifier", site="PDF", champs={"nom": "PDF", "cible": "192.168.0.21:8080"}) == \
        (True, "Rien à changer : le site est déjà réglé comme ça.")


def test_personnes(outil):
    _faire(outil, action="creer", champs=SEUL)
    err, d = outil(action="modifier", site="pdf", champs={"personnes": ["léa"]})
    assert d["changements"]["Qui peut l'ouvrir"] == {"avant": "moi seul", "après": "moi et Léa"}
    assert outil.poses == []
    err, r = _faire(outil, action="modifier", site="pdf", champs={"personnes": ["lea@exemple.fr"]})
    assert not err and outil.poses == [(1, [5])]
    err, t = outil(action="modifier", site="pdf", champs={"personnes": ["Paul"]})
    assert err and "pas de compte" in t


def test_lien_et_refus(app, outil):
    err, r = _faire(outil, action="creer", champs={"type": "lien", "nom": "Box", "lien": "http://192.168.0.1"})
    assert not err and outil.ak.crees == []
    err, d = outil(action="reglages")
    assert d["sites"][0]["type"] == "simple lien"
    assert not _faire(outil, action="modifier", site="Box", champs={"nom": "Ma box"})[0]
    _faire(outil, action="creer", champs=SEUL)
    refus = [("modifier", "pdf", {"type": "lien", "lien": "https://x.fr"}), ("modifier", "0", {"nom": "x"}),
             ("modifier", "pdf", {"adresse": "x"}), ("modifier", "pdf", {"nom": 3}), ("modifier", "pdf", {}),
             ("modifier", "pdf", None), ("modifier", "pdf", {"cible": "hub:8000"}), ("modifier", "rien", {"nom": "x"}),
             ("modifier", "pdf", {"logo": "inconnu"}), ("creer", "", {"nom": "A"}), ("creer", "", {"type": "zut"})]
    for action, site, champs in refus:
        err, t = outil(action=action, site=site, champs=champs)
        assert err and "Erreur du hub" not in t, (champs, t)


def test_passer_sans_agent_et_tout_ouvert_sauf(app, outil):
    _faire(outil, action="creer", champs={**SEUL, "langage": "node"})
    with app.app_context():
        from hub.db import get_db
        get_db().execute("UPDATE sites SET chemins_publics = '/a\n!/admin'")
        get_db().commit()
    assert "sauf : /admin" in outil(action="reglages", site="pdf")[1]["attention"]
    assert outil(action="modifier", site="pdf", champs={"chemins_ouverts": []})[0]
    err, d = outil(action="modifier", site="pdf", champs={"type": "seul"})
    assert any("sans agent" in x for x in d["a_savoir"])
    assert not _faire(outil, action="modifier", site="pdf", champs={"type": "seul"})[0]
    s = _lignes(app, "SELECT * FROM sites")[0]
    assert s["sans_agent"] == 1 and s["chemins_publics"] == "/a\n!/admin"
