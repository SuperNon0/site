"""Écran d'accueil (PWA) : manifeste, icônes, service worker, et la section « Ajouter à l'écran
d'accueil » de Paramètres. Tout est ouvert sans connexion (règle PWA du projet)."""

from __future__ import annotations

from flask import abort, current_app, jsonify, send_file, send_from_directory

from ... import marque
from ...outils import cfg
from .. import Contrat, Section, blueprint

bp = blueprint("ecran_accueil", __name__)

CONTRAT = Contrat(
    id="ecran_accueil", titre="Écran d'accueil", commun=True,
    description="Installer le site comme une appli : manifeste, icônes, service worker.",
    sections=[Section("installer", "Ajouter à l'écran d'accueil", "download", "compte",
                      "ecran_accueil/section.html", aide="Le site s'installe comme une appli, sans store, avec sa propre icône : sur le téléphone, la tablette et l'ordinateur.",
                      sous="Installer comme une appli", ordre=30)],
)


@bp.get("/manifest.webmanifest")
def manifeste():
    nom, v = cfg().NOM_SITE, marque.empreinte(cfg().NOM_SITE)
    resp = jsonify({
        "name": nom, "short_name": nom, "description": "Tous les sites, en un seul endroit.",
        "id": "/", "lang": "fr", "start_url": "/", "scope": "/", "display": "standalone",
        "background_color": "#0b0f17", "theme_color": "#0b0f17",
        "icons": [
            {"src": f"/marque/icone-192.png?v={v}", "sizes": "192x192", "type": "image/png"},
            {"src": f"/marque/icone-512.png?v={v}", "sizes": "512x512", "type": "image/png"},
            {"src": f"/marque/icone-maskable.png?v={v}", "sizes": "512x512", "type": "image/png",
             "purpose": "maskable"},
        ],
    })
    resp.mimetype = "application/manifest+json"
    resp.headers["Cache-Control"] = "no-cache"
    return resp


@bp.get("/marque/<fichier>.png")
def image_marque(fichier):
    """Logo et icônes dessinés par le hub (marque.py ; site-<id>-<taille> : logos des sites). Ouverts sans connexion."""
    if fichier.startswith(("site-", "perso-")):
        from ..logos import image_perso, image_site
        r = image_site(fichier) if fichier.startswith("site-") else image_perso(fichier)
        if r is None:
            abort(404)
        r.headers["Access-Control-Allow-Origin"] = "*"
        return r
    try:
        p = marque.chemin(cfg(), fichier)
    except KeyError:
        abort(404)
    resp = send_file(p, mimetype="image/png")
    resp.headers["Cache-Control"] = "public, max-age=86400"
    resp.headers["Access-Control-Allow-Origin"] = "*"   # lu aussi par la page de connexion d'Authentik
    return resp


@bp.get("/apple-touch-icon.png")
@bp.get("/apple-touch-icon-precomposed.png")
@bp.get("/favicon.ico")
def icone_racine():
    """iPhone et certains navigateurs cherchent l'icône à la racine, sans cookie de connexion."""
    resp = send_file(marque.chemin(cfg(), "icone-180"), mimetype="image/png")
    resp.headers["Cache-Control"] = "public, max-age=86400"
    return resp


@bp.get("/sw.js")
def service_worker():
    resp = send_from_directory(current_app.static_folder, "sw.js", mimetype="text/javascript")
    resp.headers["Cache-Control"] = "no-cache"
    return resp
