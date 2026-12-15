"""Ce qui marche aujourd'hui doit marcher encore (étape 1 : rangement en modules)."""

from __future__ import annotations

import io

from PIL import Image

from conftest import CLE, entetes

X = {"X-Hub": "1"}


def test_sante(client):
    r = client.get("/sante")
    assert r.status_code == 200 and r.get_json()["ok"] is True


def test_pwa_ouverte_et_complete(client):
    m = client.get("/manifest.webmanifest")
    assert m.status_code == 200
    d = m.get_json()
    for k in ("name", "short_name", "start_url", "scope", "display", "theme_color", "background_color"):
        assert d[k]
    assert d["display"] == "standalone"
    tailles = {(i["sizes"], i.get("purpose", "any")) for i in d["icons"]}
    assert ("192x192", "any") in tailles and ("512x512", "any") in tailles and ("512x512", "maskable") in tailles
    for i in d["icons"]:
        assert client.get(i["src"]).status_code == 200
    a = client.get("/apple-touch-icon.png")
    assert a.status_code == 200
    img = Image.open(io.BytesIO(a.data))
    assert img.size == (180, 180) and img.mode == "RGB"   # sans transparence
    assert client.get("/favicon.ico").status_code == 200
    assert client.get("/sw.js").status_code == 200


def test_cle_obligatoire(client):
    assert client.get("/").status_code == 401
    assert client.get("/", headers=entetes(cle=None)).status_code == 401          # faux en-têtes sans clé
    assert client.get("/", headers=entetes(cle="mauvaise")).status_code == 401
    assert client.get("/", headers=entetes()).status_code == 200


def test_pages_admin(client, adm, membre, faux_authentik):
    for p in ("/admin/sites", "/admin/sites/nouveau", "/admin/journal", "/admin/brancher"):
        assert client.get(p, headers=adm).status_code == 200, p
        assert client.get(p, headers=membre).status_code == 403, p


def test_parametres(client, adm, membre):
    for h in (adm, membre):
        r = client.get("/reglages", headers=h, follow_redirects=True)
        assert r.status_code == 200
        assert "Apparence" in r.get_data(as_text=True)
    assert "Connexions" not in client.get("/reglages", headers=membre, follow_redirects=True).get_data(as_text=True)


def test_reglages_garde_x_hub(client, adm):
    assert client.post("/api/reglages", json={"NOM_SITE": "Essai"}, headers=adm).status_code == 403
    r = client.post("/api/reglages", json={"NOM_SITE": "Essai"}, headers={**adm, **X})
    assert r.status_code == 200, r.get_json()


def test_reglage_passe_avant_env(client, adm, app):
    client.post("/api/reglages", json={"NOM_SITE": "Mon hub"}, headers={**adm, **X})
    assert "Mon hub" in client.get("/", headers=adm).get_data(as_text=True)


def test_apparence(client, adm):
    assert client.get("/api/apparence", headers=adm).get_json()["apparence"] is None
    r = client.put("/api/apparence", json={"accent": "rose", "theme": "sombre", "t": 1000}, headers={**adm, **X})
    assert r.status_code == 200
    assert client.get("/api/apparence", headers=adm).get_json()["apparence"]["accent"] == "rose"
    # un choix plus ancien ne remplace pas un plus récent
    client.put("/api/apparence", json={"accent": "or", "theme": "sombre", "t": 500}, headers={**adm, **X})
    assert client.get("/api/apparence", headers=adm).get_json()["apparence"]["accent"] == "rose"
    # pas de vert
    assert client.put("/api/apparence", json={"accent": "menthe", "theme": "sombre", "t": 2000},
                      headers={**adm, **X}).status_code == 422


def test_demande_formulaire_ouvert(client):
    assert client.get("/demande").status_code == 200


def test_sites_crud(client, adm, faux_authentik):
    site = {"type": "protege", "nom": "Essai", "sous_domaine": "essai", "cible": "192.168.0.50:8000",
            "acces": "membres", "icone": "compass"}
    r = client.post("/api/sites", json=site, headers={**adm, **X})
    assert r.status_code == 200, r.get_json()
    sid = r.get_json()["id"]
    assert "Essai" in client.get("/", headers=adm).get_data(as_text=True)
    r = client.put(f"/api/sites/{sid}", json={**site, "nom": "Essai 2"}, headers={**adm, **X})
    assert r.status_code == 200
    assert client.get(f"/admin/sites/{sid}", headers=adm).status_code == 200
    r = client.delete(f"/api/sites/{sid}", headers={**adm, **X})
    assert r.status_code == 200
    assert [a[0] for a in faux_authentik] == ["creer", "modifier", "supprimer"]
    assert "a supprimé le site" in client.get("/admin/journal", headers=adm).get_data(as_text=True)


def test_maj_api(client, adm, membre):
    assert client.get("/api/maj", headers=adm).status_code == 200
    assert client.get("/api/maj", headers=membre).status_code == 403


def test_404(client, adm):
    assert client.get("/nulle-part", headers=adm).status_code == 404
    assert client.get("/api/nulle-part", headers=adm).get_json()["ok"] is False


def test_deconnexion(client):
    r = client.get("/deconnexion")
    assert r.status_code == 302 and "sign_out" in r.headers["Location"]
