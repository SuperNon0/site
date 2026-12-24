"""Maintenance (panel 2.9) : un site « en maintenance » affiche un bandeau à tout le monde, n'envoie
aucune alerte de panne et est sauté par « Tout mettre à jour ». Fin automatique à l'heure choisie."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

from flask import Blueprint, jsonify, request

from ...db import get_db, journaliser
from ...identite import admin
from ...outils import json_err, maintenant, qui, tache_unique
from .. import Contrat

bp = Blueprint("maintenance", __name__)

SCHEMA = """
CREATE TABLE IF NOT EXISTS maintenance (
    site_id INTEGER PRIMARY KEY,
    message TEXT NOT NULL DEFAULT '',
    debut   TEXT NOT NULL DEFAULT (datetime('now')),
    fin     TEXT NOT NULL DEFAULT '',      -- '' = jusqu'à ce qu'on l'éteigne
    par     TEXT NOT NULL DEFAULT ''
);
"""
MESSAGE_DEFAUT = "Le site est en maintenance : il revient très vite."


def etat(site_id: int) -> dict:
    """{"actif", "message", "fin" (ISO ou None), "debut"} ; une maintenance dont la fin est passée est éteinte."""
    m = get_db().execute("SELECT * FROM maintenance WHERE site_id = ?", (site_id,)).fetchone()
    if not m or site_id == 0 or (m["fin"] and m["fin"] <= maintenant()):
        return {"actif": False, "message": "", "fin": None, "debut": None}
    fin = m["fin"].replace(" ", "T") + "Z" if m["fin"] else None
    return {"actif": True, "message": m["message"] or MESSAGE_DEFAUT, "fin": fin, "debut": m["debut"]}


def active(site_id: int) -> bool:
    return etat(site_id)["actif"]


def finir_expirees(_app=None) -> None:
    db = get_db()
    for m in db.execute("SELECT * FROM maintenance WHERE fin != '' AND fin <= ?", (maintenant(),)).fetchall():
        db.execute("DELETE FROM maintenance WHERE site_id = ?", (m["site_id"],))
        db.commit()
        from ..agents import site_info
        nom = (site_info(m["site_id"]) or {"nom": f"site {m['site_id']}"})["nom"]
        journaliser("panel", f"{nom} : fin automatique de la maintenance")


def _site_json(site_id: int) -> dict:
    e = etat(site_id)
    return {"maintenance": {"actif": e["actif"], "message": e["message"], "fin": e["fin"]}}


CONTRAT = Contrat(
    id="maintenance", titre="Maintenance", commun=True,
    description="Mettre un site en maintenance : bandeau pour tous, pas d'alerte de panne.",
    schema=SCHEMA, site_json=_site_json,
    demarrer=lambda app: tache_unique(app, "maintenance", 30, finir_expirees),
)


@bp.put("/api/panel/sites/<int:site_id>/maintenance")
@admin
def api_maintenance(site_id):
    from ..agents import site_info
    info = site_info(site_id)
    if info is None:
        return json_err("Site inconnu.", 404)
    if site_id == 0:     # la passerelle n'a pas de maintenance : elle ne couperait rien (Noë, 9/12)
        return json_err("La Passerelle n'a pas de mode maintenance.", 400)
    d = request.get_json(silent=True) or {}
    db = get_db()
    if not d.get("actif"):
        db.execute("DELETE FROM maintenance WHERE site_id = ?", (site_id,))
        db.commit()
        journaliser(qui(), f"{info['nom']} : maintenance finie")
        return jsonify({"ok": True, "maintenance": etat(site_id)})
    message = str(d.get("message") or "").strip()[:200]
    try:
        minutes = int(d.get("minutes") or 0)
    except (TypeError, ValueError):
        return json_err("Durée invalide.", 422)
    if not 0 <= minutes <= 7 * 24 * 60:
        return json_err("La durée va de quelques minutes à 7 jours.", 422)
    fin = ((datetime.now(timezone.utc) + timedelta(minutes=minutes)).strftime("%Y-%m-%d %H:%M:%S")
           if minutes else "")
    db.execute("INSERT INTO maintenance (site_id, message, fin, par) VALUES (?, ?, ?, ?) ON CONFLICT(site_id) DO "
               "UPDATE SET message = excluded.message, fin = excluded.fin, par = excluded.par",
               (site_id, message, fin, qui()))
    db.commit()
    journaliser(qui(), f"{info['nom']} : maintenance" + (f" pendant {minutes} min" if minutes else ""))
    return jsonify({"ok": True, "maintenance": etat(site_id)})
