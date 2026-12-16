"""MCP du hub : 401 + guichet, admins seulement, outil unique « sites », actions lourdes avec confirm."""

from __future__ import annotations

import json

from test_agents import X, bat, brancher, site  # noqa: F401


def _jeton(app, admin=True):
    from hub.modules import mcp
    pa = mcp.pa
    with app.app_context():
        mcp._preparer()
        base = mcp._base()
    return pa.sceller(base, "ra_", {"t": "at", "e": "noe@exemple.fr", "n": "Noë", "a": admin, "g": pa.generation(),
                                    "exp": pa._maintenant() + 600})


def test_mcp_du_hub(app, client, adm, site):  # noqa: F811
    r = client.post("/api/mcp", json={"jsonrpc": "2.0", "id": 1, "method": "tools/list"})
    assert r.status_code == 401 and "resource_metadata=" in r.headers["WWW-Authenticate"]
    assert client.get("/.well-known/oauth-authorization-server").get_json()["token_endpoint"].endswith("/api/mcp/oauth/jeton")
    # Un compte qui n'est pas admin : refusé même avec un jeton valable
    assert client.post("/api/mcp", json={}, headers={"Authorization": f"Bearer {_jeton(app, admin=False)}"}).status_code == 401
    A = {"Authorization": f"Bearer {_jeton(app)}"}

    def appel(methode, **params):
        return client.post("/api/mcp", json={"jsonrpc": "2.0", "id": 3, "method": methode, "params": params}, headers=A).get_json()

    def outil(**args):
        r = appel("tools/call", name="sites", arguments=args)["result"]
        t = r["content"][0]["text"]
        return r["isError"], (json.loads(t) if t.startswith(("{", "[")) else t)

    assert [o["name"] for o in appel("tools/list")["result"]["tools"]] == ["sites"]
    err, d = outil(action="liste")
    assert not err and d["sites"][0]["nom"] == "Essai" and d["sites"][0]["agent"] == "pas branché"
    jeton = brancher(client, adm, site)
    bat(client, jeton, etat={"version": "0.1.0"})
    err, d = outil(action="etat", site="essai")
    assert not err and d["agent"] == "connecté" and d["version_site"] == "0.1.0"
    err, t = outil(action="mettre_a_jour", site="Essai")
    assert err and "confirm" in t
    err, t = outil(action="mettre_a_jour", site=str(site), confirm="OUI")
    assert not err and "demandée" in t
    o = [x for x in bat(client, jeton).get_json()["ordres"] if x["action"] == "mettre_a_jour"]
    assert len(o) == 1
    err, d = outil(action="etat", site="essai")   # la dernière mise à jour se lit sans capture
    assert not err and d["derniere_maj"]["action"] == "mettre_a_jour" and d["derniere_maj"]["ordre"] == o[0]["id"]
    err, t = outil(action="etat", site="inconnu")
    assert err and "inconnu" in t
    err, d = outil(action="erreurs")
    assert not err and d == {"erreurs": []}
    # Le hub lui-même (site 0) et l'agent d'un site
    jeton0 = brancher(client, adm, 0, dossier="/opt/passerelle")
    err, d = outil(action="liste")
    assert not err and d["sites"][0]["numero"] == 0
    err, t = outil(action="mettre_a_jour", site="passerelle", confirm="OUI")
    assert not err and "demandée" in t
    assert [x for x in bat(client, jeton0).get_json()["ordres"] if x["action"] == "mettre_a_jour"]
    err, t = outil(action="maj_agent", site="essai")
    assert err and "confirm" in t
    err, t = outil(action="maj_agent", site="essai", confirm="OUI")
    assert not err and "demandée" in t
    err, t = outil(action="verifier", site="0")
    assert err
    # Déconnecter Claude : le jeton ne vaut plus rien
    assert client.post("/api/panel/mcp/deconnecter", headers={**adm, **X}).get_json()["ok"]
    assert client.post("/api/mcp", json={}, headers=A).status_code == 401
    # Paramètres : la section montre le lien
    assert "/api/mcp" in client.get("/parametres", headers=adm).data.decode()


def test_relais_de_l_outil_site(client, adm, site):  # noqa: F811
    """L'outil « site » du kit : état vu par le hub, et mise à jour seulement pour un admin."""
    jeton = brancher(client, adm, site)
    bat(client, jeton, etat={"version": "0.1.0"})
    J = {"Authorization": f"Bearer {jeton}", "X-Passerelle-Pour": "noe@exemple.fr"}
    d = client.get("/api/site/v1/etat", headers=J).get_json()
    assert d["agent"]["connecte"] and d["etat"]["version"] == "0.1.0"
    assert client.get("/api/site/v1/etat").status_code == 401
    r = client.post("/api/site/v1/ordres", json={"action": "revenir"}, headers={**J, "X-Passerelle-Groupes": "Membres"})
    assert r.status_code == 403
    r = client.post("/api/site/v1/ordres", json={"action": "restaurer"}, headers={**J, "X-Passerelle-Groupes": "authentik Admins"})
    assert r.status_code == 422                       # hors de la petite liste
    r = client.post("/api/site/v1/ordres", json={"action": "revenir"}, headers={**J, "X-Passerelle-Groupes": "authentik Admins"})
    assert r.status_code == 200 and r.get_json()["ordre"]
    assert [x["action"] for x in bat(client, jeton).get_json()["ordres"]] == ["revenir"]


def test_mise_a_jour_depuis_le_site(client, adm, site):  # noqa: F811
    """Paramètres → Mise à jour sur le site lui-même : même état que dans le panel, même ordre pour l'agent."""
    jeton = brancher(client, adm, site)
    bat(client, jeton, etat={"version": "0.1.0", "commit": "abcdef1", "precedente": True})
    J = {"Authorization": f"Bearer {jeton}", "X-Passerelle-Pour": "noe@exemple.fr"}
    A = {**J, "X-Passerelle-Groupes": "authentik Admins"}
    assert client.get("/api/site/v1/maj", headers={**J, "X-Passerelle-Groupes": "Membres"}).status_code == 403
    e = client.get("/api/site/v1/maj", headers=A).get_json()
    assert e["mode"] == "agent" and e["version"]["id"] == "0.1.0" and e["precedente"] and e["nom"]
    # Le même état, vu depuis le panel
    p = client.get(f"/api/panel/sites/{site}/maj", headers=adm).get_json()
    assert p["version"] == e["version"] and p["nom"] == e["nom"]
    r = client.post("/api/site/v1/ordres", json={"action": "mettre_a_jour", "via": "site"}, headers=A)
    assert r.status_code == 200
    assert client.get("/api/site/v1/maj", headers=A).get_json()["maj"]["etat"] == "en_attente"
    r = client.post("/api/site/v1/ordres", json={"action": "mettre_a_jour", "via": "site"}, headers=A)
    assert r.status_code == 409                       # pas deux à la fois
    journal = client.get("/api/panel/sites/%d/ordres" % site, headers=adm).get_json()["ordres"]
    assert journal[0]["qui"] == "noe@exemple.fr"      # pas « Claude »


def test_version_du_hub(client, adm):
    v = client.get("/api/hub/version", headers=adm).get_json()["version"]
    assert v and f'data-hub-version="{v}"' in client.get("/parametres", headers=adm).data.decode()
