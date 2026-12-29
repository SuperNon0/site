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
Tous les sites sont relevés en même temps, avec un délai maximum (DELAI_S) : un site muet ne retarde pas les autres.
Quand quelqu'un regarde la page Sites, un relevé rapide (rafraichir) remet à jour ce qui va bien ; il ne décide jamais
d'une panne : les pannes et les alertes restent au relevé de chaque minute.

HUB_SURVEILLANCE=0 coupe la surveillance (développement).
"""

from __future__ import annotations

import logging
import os
import sqlite3
import threading
import time
from datetime import datetime, timedelta, timezone

import requests

log = logging.getLogger(__name__)

INTERVALLE_S = 60
ECHECS_AVANT_ALERTE = 2
DELAI_S = 25                # un relevé complet au plus : au-delà, le site compte comme muet
RAPIDE_S, RAPIDE_DELAI_S = 20, 4        # page Sites ouverte : au plus un relevé rapide toutes les 20 s, 4 s par site
MUET = (False, "Le site ne répond plus (délai dépassé).", 0)
SCHEMA = """
CREATE TABLE IF NOT EXISTS surveillance (
    site_id   INTEGER PRIMARY KEY,
    etat      TEXT NOT NULL DEFAULT '',     -- ok | panne | '' (pas encore relevé)
    echecs    INTEGER NOT NULL DEFAULT 0,   -- relevés ratés de suite
    detail    TEXT NOT NULL DEFAULT '',     -- le dernier problème, en français simple
    depuis    TEXT NOT NULL DEFAULT '',     -- début de l'état actuel
    releve_le TEXT NOT NULL DEFAULT '',
    ms        INTEGER,                      -- dernier temps de réponse
    alerte    INTEGER NOT NULL DEFAULT 0,   -- 1 : l'alerte de panne est partie
    lent_depuis TEXT NOT NULL DEFAULT '',   -- bien plus lent que d'habitude depuis…
    habituel  INTEGER                       -- son temps de réponse habituel, quand il est lent
);
"""


def migrer(db) -> None:
    colonnes = {c["name"] for c in db.execute("PRAGMA table_info(surveillance)")}
    if "ms" not in colonnes:
        db.execute("ALTER TABLE surveillance ADD COLUMN ms INTEGER")
    if "alerte" not in colonnes:
        db.execute("ALTER TABLE surveillance ADD COLUMN alerte INTEGER NOT NULL DEFAULT 0")
        db.execute("UPDATE surveillance SET alerte = 1 WHERE etat = 'panne'")
    if "lent_depuis" not in colonnes:
        db.execute("ALTER TABLE surveillance ADD COLUMN lent_depuis TEXT NOT NULL DEFAULT ''")
        db.execute("ALTER TABLE surveillance ADD COLUMN habituel INTEGER")


def _maintenant() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


# Les sites sans page de statut (Proxmox, PDF…) : l'adresse qui a répondu, pour ne pas en essayer trois chaque minute.
# Une page de statut ajoutée depuis est vue au plus tard une heure après.
_SANS_STATUT: dict[str, tuple[str, float]] = {}
SANS_STATUT_S = 3600


def relever(cible: str, session: requests.Session | None = None, delai: float = 8) -> tuple[bool, str, int]:
    """(va bien ?, problème, temps de réponse en ms). Ne lève jamais."""
    s = session or requests
    base = cible.rstrip("/")
    connu, depuis = _SANS_STATUT.get(base, ("", 0.0))
    get = lambda chemin: s.get(f"{base}{chemin}", timeout=delai, allow_redirects=False, verify=False)  # noqa: E731
    t0 = time.monotonic()
    ms = lambda: int((time.monotonic() - t0) * 1000)  # noqa: E731
    try:
        if connu and time.monotonic() - depuis < SANS_STATUT_S:
            code = get(connu).status_code
            if code == 200 or (connu == "/" and code < 500):
                return True, "", ms()
            _SANS_STATUT.pop(base, None)        # quelque chose a changé : on refait le tour complet
            t0 = time.monotonic()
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
            _SANS_STATUT[base] = ("/sante", time.monotonic())
            return True, "", ms()
        t0 = time.monotonic()
        r = get("/")                                     # site sans page de statut (Proxmox…)
        if r.status_code < 500:
            _SANS_STATUT[base] = ("/", time.monotonic())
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
    from ...outils import en_parallele
    from ...reglages_hub import appliquer, lire
    from ..alertes import alerter, seuils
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
    regles = seuils.lire()
    patience = max(ECHECS_AVANT_ALERTE, int(regles["panne"]))       # un relevé par minute : N ratés = N minutes
    for s, (ok, probleme, ms) in en_parallele(sites, lambda s: relever(s["cible"], session), DELAI_S, MUET):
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
        if nouvel == "panne" and not alerte and not maint and echecs >= patience:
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
    _lenteurs(sites, regles["lent"])


LENTS_ENSEMBLE = 3      # autant de sites lents en même temps : c'est le serveur (sauvegarde…), pas chaque site


def _lenteurs(sites, reglage: str) -> None:
    """Les sites bien plus lents que d'habitude depuis 10 minutes : une alerte par épisode (Mes alertes, 24/12/2026)."""
    from ...db import get_db, journaliser
    from ..alertes import alerter
    from ...outils import cfg
    from ..disponibilite import lenteur
    db = get_db()
    if reglage == "non":
        db.execute("UPDATE surveillance SET lent_depuis = '', habituel = NULL WHERE lent_depuis != ''")
        db.commit()
        return
    avant = etats(db)
    nouveaux = []
    for s in sites:
        av = avant.get(s["id"])
        deja = bool(av and av["lent_depuis"])
        lent, actuel, base = lenteur(s["id"], int(reglage), deja) if av and av["etat"] == "ok" else (False, None, None)
        if lent and not deja:
            nouveaux.append((s, actuel, base))
        if lent != deja:
            db.execute("UPDATE surveillance SET lent_depuis = ?, habituel = ? WHERE site_id = ?",
                       (_maintenant() if lent else "", base if lent else None, s["id"]))
            journaliser("surveillance", f"{s['nom']} : " + (f"lent ({actuel} ms au lieu de {base} ms)" if lent
                                                          else "temps de réponse redevenu normal" if av["etat"] == "ok" else "en panne, plus seulement lent"))
    db.commit()
    lents = [e for e in etats(db).values() if e["lent_depuis"]]
    if nouveaux and len(lents) >= LENTS_ENSEMBLE:
        # Une seule alerte pour tous, et seulement au moment où ça devient général.
        if len(lents) - len(nouveaux) < LENTS_ENSEMBLE:
            hub = cfg().HUB_URL.rstrip("/")
            alerter("site_lent", None, "Le serveur", f"{len(lents)} sites sont lents en même temps : c'est sans doute le "
                    "serveur (sauvegarde, disque), pas les sites.", actuel="", habituel="", depuis=_maintenant(),
                    site_id="", lien=hub, fiche=f"{hub}/panel/machines")
        return
    for s, actuel, base in nouveaux:
        alerter("site_lent", s["id"], s["nom"], f"Répond en {actuel} ms au lieu de {base} ms depuis 10 minutes.",
                actuel=f"{actuel} ms", habituel=f"{base} ms", depuis=_maintenant())


