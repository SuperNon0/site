"""Module « consoles » : installation avec un code à usage unique, alertes, lien vers le service."""

from __future__ import annotations

import re

import pytest

from conftest import entetes

X = {"X-Hub": "1"}


@pytest.fixture()
def cles_posees(monkeypatch):
    from hub.modules import consoles
    posees = []
    monkeypatch.setattr(consoles, "assurer_mapping_cle", lambda _ak, sd, cle: posees.append((sd, cle)) or 1)
    return posees


def _code(client, adm) -> str:
    r = client.post("/api/consoles/preparer", json={}, headers={**adm, **X}).get_json()
    assert "/passerelle/consoles/proxmox.sh" in r["commande"] and "--hub https://super-nono.cc" in r["commande"]
    return re.search(r"--code (\S+)", r["commande"])[1]


def _installer(client, adm):
    return client.post("/api/consoles/installer", json={"code": _code(client, adm), "ip": "192.168.0.60"})


def test_installation(client, adm, faux_authentik, cles_posees, app):
    page = client.get("/panel/consoles", headers=adm)
    assert page.status_code == 200 and "data-consoles-preparer" in page.get_data(as_text=True)
    code = _code(client, adm)
    assert client.post("/api/consoles/installer", json={"code": "faux", "ip": "192.168.0.60"}).status_code == 403
    assert client.post("/api/consoles/installer", json={"code": code, "ip": "8.8.8.8"}).status_code == 422
    r = client.post("/api/consoles/installer", json={"code": code, "ip": "192.168.0.60"})
    d = r.get_json()
    assert r.status_code == 200, d
    assert d["hote"] == "consoles.super-nono.cc" and d["personnes"] == ["noe@exemple.fr"]
    assert cles_posees == [("consoles", d["cle"])] and len(d["cle"]) == 43
    assert ("creer", "consoles") in faux_authentik
    # Le code ne sert qu'une fois.
    assert client.post("/api/consoles/installer", json={"code": code, "ip": "192.168.0.60"}).status_code == 403
    with app.app_context():
        from hub.db import get_db
        s = get_db().execute("SELECT * FROM sites WHERE sous_domaine = 'consoles'").fetchone()
    assert s["acces"] == "admins" and s["sans_agent"] == 1 and s["cible"] == "http://192.168.0.60:8200"
    assert s["chemins_publics"] == ""
    r = client.get("/panel/consoles", headers=adm)
    assert r.status_code == 302 and r.headers["Location"] == "https://consoles.super-nono.cc/"
    # Dans le lanceur Multi-outils, même sans agent.
    noms = [x["nom"] for x in client.get("/api/lanceur/sites", headers=adm).get_json()["sites"]]
    assert "Consoles" in noms


def test_reinstaller_garde_le_meme_site(client, adm, faux_authentik, cles_posees, app):
    a, b = _installer(client, adm).get_json(), _installer(client, adm).get_json()
    assert a["cle"] != b["cle"] and a["jeton"] != b["jeton"]
    with app.app_context():
        from hub.db import get_db
        assert get_db().execute("SELECT COUNT(*) FROM sites WHERE sous_domaine = 'consoles'").fetchone()[0] == 1
    # L'ancien jeton ne vaut plus rien.
    assert client.post("/api/consoles/evenement", json={"message": "x"},
                       headers={"Authorization": f"Bearer {a['jeton']}"}).status_code == 401


def test_code_expire(client, adm, faux_authentik, cles_posees, app):
    code = _code(client, adm)
    with app.app_context():
        from hub.db import get_db
        get_db().execute("UPDATE consoles SET code_fin = 1")
        get_db().commit()
    assert client.post("/api/consoles/installer", json={"code": code, "ip": "192.168.0.60"}).status_code == 403


def test_alerte(client, adm, faux_authentik, cles_posees, monkeypatch):
    from hub.modules import alertes
    envoyees = []
    monkeypatch.setattr(alertes, "notifier", lambda slug, **v: envoyees.append((slug, v)) or True)
    evt = {"message": "La console de cine a été ouverte.", "machine": "cine", "avec": "iPhone", "qui": "noe@exemple.fr"}
    assert client.post("/api/consoles/evenement", json=evt).status_code == 401
    jeton = _installer(client, adm).get_json()["jeton"]
    h = {"Authorization": f"Bearer {jeton}"}
    assert client.post("/api/consoles/evenement", json={}, headers=h).status_code == 422
    assert client.post("/api/consoles/evenement", json=evt, headers=h).status_code == 200
    slug, v = envoyees[0]
    assert slug == "console_ouverte" and v["machine"] == "cine" and v["lien"] == "https://consoles.super-nono.cc"
    # La fiche à créer dans BotPanel décrit exactement les variables envoyées.
    fiche = next(f for f in client.get("/api/notifications/fiches", headers=adm).get_json()["notifications"]
                 if f["slug"] == slug)
    assert {x["nom"] for x in fiche["variables"]} == set(v)


def test_reserve_aux_admins(client):
    m = entetes("ami@exemple.fr", admin=False)
    assert client.get("/panel/consoles", headers=m).status_code == 403
    assert client.post("/api/consoles/preparer", json={}, headers={**m, **X}).status_code == 403


def test_chemins_ouverts():
    from hub.sites import SKIP_HUB
    ouverts = [re.compile(x) for x in SKIP_HUB.splitlines()]
    ok = lambda c: any(x.match(c) for x in ouverts)  # noqa: E731
    assert ok("/api/consoles/installer") and ok("/api/consoles/evenement")
    assert not ok("/api/consoles/preparer") and not ok("/panel/consoles")
