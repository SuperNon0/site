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


def test_acces_site_par_groupe(app, client, adm, membre, site, faux_ak, faux_authentik):  # noqa: F811
    assert client.get("/panel/acces", headers=membre).status_code == 403
    html = client.get("/panel/acces", headers=adm).data.decode()
    assert "Essai" in html and "famille" in html and "Léa" in html
    d = client.get("/api/panel/acces", headers=adm).get_json()
    s = next(x for x in d["sites"] if x["id"] == site)
    assert s["mode"] == "tous" and {p["nom"] for p in s["ouvrent"]} == {"Noë", "Léa"}
    # Réservé à « famille » : Léa n'y est pas encore → seul l'admin l'ouvre
    r = client.put(f"/api/panel/acces/sites/{site}", json={"mode": "groupes", "groupes": ["famille"]}, headers={**adm, **X})
    assert r.status_code == 200, r.get_json()
    assert ("modifier", "essai") in faux_authentik
    s = next(x for x in client.get("/api/panel/acces", headers=adm).get_json()["sites"] if x["id"] == site)
    assert s["mode"] == "groupes" and s["groupes"] == ["famille"] and [p["nom"] for p in s["ouvrent"]] == ["Noë"]
    with app.app_context():
        from hub.db import get_db
        assert get_db().execute("SELECT groupes, acces FROM sites WHERE id = ?", (site,)).fetchone()[:] == ("famille", "membres")
    # Léa ajoutée à « famille » → elle l'ouvre ; retirée → plus
    fam = faux_ak.pk("famille")
    assert client.post(f"/api/panel/acces/groupes/{fam}/membres", json={"personne": 3, "dans": True}, headers={**adm, **X}).status_code == 200
    s = next(x for x in client.get("/api/panel/acces", headers=adm).get_json()["sites"] if x["id"] == site)
    assert {p["nom"] for p in s["ouvrent"]} == {"Noë", "Léa"}
    client.post(f"/api/panel/acces/groupes/{fam}/membres", json={"personne": 3, "dans": False}, headers={**adm, **X})
    s = next(x for x in client.get("/api/panel/acces", headers=adm).get_json()["sites"] if x["id"] == site)
    assert [p["nom"] for p in s["ouvrent"]] == ["Noë"]
    # Admins seulement, puis tout le monde
    client.put(f"/api/panel/acces/sites/{site}", json={"mode": "admins"}, headers={**adm, **X})
    with app.app_context():
        assert get_db().execute("SELECT acces FROM sites WHERE id = ?", (site,)).fetchone()[0] == "admins"
    client.put(f"/api/panel/acces/sites/{site}", json={"mode": "tous"}, headers={**adm, **X})
    with app.app_context():
        assert get_db().execute("SELECT groupes, acces FROM sites WHERE id = ?", (site,)).fetchone()[:] == ("", "membres")
    # Erreurs de saisie
    assert client.put(f"/api/panel/acces/sites/{site}", json={"mode": "groupes", "groupes": []}, headers={**adm, **X}).status_code == 422
    assert client.put(f"/api/panel/acces/sites/{site}", json={"mode": "?"}, headers={**adm, **X}).status_code == 422
    assert client.put(f"/api/panel/acces/sites/{site}", json={"mode": "tous"}, headers=membre).status_code == 403


def test_groupes(client, adm, faux_ak):
    r = client.post("/api/panel/acces/groupes", json={"nom": "amis"}, headers={**adm, **X})
    assert r.status_code == 200 and faux_ak.groupe("amis")
    assert client.post("/api/panel/acces/groupes", json={"nom": "amis"}, headers={**adm, **X}).status_code == 409
    assert client.post("/api/panel/acces/groupes", json={"nom": "a|b"}, headers={**adm, **X}).status_code == 422
    # Le groupe des admins ne se touche pas d'ici
    adm_pk = faux_ak.pk("authentik Admins")
    r = client.post(f"/api/panel/acces/groupes/{adm_pk}/membres", json={"personne": 3, "dans": True}, headers={**adm, **X})
    assert r.status_code == 400 and faux_ak.pk("authentik Admins") not in faux_ak.users[3]["groups"]
    assert client.post("/api/panel/acces/groupes/../membres", json={"personne": 3, "dans": True}, headers={**adm, **X}).status_code in (404, 405)
    assert client.post(f"/api/panel/acces/groupes/{faux_ak.pk('famille')}/membres", json={"personne": "x"}, headers={**adm, **X}).status_code == 422
