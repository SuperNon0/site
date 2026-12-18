"""Lanceur MultiOutils : GET /api/lanceur/sites (seulement les sites avec un agent branché, le hub en premier)."""

from __future__ import annotations

import json

from conftest import entetes


def _site(app, nom, sd, agent=None, acces="membres"):
    from hub.db import get_db
    with app.app_context():
        db = get_db()
        sid = db.execute("INSERT INTO sites (nom, sous_domaine, cible, acces, type) VALUES (?, ?, ?, ?, 'protege')",
                         (nom, sd, "http://192.168.0.20:8080", acces)).lastrowid
        if agent is not None:
            db.execute("INSERT INTO agents (site_id, etat, maj_dispo, vu_le, connecte, revoque) VALUES (?, ?, ?, ?, ?, ?)",
                       (sid, json.dumps({"version": agent.get("version", "")}), json.dumps(agent.get("maj", {})),
                        agent.get("vu_le", "2026-12-15 20:00:00"), 1, agent.get("revoque", 0)))
        db.commit()
        return sid


def test_seulement_les_sites_avec_agent(app, client, adm):
    cine = _site(app, "Ciné", "cine", agent={"version": "29.2.0", "maj": {"nombre": 2, "version": "29.3.0"}})
    _site(app, "Sans agent", "rien")
    _site(app, "Jamais vu", "jamais", agent={"vu_le": ""})
    _site(app, "Coupé", "coupe", agent={"revoque": 1})
    d = client.get("/api/lanceur/sites", headers=adm).get_json()
    assert d["ok"] and d["format"] == 1
    noms = [s["nom"] for s in d["sites"]]
    assert noms == ["Passerelle", "Ciné"]
    hub, c = d["sites"]
    assert hub["id"] == 0 and hub["etat"] == "ok" and hub["version"] and hub["logo"].startswith("https://")
    assert c == {"id": cine, "nom": "Ciné", "adresse": "https://cine.super-nono.cc/",
                 "logo": c["logo"], "couleur": c["couleur"], "icone": "compass",
                 "ordre": 1, "etat": "ok", "version": "29.2.0", "nouvelle_version": "29.3.0"}
    assert c["logo"].startswith(f"https://super-nono.cc/marque/site-{cine}-192.png?v=")   # logo dessiné par le hub
    assert "vert" not in c["couleur"]


def test_maintenance_et_droits(app, client, adm):
    from hub.db import get_db
    sid = _site(app, "Proxmox", "proxmox", agent={}, acces="admins")
    with app.app_context():
        db = get_db()
        db.execute("INSERT INTO maintenance (site_id, message) VALUES (?, 'x')", (sid,))
        db.commit()
    d = client.get("/api/lanceur/sites", headers=adm).get_json()
    assert [s["etat"] for s in d["sites"] if s["id"] == sid] == ["maintenance"]
    # Un membre ne voit pas un site réservé aux admins.
    m = client.get("/api/lanceur/sites", headers=entetes("ami@exemple.fr", admin=False)).get_json()
    assert [s["id"] for s in m["sites"]] == [0]


def test_sans_connexion_401_json(client):
    r = client.get("/api/lanceur/sites", headers={"Accept": "application/json"})
    assert r.status_code == 401 and r.is_json and r.get_json()["ok"] is False


def test_aiguillage_401_json():
    from pathlib import Path
    conf = (Path(__file__).resolve().parents[2] / "aiguillage" / "passerelle.conf.template").read_text()
    assert "location ^~ /api/lanceur/" in conf and "return 401" in conf and "error_page 301 302 303 307" in conf
