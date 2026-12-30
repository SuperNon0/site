"""Socle : ce que toutes les pages du hub partagent (contexte des gabarits, garde des API,
pages d'erreur, déconnexion). Propre au hub : les sites ont le même rôle dans leur kit."""

from __future__ import annotations

import time

from flask import Blueprint, Response, abort, current_app, redirect, render_template, request

from ... import marque
from ...identite import admin, visiteur
from ...outils import cfg, json_err
from .. import Contrat, navigation, raccourcis, script
from ..barre import onglets

bp = Blueprint("socle", __name__)

CONTRAT = Contrat(id="socle", titre="Socle", description="Contexte commun des pages, erreurs, déconnexion.")


@bp.app_context_processor
def contexte():
    v = visiteur() if request.endpoint and not request.path.startswith("/static") else None
    c = cfg()
    nav = navigation(v) if v else []
    return {"v": v, "cfg": c, "version": current_app.config["VERSION"], "domaine": c.DOMAINE,
            "marque_v": marque.empreinte(c.NOM_SITE), "marque_lettre": marque.lettre(c.NOM_SITE),
            "marque_mots": marque.mots(c.NOM_SITE), "raccourcis": raccourcis(v) if v else [],
            "nav": nav, "onglets": onglets(nav, v) if v else [], "pastilles": _pastilles(v), "numero_version": _numero()}


@bp.get("/static/modules.js")
def modules_js():
    """Le JS des modules, en un fichier. Son adresse porte « ?v= » (empreinte du code) : le navigateur le garde."""
    cache = current_app.extensions.setdefault("modules_js", {})
    if "texte" not in cache:
        cache["texte"] = script()
    r = Response(cache["texte"], mimetype="text/javascript")
    r.set_etag(current_app.config["VERSION"])
    return r.make_conditional(request)


def _numero() -> str:
    """Le numéro de version du hub (X.Y.Z, nouveautes.json), donné à l'hôte du mode intégré."""
    try:
        from ..version import version
        return version()
    except Exception:  # noqa: BLE001
        return ""


def _pastilles(v) -> dict:
    """Petits nombres à côté d'une entrée du menu (ex. demandes en attente)."""
    if not v or not v.admin:
        return {}
    try:
        from ..demandes import en_attente
        from ..agents import a_mettre_a_jour
        return {"demandes": en_attente(), "maj": len(a_mettre_a_jour())}
    except Exception:  # noqa: BLE001 — un compteur ne doit jamais casser une page
        return {}


@bp.before_app_request
def garde_api():
    """Les appels qui modifient quelque chose viennent du hub lui-même (pas d'un autre site)."""
    # /api/botpanel/ (signé HMAC), /api/agent/ et /api/site/ (jeton du site) viennent de machines, pas du hub.
    # /api/consoles/installer (code à usage unique) et /evenement (jeton) : le service des consoles.
    # /api/mcp : Claude (jeton OAuth signé) ; le formulaire « Autoriser » porte un billet signé lié à la personne.
    if request.path.startswith("/api/") and not request.path.startswith(("/api/botpanel/", "/api/agent/", "/api/site/",
                                                                         "/api/mcp")) \
            and request.path not in ("/api/consoles/installer", "/api/consoles/evenement") \
            and request.method not in ("GET", "HEAD", "OPTIONS"):
        if request.headers.get("X-Hub") != "1":
            abort(403)


@bp.app_errorhandler(401)
def e401(_e):
    if request.path.startswith("/api/"):
        return json_err("Connexion requise.", 401)
    return render_template("erreur.html", titre="Connexion requise", icone="lock", classe="warn",
                           texte=f"Passe par https://{cfg().DOMAINE} pour te connecter."), 401


@bp.app_errorhandler(403)
def e403(_e):
    if request.path.startswith("/api/"):
        return json_err("Réservé aux administrateurs.", 403)
    return render_template("erreur.html", titre="Réservé aux administrateurs", icone="shield", classe="warn",
                           texte="Cette page sert à gérer le hub."), 403


@bp.app_errorhandler(404)
def e404(_e):
    if request.path.startswith("/api/"):
        return json_err("Introuvable.", 404)
    return render_template("erreur.html", titre="Page introuvable", icone="compass", classe="acc",
                           texte="Cette adresse ne mène nulle part."), 404


@bp.get("/deconnexion")
def deconnexion():
    r = redirect("/outpost.goauthentik.io/sign_out")
    # Les sites qui s'ouvrent sans réseau gardent une page sur l'appareil : ce cookie du domaine leur dit de l'effacer.
    r.set_cookie("cm-sortie", str(int(time.time() * 1000)), max_age=34560000, domain=cfg().DOMAINE, secure=True, samesite="Lax")
    return r


@bp.get("/admin")
@admin
def admin_racine():
    return redirect("/admin/sites")
