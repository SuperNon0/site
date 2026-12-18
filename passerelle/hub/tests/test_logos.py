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
