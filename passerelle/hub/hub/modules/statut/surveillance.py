"""Surveillance des sites : le hub relève la page de statut de chaque site et prévient par BotPanel.

Toutes les 2 minutes, pour chaque site « protégé » qui a une adresse locale (IP:port) :
  1. GET <adresse>/statut   (charte des sites : {"ok": true|false, "problemes": [...]})
  2. sinon GET <adresse>/sante (200 = va bien)
  3. sinon GET <adresse>/   (site sans page de statut : il doit au moins répondre, sans erreur 5xx)
Un site est « en panne » après 2 relevés ratés de suite (pas de réponse, erreur 5xx, ok: false).
Le hub envoie alors la notification BotPanel BOTPANEL_SLUG_PANNE, puis BOTPANEL_SLUG_RETABLI
quand le site répond de nouveau. Variables : {var:site} {var:adresse} {var:probleme} {var:depuis}.

Plusieurs processus gunicorn : un verrou de fichier fait qu'un seul relève (et notifie).
HUB_SURVEILLANCE=0 coupe la surveillance (développement).
"""

from __future__ import annotations

import fcntl
import logging
import os
import sqlite3
import threading
import time
from datetime import datetime, timezone
from pathlib import Path

import requests

log = logging.getLogger(__name__)

INTERVALLE_S = 120
ECHECS_AVANT_ALERTE = 2
SCHEMA = """
CREATE TABLE IF NOT EXISTS surveillance (
    site_id   INTEGER PRIMARY KEY,
    etat      TEXT NOT NULL DEFAULT '',     -- ok | panne | '' (pas encore relevé)
    echecs    INTEGER NOT NULL DEFAULT 0,   -- relevés ratés de suite
    detail    TEXT NOT NULL DEFAULT '',     -- le dernier problème, en français simple
    depuis    TEXT NOT NULL DEFAULT '',     -- début de l'état actuel
    releve_le TEXT NOT NULL DEFAULT ''
);
"""


def _maintenant() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def relever(cible: str, session: requests.Session | None = None) -> tuple[bool, str]:
    """(va bien ?, problème). Ne lève jamais."""
    s = session or requests
    base = cible.rstrip("/")
    get = lambda chemin: s.get(f"{base}{chemin}", timeout=8, allow_redirects=False, verify=False)  # noqa: E731
    try:
        r = get("/statut")
        try:
            d = r.json()
        except ValueError:
            d = None
        if isinstance(d, dict) and "ok" in d:          # page de statut de la charte
            if d["ok"] is False:
                return False, " ".join(d.get("problemes") or []) or "Le site signale un problème."
            return True, ""
        if get("/sante").status_code == 200:             # site plus ancien : simple « ok »
            return True, ""
        r = get("/")                                     # site sans page de statut (Proxmox…)
        return (r.status_code < 500, "" if r.status_code < 500 else f"Le site répond {r.status_code}.")
    except requests.Timeout:
        return False, "Le site ne répond plus (délai dépassé)."
    except requests.RequestException:
        return False, "Le site est injoignable (éteint, ou pare-feu)."


def _relever_tout(app) -> None:
    from ...botpanel import notifier
    from ...db import journaliser
    from ...reglages_hub import appliquer, lire
    with app.app_context():
        from ...db import get_db
        db = get_db()
        db.executescript(SCHEMA)
        cfg = app.config["HUB"]
        try:
            appliquer(cfg, lire(db))
        except Exception:  # noqa: BLE001
            pass
        sites = db.execute("SELECT id, nom, cible FROM sites WHERE type = 'protege' AND cible != ''").fetchall()
        avec = {s["id"] for s in sites}
        db.execute(f"DELETE FROM surveillance WHERE site_id NOT IN ({','.join('?' * len(avec)) or 'NULL'})",
                   tuple(avec))
        sess = requests.Session()
        for s in sites:
            ok, probleme = relever(s["cible"], sess)
            av = db.execute("SELECT * FROM surveillance WHERE site_id = ?", (s["id"],)).fetchone()
            etat, echecs, depuis = (av["etat"], av["echecs"], av["depuis"]) if av else ("", 0, "")
            echecs = 0 if ok else echecs + 1
            nouvel = etat
            if ok and etat != "ok":
                nouvel = "ok"
            elif not ok and echecs >= ECHECS_AVANT_ALERTE and etat != "panne":
                nouvel = "panne"
            if nouvel != etat:
                ancien_depuis, depuis = depuis, _maintenant()
                if nouvel == "panne":
                    notifier(cfg.BOTPANEL_SLUG_PANNE, site=s["nom"], adresse=s["cible"], probleme=probleme, depuis=depuis)
                    journaliser("surveillance", f"{s['nom']} : en panne ({probleme})")
                elif etat == "panne":
                    notifier(cfg.BOTPANEL_SLUG_RETABLI, site=s["nom"], adresse=s["cible"], probleme="",
                             depuis=ancien_depuis)
                    journaliser("surveillance", f"{s['nom']} : de nouveau en ligne")
            db.execute("""INSERT INTO surveillance (site_id, etat, echecs, detail, depuis, releve_le)
                          VALUES (?, ?, ?, ?, ?, ?)
                          ON CONFLICT(site_id) DO UPDATE SET etat = excluded.etat, echecs = excluded.echecs,
                          detail = excluded.detail, depuis = excluded.depuis, releve_le = excluded.releve_le""",
                       (s["id"], nouvel, echecs, probleme, depuis, _maintenant()))
            db.commit()


def demarrer(app) -> None:
    if os.environ.get("HUB_SURVEILLANCE", "1") == "0":
        return
    verrou = Path(app.config["HUB"].DATA_DIR) / "surveillance.lock"

    def boucle():
        fichier = None
        while True:
            try:
                if fichier is None:
                    verrou.parent.mkdir(parents=True, exist_ok=True)
                    f = open(verrou, "a")  # noqa: SIM115 — gardé ouvert : il tient le verrou
                    try:
                        fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
                        fichier = f
                    except OSError:
                        f.close()      # un autre processus relève déjà
                if fichier is not None:
                    _relever_tout(app)
            except Exception:  # noqa: BLE001 — la surveillance ne doit jamais s'arrêter
                log.exception("Surveillance des sites")
            time.sleep(INTERVALLE_S)

    threading.Thread(target=boucle, name="surveillance", daemon=True).start()


def etats(db: sqlite3.Connection) -> dict[int, sqlite3.Row]:
    db.executescript(SCHEMA)
    return {r["site_id"]: r for r in db.execute("SELECT * FROM surveillance")}
