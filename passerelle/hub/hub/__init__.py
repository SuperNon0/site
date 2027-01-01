"""Le hub : la page d'accueil de tous les sites, derrière Authentik. Rangé en modules (modules/)."""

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
    from .modules import dossiers_statiques
    h = hashlib.sha1()
    ici = os.path.dirname(__file__)
    # L'interface commune (commun/v1) compte aussi : le hub la charge sur chaque page.
    for racine in [os.path.join(ici, "static"), os.path.join(ici, "commun"), *dossiers_statiques()]:
        for dossier, sous, fichiers in sorted(os.walk(racine)):
            sous.sort()
            for nom in sorted(fichiers):
                if nom.endswith((".css", ".js", ".woff2", ".png", ".svg", ".webmanifest")):
                    chemin = os.path.join(dossier, nom)
                    h.update(os.path.relpath(chemin, os.path.dirname(__file__)).encode())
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


def minutes_fr(minutes) -> str:
    """Une durée en minutes, lisible : « 45 min », « 2 h », « 2 h 05 », « 3 j 4 h »."""
    m = int(minutes or 0)
    if m < 60:
        return f"{m} min"
    h, reste = divmod(m, 60)
    if h < 24:
        return f"{h} h {reste:02d}" if reste else f"{h} h"
    j, h = divmod(h, 24)
    return f"{j} j {h} h" if h else f"{j} j"


def _instant(valeur):
    """Une date ISO ou SQLite (UTC si sans fuseau) → datetime à l'heure de Paris (TZ), sinon None."""
    from datetime import datetime, timezone
    from zoneinfo import ZoneInfo
    try:
        d = datetime.fromisoformat(str(valeur).strip().replace("Z", "+00:00"))
    except ValueError:
        return None
    if d.tzinfo is None:
        d = d.replace(tzinfo=timezone.utc)
    return d.astimezone(ZoneInfo(os.environ.get("TZ") or "Europe/Paris"))


def jour_fr(valeur, maintenant=None) -> str:
    """Le jour seul, heure de Paris : « Aujourd'hui », « Hier », sinon « 26 nov. 2026 »."""
    d = _instant(valeur)
    if d is None:
        return str(valeur)
    from datetime import datetime
    ecart = ((maintenant or datetime.now(d.tzinfo)).astimezone(d.tzinfo).date() - d.date()).days
    return {0: "Aujourd'hui", 1: "Hier"}.get(ecart) or f"{d.day} {MOIS[d.month - 1]} {d.year}"


def heure_fr(valeur, maintenant=None) -> str:
    """« 2026-12-10T14:41:59+00:00 » → « aujourd'hui à 15 h 41 » (hier, ou « 8 déc. à 15 h 41 »), heure de Paris."""
    d = _instant(valeur)
    if d is None:
        return str(valeur)
    from datetime import datetime
    n = (maintenant or datetime.now(d.tzinfo)).astimezone(d.tzinfo)
    h = f"{d.hour} h {d.minute:02d}"
    ecart = (n.date() - d.date()).days
    if ecart == 0:
        return f"aujourd'hui à {h}"
    if ecart == 1:
        return f"hier à {h}"
    jour = f"{d.day} {MOIS[d.month - 1]}" + (f" {d.year}" if d.year != n.year else "")
    return f"{jour} à {h}"


def duree_fr(debut, fin=None) -> str:
    """Le temps passé depuis une date : « 3 min », « 1 h 20 », « 2 j 4 h »."""
    d = _instant(debut)
    if d is None:
        return ""
    from datetime import datetime
    s = max(0, int(((fin or datetime.now(d.tzinfo)) - d).total_seconds()))
    if s < 60:
        return "moins d'une minute"
    return minutes_fr(s // 60)


def create_app(config: Config | None = None) -> Flask:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s : %(message)s")
    app = Flask(__name__)
    cfg = config or Config()
    app.config["HUB"] = cfg
    app.config["SECRET_KEY"] = cfg.SECRET
    app.config["VERSION"] = _version()
    app.config["MAX_CONTENT_LENGTH"] = 64 * 1024
    app.teardown_appcontext(db.fermer_db)

    # Les modules (modules/__init__.py) : chacun branche ses pages, ses tables et ses tâches.
    from . import modules
    modules.charger(app)
    with app.app_context():
        db.init_db()
        db.garder_ouverte(app)
    modules.demarrer_taches(app)   # ex. surveillance des sites (une seule fois malgré gunicorn)
    app.add_template_filter(date_fr, "date_fr")
    app.add_template_filter(heure_fr, "heure_fr")
    app.add_template_filter(minutes_fr, "minutes_fr")

    @app.get("/api/hub/version")
    def version_hub():
        """Les pages ouvertes la relisent : si le hub a changé (mise à jour), elles se rechargent toutes seules."""
        return {"ok": True, "version": app.config["VERSION"]}

    @app.after_request
    def entetes(resp):
        resp.headers.setdefault("X-Content-Type-Options", "nosniff")
        resp.headers.setdefault("Referrer-Policy", "same-origin")
        # Les pages du hub peuvent s'afficher dans l'appli « Mes sites » (/telephone/), et seulement
        # depuis le domaine de Noë : aucun autre site ne peut les mettre dans un cadre.
        d = app.config["HUB"].DOMAINE
        resp.headers.setdefault("Content-Security-Policy", f"frame-ancestors 'self' https://{d} https://*.{d}")
        if request.path.startswith("/static/"):
            # Polices et images lues aussi par la page de connexion d'Authentik (autre sous-domaine).
            resp.headers["Access-Control-Allow-Origin"] = "*"
            # Avec « ?v=<empreinte> » le fichier ne change jamais : cache long. Sans : toujours revérifier
            # (sinon Cloudflare et le navigateur gardent une vieille version).
            if request.args.get("v") == app.config["VERSION"]:
                resp.headers["Cache-Control"] = "public, max-age=31536000, immutable"
            elif request.path.endswith(".woff2"):
                # Les polices (appelées par polices.css sans « ?v= ») ne changent jamais : une semaine, sans
                # revérifier à chaque page (plus rapide dans l'appli « Mes sites »).
                resp.headers["Cache-Control"] = "public, max-age=604800"
            else:
                resp.headers["Cache-Control"] = "no-cache"
        if request.path.startswith("/api/") or request.path.startswith("/admin") or request.path == "/":
            resp.headers["Cache-Control"] = "no-store"
        if resp.mimetype == "text/html":
            # Aucune page n'est gardée (navigateur, Cloudflare) : chaque affichage repasse par le contrôle des droits,
            # et personne ne voit une page gardée pour quelqu'un d'autre.
            resp.headers.setdefault("Cache-Control", "no-store")
        return resp

    return app
