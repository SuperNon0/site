"""Petits outils partagés par tous les modules du hub."""

from __future__ import annotations

from flask import current_app, jsonify, request

from .authentik import Authentik
from .identite import visiteur


def cfg():
    return current_app.config["HUB"]


def ak() -> Authentik:
    return Authentik(cfg().AUTHENTIK_URL_INTERNE, cfg().AUTHENTIK_TOKEN)


def json_err(message: str, statut: int = 400, **extra):
    return jsonify({"ok": False, "message": message, **extra}), statut


def qui() -> str:
    v = visiteur()
    return v.email if v else "?"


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
