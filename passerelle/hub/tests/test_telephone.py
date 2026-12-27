"""Appli « Mes sites » (/telephone/) : écran façon iPhone, installable à part, réglages à elle."""

from __future__ import annotations

import json

from conftest import entetes


def _ajouter_site(app, nom, sd, acces="membres", groupes="", lien=""):
    from hub.db import get_db
    with app.app_context():
        db = get_db()
        db.execute("INSERT INTO sites (nom, sous_domaine, cible, lien, acces, groupes) VALUES (?, ?, ?, ?, ?, ?)",
                   (nom, sd, "http://192.168.0.20:8080", lien, acces, groupes))
        db.commit()


def test_installation_sans_connexion(client):
    m = client.get("/telephone/manifest.webmanifest")
    assert m.status_code == 200
    d = m.get_json()
    assert d["start_url"] == "/telephone/" and d["scope"] == "/telephone/" and d["display"] == "standalone"
    assert {"192x192", "512x512"} <= {i["sizes"] for i in d["icons"]}
    assert any(i.get("purpose") == "maskable" for i in d["icons"])
    for nom in ("192", "512", "maskable", "180"):
        r = client.get(f"/telephone/icone-{nom}.png")
        assert r.status_code == 200 and r.data[:8] == b"\x89PNG\r\n\x1a\n"
    from PIL import Image
    import io
    assert Image.open(io.BytesIO(client.get("/telephone/icone-180.png").data)).mode == "RGB"   # sans transparence
    sw = client.get("/telephone/sw.js")
    assert sw.status_code == 200 and "tel-" in sw.get_data(as_text=True)


def test_chemins_ouverts_dans_authentik():
    import re
    from hub.sites import SKIP_HUB
    ouverts = [re.compile(l) for l in SKIP_HUB.splitlines()]
    for p in ("/telephone/manifest.webmanifest", "/telephone/sw.js", "/telephone/icone-180.png"):
        assert any(r.match(p) for r in ouverts), p
    for p in ("/telephone/", "/api/telephone/etat"):
        assert not any(r.match(p) for r in ouverts), p


def test_page_et_cadres(client, adm):
    assert client.get("/telephone/").status_code == 401
    r = client.get("/telephone/", headers=adm)
    assert r.status_code == 200
    html = r.get_data(as_text=True)
    assert "/telephone/manifest.webmanifest" in html and "apple-touch-icon" in html
    # Le hub peut s'afficher dans l'appli, mais seulement depuis le domaine.
    assert "X-Frame-Options" not in r.headers
    assert "frame-ancestors" in r.headers["Content-Security-Policy"]
    assert client.get("/telephone", headers=adm).status_code == 301


def test_sites_selon_les_droits(app, client, adm, membre):
    _ajouter_site(app, "Ciné", "cine")
    _ajouter_site(app, "Proxmox", "proxmox", acces="admins")
    _ajouter_site(app, "Famille", "famille", groupes="famille")
    _ajouter_site(app, "Ailleurs", "lien-ailleurs", lien="https://exemple.org/")
    noms = lambda h: [s["nom"] for s in client.get("/api/telephone/etat", headers=h).get_json()["sites"]]  # noqa: E731
    assert set(noms(adm)) >= {"Ciné", "Proxmox", "Famille", "Ailleurs"}
    assert "Proxmox" not in noms(membre) and "Famille" not in noms(membre) and "Ciné" in noms(membre)
    sites = {s["nom"]: s for s in client.get("/api/telephone/etat", headers=adm).get_json()["sites"]}
    assert sites["Ciné"]["cadre"] is True and sites["Ciné"]["url"].startswith("https://cine.")
    assert sites["Ailleurs"]["cadre"] is False          # un lien hors du domaine s'ouvre à part


def test_reglages_par_personne(client, adm, membre):
    reg = {"fond": "aurore", "ordre": ["hub", "3"], "t": 5}
    assert client.put("/api/telephone/reglages", data=json.dumps(reg), headers=adm).status_code == 403  # sans X-Hub
    h = {**adm, "X-Hub": "1", "Content-Type": "application/json"}
    assert client.put("/api/telephone/reglages", data=json.dumps(reg), headers=h).get_json()["ok"]
    assert client.get("/api/telephone/etat", headers=adm).get_json()["reglages"]["fond"] == "aurore"
    assert client.get("/api/telephone/etat", headers=membre).get_json()["reglages"] == {}
    # Une vraie photo (300 Ko à 1 Mo) : gardée sur le compte. Avant le 24/12/2026 tout était refusé au-delà de 64 Ko.
    photo = {"photo": "x" * (900 * 1024), "t": 9}
    assert client.put("/api/telephone/reglages", data=json.dumps(photo), headers=h).status_code == 200
    d = client.get("/api/telephone/etat?t=9", headers=adm).get_json()
    assert d["reglages"] is None and d["garde"] == 9          # le téléphone les a déjà
    assert client.get("/api/telephone/etat?t=12", headers=adm).get_json()["garde"] == 9    # à lui de renvoyer
    assert len(client.get("/api/telephone/etat", headers=adm).get_json()["reglages"]["photo"]) == 900 * 1024
    gros = {"photo": "x" * (4 * 1024 * 1024)}
    assert client.put("/api/telephone/reglages", data=json.dumps(gros), headers=h).status_code == 413
    assert client.put("/api/telephone/reglages", data="[1]", headers=h).status_code == 400


def test_photo_renvoyee_seulement_si_elle_change(client, adm):
    """Déplacer une icône ne renvoie plus la photo de fond (jusqu'à 3 Mo) : le téléphone envoie son empreinte."""
    h = {**adm, "X-Hub": "1", "Content-Type": "application/json"}
    envoyer = lambda r: client.put("/api/telephone/reglages", data=json.dumps(r), headers=h)  # noqa: E731
    lire = lambda: client.get("/api/telephone/etat", headers=adm).get_json()["reglages"]  # noqa: E731
    legere = {"ordre": ["3"], "photo": None, "photo_pareille": "5-abc", "t": 2}
    assert envoyer(legere).status_code == 409           # le compte n'a pas de photo : à renvoyer
    assert envoyer({"photo": "image", "photo_empreinte": "5-abc", "t": 1}).status_code == 200
    assert envoyer(legere).status_code == 200
    assert lire() == {"ordre": ["3"], "photo": "image", "photo_empreinte": "5-abc", "t": 2}
    assert envoyer({**legere, "photo_pareille": "5-autre"}).status_code == 409 and lire()["photo"] == "image"
    assert envoyer({"photo": "", "photo_empreinte": "", "t": 3}).status_code == 200 and lire()["photo"] == ""
