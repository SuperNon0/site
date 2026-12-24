"""2.7 Accès : qui ouvre quel site, membres des groupes, tout écrit dans Authentik (ici un faux)."""

from __future__ import annotations

import uuid

import pytest

from test_agents import X, site  # noqa: F401


class FauxAk:
    def __init__(self):
        self.groupes = {}
        self.users = {}
        self.appels = []
        for nom in ("authentik Admins", "Membres", "famille"):
            self._groupe(nom, superuser=(nom == "authentik Admins"))
        self.users[2] = {"pk": 2, "username": "noe", "name": "Noë", "email": "noe@exemple.fr", "is_active": True,
                         "groups": [self.pk("authentik Admins")]}
        self.users[3] = {"pk": 3, "username": "lea", "name": "Léa", "email": "lea@exemple.fr", "is_active": True,
                         "groups": [self.pk("Membres")]}

    def _groupe(self, nom, superuser=False):
        pk = str(uuid.uuid4())
        self.groupes[pk] = {"pk": pk, "name": nom, "is_superuser": superuser}
        return self.groupes[pk]

    def pk(self, nom):
        return next(p for p, g in self.groupes.items() if g["name"] == nom)

    def _u(self, u):
        return {**u, "groups_obj": [self.groupes[p] for p in u["groups"]]}

    def liste(self, chemin, **params):
        if chemin == "/core/users/":
            return [self._u(u) for u in self.users.values()]
        if chemin == "/core/groups/":
            return sorted(self.groupes.values(), key=lambda g: g["name"])
        raise AssertionError(chemin)

    def groupe(self, nom):
        return next((g for g in self.groupes.values() if g["name"] == nom), None)

    def get(self, chemin, **params):
        from hub.authentik import AuthentikErreur
        morceaux = chemin.strip("/").split("/")
        if morceaux[:2] == ["core", "groups"] and morceaux[2] in self.groupes:
            return self.groupes[morceaux[2]]
        if morceaux[:2] == ["core", "users"] and int(morceaux[2]) in self.users:
            return self.users[int(morceaux[2])]
        raise AuthentikErreur("introuvable", 404)

    def post(self, chemin, data=None):
        self.appels.append((chemin, data))
        if chemin == "/core/groups/":
            return self._groupe(data["name"])
        morceaux = chemin.strip("/").split("/")
        g, action, u = morceaux[2], morceaux[3], self.users[data["pk"]]
        if action == "add_user" and g not in u["groups"]:
            u["groups"].append(g)
        if action == "remove_user" and g in u["groups"]:
            u["groups"].remove(g)
        return None


@pytest.fixture()
def faux_ak(monkeypatch):
    from hub.modules import acces
    f = FauxAk()
    monkeypatch.setattr(acces, "ak", lambda: f)
    return f


def test_moi_seul_ou_moi_et_ces_personnes(app, client, adm, membre, site, faux_ak, faux_authentik):  # noqa: F811
    """Noë, 17/12/2026 : pas de groupes ni de rôles à gérer. « Moi seul » ou « Moi et ces personnes »."""
    from hub.db import get_db
    assert client.get("/panel/acces", headers=membre).status_code == 403
    assert client.get("/api/panel/acces/liste", headers=membre).status_code == 403
    assert "Léa" not in client.get("/panel/acces", headers=adm).data.decode()      # la page s'ouvre sans Authentik
    html = client.get("/api/panel/acces/liste", headers=adm).get_json()["html"]
    assert "Léa" in html and "data-ac-groupe-neuf" not in html and "data-ac-sites" in html
    s = next(x for x in client.get("/api/panel/acces", headers=adm).get_json()["sites"] if x["id"] == site)
    assert s["mode"] == "ancien" and s["tout_le_monde"] and s["invites"] == [3]      # ancien « tout le monde »
    # Moi seul
    r = client.put(f"/api/panel/acces/sites/{site}", json={"personnes": []}, headers={**adm, **X})
    assert r.status_code == 200 and ("modifier", "essai") in faux_authentik
    with app.app_context():
        assert get_db().execute("SELECT groupes, acces FROM sites WHERE id = ?", (site,)).fetchone()[:] == ("", "admins")
    s = next(x for x in client.get("/api/panel/acces", headers=adm).get_json()["sites"] if x["id"] == site)
    assert s["mode"] == "seul" and [p["nom"] for p in s["ouvrent"]] == ["Noë"]
    # Moi et Léa : le hub crée lui-même le groupe du site et y met Léa
    r = client.put(f"/api/panel/acces/sites/{site}", json={"personnes": [3]}, headers={**adm, **X})
    assert r.status_code == 200, r.get_json()
    g = faux_ak.groupe("acces-essai")
    assert g and g["pk"] in faux_ak.users[3]["groups"]
    with app.app_context():
        assert get_db().execute("SELECT groupes, acces FROM sites WHERE id = ?", (site,)).fetchone()[:] == ("acces-essai", "membres")
    s = next(x for x in client.get("/api/panel/acces", headers=adm).get_json()["sites"] if x["id"] == site)
    assert s["mode"] == "personnes" and {p["nom"] for p in s["ouvrent"]} == {"Noë", "Léa"}
    # Depuis la personne : décocher le site
    r = client.put("/api/panel/acces/personnes/3", json={"sites": []}, headers={**adm, **X})
    assert r.status_code == 200 and g["pk"] not in faux_ak.users[3]["groups"]
    with app.app_context():
        assert get_db().execute("SELECT acces FROM sites WHERE id = ?", (site,)).fetchone()[0] == "admins"
    # … et la recocher
    assert client.put("/api/panel/acces/personnes/3", json={"sites": [site]}, headers={**adm, **X}).status_code == 200
    assert g["pk"] in faux_ak.users[3]["groups"]
    # Un admin ouvre déjà tout ; erreurs de saisie
    assert client.put("/api/panel/acces/personnes/2", json={"sites": []}, headers={**adm, **X}).status_code == 400
    assert client.put(f"/api/panel/acces/sites/{site}", json={"personnes": ["x"]}, headers={**adm, **X}).status_code == 422
    assert client.put(f"/api/panel/acces/sites/{site}", json={"personnes": list(range(20))}, headers={**adm, **X}).status_code == 422
    assert client.put(f"/api/panel/acces/sites/{site}", json={"personnes": []}, headers=membre).status_code == 403
