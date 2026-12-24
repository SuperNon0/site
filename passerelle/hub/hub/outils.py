"""Petits outils partagés par tous les modules du hub."""

from __future__ import annotations

import json
from flask import current_app, g, jsonify, request

from .authentik import Authentik
from .identite import visiteur


def cfg():
    return current_app.config["HUB"]


def ak(delai: float = 15) -> Authentik:
    """delai : secondes d'attente au plus ; court pour une page qu'on regarde."""
    return Authentik(cfg().AUTHENTIK_URL_INTERNE, cfg().AUTHENTIK_TOKEN, timeout=delai)


def lire_json(texte, defaut):
    """Un champ JSON de la base ; la valeur par défaut s'il est vide ou abîmé."""
    try:
        return json.loads(texte or "")
    except ValueError:
        return defaut


def json_err(message: str, statut: int = 400, **extra):
    return jsonify({"ok": False, "message": message, **extra}), statut


def qui() -> str:
    v = visiteur()
    email = v.email if v else "?"
    return f"Claude ({email})" if g.get("par_claude") else email      # par_claude : posé par le connecteur (module mcp)


def ip_client() -> str:
    for h in ("Cf-Connecting-Ip", "X-Real-Ip"):
        if request.headers.get(h):
            return request.headers[h].strip()[:64]
    xff = request.headers.get("X-Forwarded-For", "")
    return (xff.split(",")[0].strip() or request.remote_addr or "")[:64]


def tache_unique(app, nom: str, intervalle_s: float, fonction) -> None:
    """Lance fonction(app) toutes les intervalle_s secondes, dans UN SEUL processus gunicorn
    (verrou de fichier <DATA_DIR>/<nom>.lock). HUB_TACHES=0 coupe toutes les tâches (tests)."""
    import fcntl
    import logging
    import os
    import threading
    import time
    from pathlib import Path

    if os.environ.get("HUB_TACHES", "1") == "0":
        return
    verrou = Path(app.config["HUB"].DATA_DIR) / f"{nom}.lock"
    log = logging.getLogger(f"hub.tache.{nom}")

    def boucle():
        tenu = None
        while True:
            try:
                if tenu is None:
                    verrou.parent.mkdir(parents=True, exist_ok=True)
                    f = open(verrou, "a")  # noqa: SIM115 — gardé ouvert : il tient le verrou
                    try:
                        fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
                        tenu = f
                    except OSError:
                        f.close()      # un autre processus s'en occupe
                if tenu is not None:
                    with app.app_context():
                        fonction(app)
            except Exception:  # noqa: BLE001 — une tâche de fond ne s'arrête jamais
                log.exception("Tâche %s", nom)
            time.sleep(intervalle_s)

    threading.Thread(target=boucle, name=nom, daemon=True).start()


def en_parallele(elements: list, fonction, delai_s: float, sinon=None):
    """fonction(élément) pour tous en même temps ; rend (élément, résultat) dès que chacun est prêt.
    Celui qui n'a pas fini après delai_s (ou qui plante) rend `sinon` : un site muet ne bloque jamais les autres.
    La fonction ne doit rien écrire dans la base : c'est à celui qui reçoit les résultats de le faire."""
    import logging
    from concurrent.futures import ThreadPoolExecutor, TimeoutError as Trop, as_completed
    if not elements:
        return
    app = current_app._get_current_object()

    def travail(e):
        with app.app_context():
            return fonction(e)
    fils = ThreadPoolExecutor(max_workers=min(32, len(elements)), thread_name_prefix="sites")
    try:
        attendus = {fils.submit(travail, e): e for e in elements}
        try:
            for f in as_completed(list(attendus), timeout=delai_s):
                e = attendus.pop(f)
                try:
                    r = f.result()
                except Exception:  # noqa: BLE001
                    logging.getLogger(__name__).exception("Appel d'un site")
                    r = sinon
                yield e, r
        except Trop:
            pass
        for e in list(attendus.values()):
            yield e, sinon
    finally:
        fils.shutdown(wait=False, cancel_futures=True)


def reglage(cle: str, defaut: str = "") -> str:
    """Un réglage du panel gardé dans la table « reglages » (Paramètres), sinon la valeur par défaut."""
    from .db import get_db
    db = get_db()
    r = db.execute("SELECT valeur FROM reglages WHERE cle = ?", (cle,)).fetchone()
    return r["valeur"] if r else defaut


def ecrire_reglage(cle: str, valeur: str) -> None:
    from .db import get_db
    db = get_db()
    db.execute("INSERT INTO reglages (cle, valeur) VALUES (?, ?) ON CONFLICT(cle) DO UPDATE SET "
               "valeur = excluded.valeur, modifie_le = datetime('now')", (cle, valeur))
    db.commit()


def maintenant() -> str:
    """L'heure UTC au format de SQLite (« 2026-12-08 21:02:00 ») : se compare avec datetime('now')."""
    from datetime import datetime, timezone
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")


def duree(texte: str):
    """« days=30 » ou « hours=1;minutes=30 » (format d'Authentik) → timedelta (30 jours si illisible)."""
    from datetime import timedelta
    parts = {}
    for morceau in (texte or "").split(";"):
        if "=" in morceau:
            k, v = morceau.split("=", 1)
            try:
                parts[k.strip()] = float(v)
            except ValueError:
                pass
    try:
        d = timedelta(**{k: v for k, v in parts.items() if k in ("weeks", "days", "hours", "minutes", "seconds")})
    except TypeError:
        d = timedelta()
    return d if d.total_seconds() > 0 else timedelta(days=30)
