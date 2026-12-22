"""Logos des sites dessinés par le hub (module logos)."""

from __future__ import annotations

import json

from hub import logos

X = {"X-Hub": "1"}


def test_dessin_de_chaque_symbole():
    for s in logos.ORDRE:
        for plein in (False, True):
            im = logos.png({"symbole": s, "lettre": "C"}, "rose", 64, plein)
            assert im.size == (64, 64)
            assert im.mode == ("RGB" if plein else "RGBA")   # maskable et iPhone : sans transparence
        assert logos.svg({"symbole": s}).startswith('<svg class="logo"')


def test_normaliser():
    assert logos.normaliser(None, "ciné") == {"symbole": "lettre", "touche": True, "lettre": "C"}
    assert logos.normaliser({"symbole": "inconnu", "touche": "0"}, "x")["symbole"] == "lettre"
    assert logos.normaliser({"symbole": "cine", "touche": False}, "x")["touche"] is False
    assert logos.empreinte({"symbole": "cine"}, "rose") != logos.empreinte({"symbole": "cine"}, "or")


def test_logo_d_un_site(client, adm, faux_authentik, app):
    site = {"type": "protege", "nom": "Ciné", "sous_domaine": "cine", "cible": "192.168.0.50:8000",
            "acces": "membres", "icone": "compass", "logo": {"symbole": "cine", "touche": True, "lettre": "C"}}
    r = client.post("/api/sites", json=site, headers={**adm, **X})
    assert r.status_code == 200, r.get_json()
    sid = r.get_json()["id"]
    with app.app_context():
        from hub.db import get_db
        ligne = get_db().execute("SELECT logo, icone FROM sites WHERE id=?", (sid,)).fetchone()
        assert json.loads(ligne["logo"])["symbole"] == "cine"
        assert ligne["icone"] == "film"                     # l'icône du menu suit le symbole
        from hub.modules.logos import _site_json
        ic = _site_json(sid)["icone"]
    assert set(ic["fichiers"]) == {"icone-192.png", "icone-512.png", "icone-maskable.png", "apple-touch-icon.png"}
    # Les images, ouvertes sans connexion.
    for taille in ("192", "512", "maskable", "180"):
        r = client.get(f"/marque/site-{sid}-{taille}.png")
        assert r.status_code == 200 and r.data.startswith(b"\x89PNG"), taille
    assert client.get("/marque/site-999-192.png").status_code == 404
    # La fiche montre le choix, l'accueil le logo.
    assert "data-logo-choix" in client.get(f"/admin/sites/{sid}", headers=adm).get_data(as_text=True)
    assert 'class="logo"' in client.get("/", headers=adm).get_data(as_text=True)


def test_logo_du_hub(client, adm, membre):
    assert client.put("/api/logos/hub", json={"symbole": "carres"}, headers={**membre, **X}).status_code == 403
    r = client.put("/api/logos/hub", json={"symbole": "carres", "touche": False}, headers={**adm, **X})
    assert r.status_code == 200 and r.get_json()["logo"]["symbole"] == "carres"
    assert client.get("/marque/icone-192.png").status_code == 200
    assert "Logo du hub" in client.get("/parametres", headers=adm).get_data(as_text=True)


def _silhouette() -> str:
    import base64
    import io

    from PIL import Image, ImageDraw
    im = Image.new("RGBA", (128, 128), (0, 0, 0, 0))
    ImageDraw.Draw(im).ellipse((10, 10, 118, 118), fill=(255, 255, 255, 255))
    b = io.BytesIO()
    im.save(b, "PNG")
    return base64.b64encode(b.getvalue()).decode()


def test_icones_de_multioutils(client, adm, app):
    import re as _re
    r = client.post("/api/panel/nouveau", headers={**adm, **X}, json={
        "genre": "logiciel", "nom": "MultiOutils (logiciel)",
        "dossier_pc": r"%LOCALAPPDATA%\Programs\MultiOutils\resources"})
    jeton = _re.search(r"-Jeton (\S+)", r.get_json()["commande"]).group(1)
    auth = {"Authorization": f"Bearer {jeton}"}
    corps = {"icones": [{"id": "rond-1", "nom": "Rond", "png": _silhouette()}]}
    assert client.put("/api/site/v1/logos", json=corps).status_code == 401
    assert client.put("/api/site/v1/logos", json={"icones": [{"id": "Mauvais id!", "png": _silhouette()}]},
                      headers=auth).status_code == 422
    assert client.put("/api/site/v1/logos", json={"icones": [{"id": "x", "png": "AAAA"}]}, headers=auth).status_code == 422
    r = client.put("/api/site/v1/logos", json=corps, headers=auth)
    assert r.status_code == 200 and r.get_json()["icones"] == 1
    # La silhouette est ouverte, et proposée dans le choix du logo.
    assert client.get("/marque/perso-rond-1.png").data.startswith(b"\x89PNG")
    assert "perso:rond-1" in client.get("/parametres", headers=adm).get_data(as_text=True)
    # Le hub la prend comme logo : SVG avec la silhouette, PNG dessinés.
    r = client.put("/api/logos/hub", json={"symbole": "perso:rond-1"}, headers={**adm, **X})
    assert r.status_code == 200 and "/marque/perso-rond-1.png" in r.get_json()["svg"]
    r = client.get("/marque/icone-512.png")
    assert r.status_code == 200
    import io

    from PIL import Image
    im = Image.open(io.BytesIO(r.data)).convert("RGB")
    assert im.getpixel((256, 256)) == logos._rgb(logos.ACCENTS["lavande"][1])   # encre au milieu
    assert im.getpixel((60, 256)) == logos._rgb(logos.ACCENTS["lavande"][0])    # fond de l'accent


def test_panel_montre_les_logos(client, adm):
    """Noë, 19/12/2026 : les cartes du panel et la page Mises à jour montrent les logos, plus les icônes au trait."""
    for page in ("/panel", "/panel/mises-a-jour", "/panel/nouveautes"):
        r = client.get(page, headers=adm)
        if r.status_code == 404:
            continue
        assert r.status_code == 200, page
        if page == "/panel":
            assert 'li-ic logo-ic' in r.get_data(as_text=True)


def test_logo_du_site_pour_sa_barre(client, adm, faux_authentik):
    """Noë, 22/12/2026 : en haut de la barre d'un site, le logo du site (pas celui de la Passerelle). Ouvert, sans cookie."""
    client.post("/api/sites", headers={**adm, **X}, json={
        "type": "protege", "nom": "Bot Panel", "sous_domaine": "botpanel", "cible": "192.168.0.170:8080",
        "acces": "admins", "icone": "chat", "logo": {"symbole": "bulle", "touche": True, "lettre": "B"}})
    r = client.get("/commun/v1/logo-site/botpanel.super-nono.cc.svg")
    assert r.status_code == 200 and r.mimetype == "image/svg+xml"
    assert r.get_data(as_text=True).startswith('<svg class="logo"')
    assert r.headers["Access-Control-Allow-Origin"] == "*"
    assert client.get("/commun/v1/logo-site/inconnu.super-nono.cc.svg").status_code == 404
    assert client.get("/commun/v1/logo-site/botpanel.ailleurs.com.svg").status_code == 404
