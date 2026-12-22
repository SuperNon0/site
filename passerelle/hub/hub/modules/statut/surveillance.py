"""Surveillance des sites : le hub relève la page de statut de chaque site et prévient par BotPanel.

Toutes les 60 secondes, pour chaque site « protégé » qui a une adresse locale (IP:port) :
  1. GET <adresse>/statut   (charte des sites : {"ok": true|false, "problemes": [...]})
  2. sinon GET <adresse>/sante (200 = va bien)
  3. sinon GET <adresse>/   (site sans page de statut : il doit au moins répondre, sans erreur 5xx)
Un site est « en panne » après 2 relevés ratés de suite (pas de réponse, erreur 5xx, ok: false).
Le hub envoie alors l'alerte site_en_panne (BOTPANEL_SLUG_PANNE), puis site_retabli quand le site
répond de nouveau ; chaque alerte est gardée (module alertes). Variables : {var:site} {var:adresse}
{var:probleme} {var:depuis}. Chaque relevé est noté pour la disponibilité sur 30 jours (module
disponibilite). En maintenance : on mesure, mais aucune alerte (elle part si la panne dure après).

Plusieurs processus gunicorn : un verrou de fichier fait qu'un seul relève (et notifie).
HUB_SURVEILLANCE=0 coupe la surveillance (développement).
"""

from __future__ import annotations

import logging
import os
import sqlite3
import time
from datetime import datetime, timezone

import requests

log = logging.getLogger(__name__)

INTERVALLE_S = 60
ECHECS_AVANT_ALERTE = 2
SCHEMA = """
CREATE TABLE IF NOT EXISTS surveillance (
    site_id   INTEGER PRIMARY KEY,
    etat      TEXT NOT NULL DEFAULT '',     -- ok | panne | '' (pas encore relevé)
    echecs    INTEGER NOT NULL DEFAULT 0,   -- relevés ratés de suite
    detail    TEXT NOT NULL DEFAULT '',     -- le dernier problème, en français simple
    depuis    TEXT NOT NULL DEFAULT '',     -- début de l'état actuel
    releve_le TEXT NOT NULL DEFAULT '',
    ms        INTEGER,                      -- dernier temps de réponse
    alerte    INTEGER NOT NULL DEFAULT 0    -- 1 : l'alerte de panne est partie
);
"""


def migrer(db) -> None:
    colonnes = {c["name"] for c in db.execute("PRAGMA table_info(surveillance)")}
    if "ms" not in colonnes:
        db.execute("ALTER TABLE surveillance ADD COLUMN ms INTEGER")
    if "alerte" not in colonnes:
        db.execute("ALTER TABLE surveillance ADD COLUMN alerte INTEGER NOT NULL DEFAULT 0")
        db.execute("UPDATE surveillance SET alerte = 1 WHERE etat = 'panne'")


def _maintenant() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def relever(cible: str, session: requests.Session | None = None) -> tuple[bool, str, int]:
    """(va bien ?, problème, temps de réponse en ms). Ne lève jamais."""
    s = session or requests
    base = cible.rstrip("/")
    get = lambda chemin: s.get(f"{base}{chemin}", timeout=8, allow_redirects=False, verify=False)  # noqa: E731
    t0 = time.monotonic()
    ms = lambda: int((time.monotonic() - t0) * 1000)  # noqa: E731
    try:
        r = get("/statut")
        duree = ms()
        try:
            d = r.json()
        except ValueError:
            d = None
        if isinstance(d, dict) and "ok" in d:          # page de statut de la charte
            if d["ok"] is False:
                return False, " ".join(d.get("problemes") or []) or "Le site signale un problème.", duree
            return True, "", duree
        t0 = time.monotonic()
        if get("/sante").status_code == 200:             # site plus ancien : simple « ok »
            return True, "", ms()
        t0 = time.monotonic()
        r = get("/")                                     # site sans page de statut (Proxmox…)
        return (r.status_code < 500, "" if r.status_code < 500 else f"Le site répond {r.status_code}.", ms())
    except requests.Timeout:
        return False, "Le site ne répond plus (délai dépassé).", ms()
    except requests.RequestException:
        return False, "Le site est injoignable (éteint, ou pare-feu).", ms()


