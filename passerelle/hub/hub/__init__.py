"""Le hub : la page d'accueil de tous les sites, derrière Authentik."""

from __future__ import annotations

import hashlib
import logging
import os

from flask import Flask, request

from . import db
from .config import Config

VERSION = "1.0"


def _version() -> str:
    """Empreinte des fichiers statiques : change dès qu'un fichier change.
    Sert au « ?v= » des CSS/JS : sans ça, le navigateur (et Cloudflare) gardaient un vieux hub.js.
    L'image Docker n'a pas .git, donc on ne peut pas compter sur le numéro de commit."""
    v = os.environ.get("HUB_VERSION", "").strip()
    if v:
        return v
    h = hashlib.sha1()
    racine = os.path.join(os.path.dirname(__file__), "static")
    for dossier, sous, fichiers in sorted(os.walk(racine)):
        sous.sort()
        for nom in sorted(fichiers):
            if nom.endswith((".css", ".js", ".woff2", ".png", ".svg", ".webmanifest")):
                chemin = os.path.join(dossier, nom)
                h.update(os.path.relpath(chemin, racine).encode())
                try:
                    with open(chemin, "rb") as f:
                        h.update(f.read())
                except OSError:
                    pass
    return h.hexdigest()[:10] or VERSION


MOIS = ["janv.", "févr.", "mars", "avr.", "mai", "juin", "juil.", "août", "sept.", "oct.", "nov.", "déc."]


def date_fr(valeur: str, heure: bool = False) -> str:
    """« 2026-11-26 14:02:00 » (UTC) → « 26 nov. 2026 » (+ « à 15 h 02 », heure de Paris)."""
    from datetime import datetime, timezone
    from zoneinfo import ZoneInfo
    try:
        d = datetime.fromisoformat(str(valeur).replace("Z", "+00:00"))
    except ValueError:
        return str(valeur)
    if d.tzinfo is None:
        d = d.replace(tzinfo=timezone.utc)
    d = d.astimezone(ZoneInfo(os.environ.get("TZ") or "Europe/Paris"))
    texte = f"{d.day} {MOIS[d.month - 1]} {d.year}"
    if heure:
        texte += f" à {d.hour} h {d.minute:02d}"
    return texte


def create_app(config: Config | None = None) -> Flask:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s : %(message)s")
    app = Flask(__name__)
    cfg = config or Config()
    app.config["HUB"] = cfg
    app.config["SECRET_KEY"] = cfg.SECRET
    app.config["VERSION"] = _version()
    app.config["MAX_CONTENT_LENGTH"] = 64 * 1024
    app.teardown_appcontext(db.fermer_db)

    with app.app_context():
        db.init_db()

    from .reglages_hub import appliquer, lire

    @app.before_request
    def reglages_du_hub():
        # Les réglages changés dans Réglages → Connexions passent avant le .env (relus à chaque fois :
        # plusieurs processus gunicorn tournent en parallèle).
        if request.path.startswith("/static/") or request.path == "/sante":
            return
        try:
            appliquer(cfg, lire(db.get_db()))
        except Exception:  # noqa: BLE001 — sans ses réglages, le hub garde ceux du .env
            app.logger.exception("Réglages du hub illisibles")

    from .routes import bp
    app.register_blueprint(bp)
    from . import surveillance
    surveillance.demarrer(app)   # relève /statut de chaque site, alerte BotPanel en cas de panne
    app.add_template_filter(date_fr, "date_fr")

    @app.after_request
    def entetes(resp):
        resp.headers.setdefault("X-Content-Type-Options", "nosniff")
        resp.headers.setdefault("Referrer-Policy", "same-origin")
        resp.headers.setdefault("X-Frame-Options", "DENY")
        if request.path.startswith("/static/"):
            # Polices et images lues aussi par la page de connexion d'Authentik (autre sous-domaine).
            resp.headers["Access-Control-Allow-Origin"] = "*"
            # Avec « ?v=<empreinte> » le fichier ne change jamais : cache long. Sans : toujours revérifier
            # (sinon Cloudflare et le navigateur gardent une vieille version).
            if request.args.get("v") == app.config["VERSION"]:
                resp.headers["Cache-Control"] = "public, max-age=31536000, immutable"
            else:
                resp.headers["Cache-Control"] = "no-cache"
        if request.path.startswith("/api/") or request.path.startswith("/admin") or request.path == "/":
            resp.headers["Cache-Control"] = "no-store"
        return resp

    return app
