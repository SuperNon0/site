"""Comptes du site (modules qui se parlent, brique 1) : la liste des personnes qui peuvent ouvrir chaque
site, tirée d'Authentik et posée dans son site.json (« comptes »). Le kit la rend par kit.comptes().

Authentik reste la seule source : le hub n'en garde qu'une copie de travail (table site_comptes), refaite
toutes les 5 minutes et tout de suite après un changement dans Accès. Jamais de mot de passe ni de jeton :
id (l'e-mail en minuscules, comme kit.proprietaire), nom, e-mail, groupes, admin.
"""

from __future__ import annotations

import json
import logging

from ...db import get_db
from ...outils import tache_unique
from .. import Contrat

log = logging.getLogger("hub.comptes")

SCHEMA = """
CREATE TABLE IF NOT EXISTS site_comptes (
    site_id INTEGER PRIMARY KEY,
    comptes TEXT NOT NULL DEFAULT '[]',
    maj     TEXT NOT NULL DEFAULT (datetime('now'))
);
"""
LIMITE = 500


def _compte(p: dict) -> dict:
    return {"id": p["email"].strip().lower(), "nom": p["nom"], "email": p["email"].strip(),
            "groupes": sorted(p["groupes"]), "admin": bool(p["admin"])}


def rafraichir(_app=None) -> int:
    """Relit Authentik et remet la liste de chaque site. Rend le nombre de sites mis à jour."""
    from ..acces import _lire
    d = _lire()
    db = get_db()
    vus = []
    for s in d["sites"]:
        comptes = sorted((_compte(p) for p in s["ouvrent"] if p.get("email")), key=lambda c: (c["nom"].lower(), c["id"]))
        texte = json.dumps(comptes[:LIMITE], ensure_ascii=False)
        db.execute("INSERT INTO site_comptes (site_id, comptes) VALUES (?, ?) ON CONFLICT(site_id) DO UPDATE "
                   "SET comptes = excluded.comptes, maj = datetime('now') WHERE site_comptes.comptes != excluded.comptes",
                   (s["id"], texte))
        vus.append(s["id"])
    if vus:
        db.execute(f"DELETE FROM site_comptes WHERE site_id NOT IN ({','.join('?' * len(vus))})", vus)
    else:
        db.execute("DELETE FROM site_comptes")
    db.commit()
    return len(vus)


def rafraichir_sans_erreur() -> None:
    """Après un changement dans Accès : la liste suit tout de suite ; une panne d'Authentik n'y change rien."""
    try:
        rafraichir()
    except Exception:  # noqa: BLE001
        log.warning("Comptes des sites : Authentik injoignable, la liste suivra au prochain tour.")


def comptes(site_id: int) -> list[dict]:
    r = get_db().execute("SELECT comptes FROM site_comptes WHERE site_id = ?", (site_id,)).fetchone()
    try:
        return json.loads(r["comptes"]) if r else []
    except ValueError:
        return []


def groupes_connus(email: str) -> list[str] | None:
    """Les groupes de cette personne d'après Authentik ; [] si personne ne la connaît ; None si rien n'a été lu."""
    lignes = get_db().execute("SELECT comptes FROM site_comptes WHERE comptes != '[]'").fetchall()
    if not lignes:
        return None
    email = email.strip().lower()
    for r in lignes:
        for c in json.loads(r["comptes"]):
            if c["id"] == email:
                return c["groupes"]
    return []


CONTRAT = Contrat(
    id="comptes", titre="Comptes du site", commun=True,
    description="La liste des personnes qui peuvent ouvrir chaque site, venue d'Authentik, envoyée au site.",
    schema=SCHEMA,
    site_json=lambda site_id: {"comptes": comptes(site_id)} if site_id else {},
    demarrer=lambda app: tache_unique(app, "comptes", 300, rafraichir),
)