def _en_maintenance(site_id: int) -> bool:
    try:
        from ..maintenance import active
        return active(site_id)
    except Exception:  # noqa: BLE001
        return False


def relever_tout(app=None, session: requests.Session | None = None) -> None:
    from ...db import get_db, journaliser
    from ...reglages_hub import appliquer, lire
    from ..alertes import alerter
    from ..disponibilite import debut_panne, fin_panne, noter
    db = get_db()
    cfg = (app or __import__("flask").current_app).config["HUB"]
    try:
        appliquer(cfg, lire(db))
    except Exception:  # noqa: BLE001
        pass
    sites = db.execute("SELECT id, nom, cible FROM sites WHERE type = 'protege' AND cible != ''").fetchall()
    avec = {s["id"] for s in sites}
    db.execute(f"DELETE FROM surveillance WHERE site_id NOT IN ({','.join('?' * len(avec)) or 'NULL'})",
               tuple(avec))
    db.commit()     # jamais d'écriture en cours pendant qu'on appelle les sites (sinon : « database is locked »)
    sess = session or requests.Session()
    for s in sites:
        ok, probleme, ms = relever(s["cible"], sess)
        maint = _en_maintenance(s["id"])
        noter(s["id"], ok, ms, maint)
        av = db.execute("SELECT * FROM surveillance WHERE site_id = ?", (s["id"],)).fetchone()
        etat, echecs, depuis, alerte = (av["etat"], av["echecs"], av["depuis"], av["alerte"]) if av else ("", 0, "", 0)
        echecs = 0 if ok else echecs + 1
        nouvel = etat
        if ok and etat != "ok":
            nouvel = "ok"
        elif not ok and echecs >= ECHECS_AVANT_ALERTE and etat != "panne":
            nouvel = "panne"
        ancien_depuis = depuis
        if nouvel != etat:
            depuis = _maintenant()
            if nouvel == "panne":
                debut_panne(s["id"], probleme)
                journaliser("surveillance", f"{s['nom']} : en panne ({probleme})" + (" — en maintenance" if maint else ""))
                alerte = 0
            elif etat == "panne":
                fin_panne(s["id"])
                journaliser("surveillance", f"{s['nom']} : de nouveau en ligne")
                if alerte and cfg.BOTPANEL_SLUG_RETABLI:
                    alerter("site_retabli", s["id"], s["nom"], "De nouveau en ligne.", adresse=s["cible"],
                            probleme="", depuis=ancien_depuis)
                alerte = 0
        if nouvel == "panne" and not alerte and not maint:
            # Pas d'alerte pendant la maintenance ; elle part si la panne dure après.
            alerter("site_en_panne", s["id"], s["nom"], probleme, adresse=s["cible"], probleme=probleme, depuis=depuis)
            alerte = 1
        db.execute("""INSERT INTO surveillance (site_id, etat, echecs, detail, depuis, releve_le, ms, alerte)
                      VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                      ON CONFLICT(site_id) DO UPDATE SET etat = excluded.etat, echecs = excluded.echecs,
                      detail = excluded.detail, depuis = excluded.depuis, releve_le = excluded.releve_le,
                      ms = excluded.ms, alerte = excluded.alerte""",
                   (s["id"], nouvel, echecs, probleme, depuis, _maintenant(), ms if ok else None, alerte))
        db.commit()


def demarrer(app) -> None:
    if os.environ.get("HUB_SURVEILLANCE", "1") == "0":
        return
    from ...outils import tache_unique
    tache_unique(app, "surveillance", INTERVALLE_S, relever_tout)


def etat(db: sqlite3.Connection, site_id: int) -> sqlite3.Row | None:
    return db.execute("SELECT * FROM surveillance WHERE site_id = ?", (site_id,)).fetchone()


def etats(db: sqlite3.Connection) -> dict[int, sqlite3.Row]:
    return {r["site_id"]: r for r in db.execute("SELECT * FROM surveillance")}
