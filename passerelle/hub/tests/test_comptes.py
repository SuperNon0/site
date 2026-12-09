"""Modules qui se parlent, brique 1 : les comptes du site, venus d'Authentik (ici un faux), dans site.json."""

from __future__ import annotations

from test_acces import faux_ak  # noqa: F401 — fixture partagée
from test_agents import X, brancher, site  # noqa: F401


def config(client, jeton):
    return client.get("/api/agent/v1/config", headers={"Authorization": f"Bearer {jeton}"}).get_json()


def test_comptes_dans_site_json(app, client, adm, site, faux_ak, faux_authentik):  # noqa: F811
    jeton = brancher(client, adm, site)
    assert config(client, jeton)["comptes"] == []            # pas encore relu
    with app.app_context():
        from hub.modules import comptes
        assert comptes.rafraichir() >= 1
    c = config(client, jeton)["comptes"]
    assert [x["id"] for x in c] == ["lea@exemple.fr", "noe@exemple.fr"]
    lea = c[0]
    assert lea == {"id": "lea@exemple.fr", "nom": "Léa", "email": "lea@exemple.fr", "groupes": ["Membres"], "admin": False}
    assert c[1]["admin"] is True
    assert all("password" not in x and "pk" not in x for x in c)
    # Réservé à « famille » : la liste suit tout de suite (sans attendre le tour de 5 minutes)
    r = client.put(f"/api/panel/acces/sites/{site}", json={"mode": "groupes", "groupes": ["famille"]}, headers={**adm, **X})
    assert r.status_code == 200
    assert [x["id"] for x in config(client, jeton)["comptes"]] == ["noe@exemple.fr"]
    fam = faux_ak.pk("famille")
    client.post(f"/api/panel/acces/groupes/{fam}/membres", json={"personne": 3, "dans": True}, headers={**adm, **X})
    c = config(client, jeton)["comptes"]
    assert [x["id"] for x in c] == ["lea@exemple.fr", "noe@exemple.fr"] and "famille" in c[0]["groupes"]
    # Une personne désactivée n'est plus proposée
    faux_ak.users[3]["is_active"] = False
    with app.app_context():
        comptes.rafraichir()
    assert [x["id"] for x in config(client, jeton)["comptes"]] == ["noe@exemple.fr"]


def test_site_supprime_oublie(app, client, adm, site, faux_ak, faux_authentik):  # noqa: F811
    with app.app_context():
        from hub.db import get_db
        from hub.modules import comptes
        comptes.rafraichir()
        assert comptes.comptes(site)
        get_db().execute("DELETE FROM sites WHERE id = ?", (site,))
        get_db().commit()
        comptes.rafraichir()
        assert comptes.comptes(site) == []