_RAPIDE = threading.Lock()


def rafraichir(app) -> bool:
    """Quelqu'un regarde la page Sites : relevé rapide en arrière-plan, sans faire attendre la page. Rend True s'il
    est lancé. Un site qui ne répond pas garde son dernier relevé (et son heure) jusqu'au relevé de chaque minute."""
    if os.environ.get("HUB_SURVEILLANCE", "1") == "0" or not _RAPIDE.acquire(blocking=False):
        return False

    def travail():
        try:
            with app.app_context():
                relever_vite()
        except Exception:  # noqa: BLE001 — la page est déjà affichée ; le relevé de chaque minute repassera
            log.exception("Relevé rapide")
        finally:
            _RAPIDE.release()
    threading.Thread(target=travail, name="releve-rapide", daemon=True).start()
    return True


def relever_vite(session: requests.Session | None = None) -> int:
    """Remet à jour le temps de réponse et l'heure des sites qui vont bien. Rend leur nombre."""
    from ...db import attente_courte, get_db
    from ...outils import en_parallele
    db = get_db()
    sites = db.execute("SELECT s.id, s.cible, v.releve_le FROM sites s JOIN surveillance v ON v.site_id = s.id "
                       "WHERE s.type = 'protege' AND s.cible != '' AND v.etat = 'ok' AND v.echecs = 0").fetchall()
    limite = (datetime.now(timezone.utc) - timedelta(seconds=RAPIDE_S)).isoformat(timespec="seconds")
    sites = [s for s in sites if s["releve_le"] < limite]
    bons = []
    for s, (ok, _probleme, ms) in en_parallele(
            sites, lambda s: relever(s["cible"], session, RAPIDE_DELAI_S), RAPIDE_DELAI_S + 1, MUET):
        if ok:
            bons.append((_maintenant(), ms, s["id"]))
    if bons:
        with attente_courte(1):
            db.executemany("UPDATE surveillance SET releve_le = ?, ms = ? WHERE site_id = ? AND etat = 'ok' AND echecs = 0",
                           bons)
            db.commit()
    return len(bons)


def demarrer(app) -> None:
    if os.environ.get("HUB_SURVEILLANCE", "1") == "0":
        return
    from ...outils import tache_unique
    tache_unique(app, "surveillance", INTERVALLE_S, relever_tout)


def etat(db: sqlite3.Connection, site_id: int) -> sqlite3.Row | None:
    return db.execute("SELECT * FROM surveillance WHERE site_id = ?", (site_id,)).fetchone()


def etats(db: sqlite3.Connection) -> dict[int, sqlite3.Row]:
    return {r["site_id"]: r for r in db.execute("SELECT * FROM surveillance")}
