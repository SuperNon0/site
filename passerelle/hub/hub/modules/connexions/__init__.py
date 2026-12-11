"""Connexions : les réglages du hub changés depuis Paramètres (nom, Google, e-mails ; BotPanel est réglé
dans Paramètres → Notifications, par la même adresse /api/reglages),
gardés dans la base et prioritaires sur le .env (../../reglages_hub.py)."""

from __future__ import annotations

from flask import current_app, jsonify, request

from ... import reglages_hub as R
from ...db import get_db, journaliser
from ...identite import admin
from ...outils import cfg, json_err, qui
from .. import Contrat, Section, blueprint

bp = blueprint("connexions", __name__)

CONTRAT = Contrat(
    id="connexions", titre="Connexions", js=True,
    description="Nom, Google et e-mails (et, depuis Notifications, BotPanel), modifiables sans toucher au .env.",
    sections=[
        Section("connexions", "Connexions", "key", "site", "connexions/section.html",
                aide="Les réponses de l'installation, modifiables ici. Un code secret déjà rempli reste caché : laisse le champ vide pour le garder, tape « - » pour l'effacer. BotPanel se règle dans « Notifications ». Restent dans la passerelle (./installer.sh --reglages) : le domaine, le jeton du tunnel Cloudflare et le compte administrateur.",
                      sous="Nom, Google, e-mails", ordre=10, admin=True,
                contexte=lambda: {"champs": R.etat(cfg(), ("hub", "google", "emails"))}),
        Section("avance", "Avancé", "wrench", "site", "connexions/avance.html",
                aide="Authentik et le formulaire de demande d'accès.",
                      sous="Authentik, demande d'accès", ordre=20, admin=True),
    ],
    raccourcis=lambda v: [{"titre": "Connexions", "sous": "Nom, Google, e-mails", "icone": "key",
                           "mots": "reglages google brevo smtp nom", "href": "/parametres#connexions"}]
    if v.admin else [],
    schema=R.SCHEMA,
)


@bp.before_app_request
def reglages_du_hub():
    """Les réglages enregistrés passent avant le .env. Relus à chaque requête : plusieurs
    processus gunicorn tournent en parallèle."""
    if request.path.startswith("/static/") or request.path == "/sante":
        return
    try:
        R.appliquer(cfg(), R.lire(get_db()))
    except Exception:  # noqa: BLE001 — sans ses réglages, le hub garde ceux du .env
        current_app.logger.exception("Réglages du hub illisibles")


@bp.post("/api/reglages/authentik")
@admin
def api_reappliquer_authentik():
    """Toute la configuration d'Authentik, sans passer par une mise à jour (page de connexion, clé d'accès…)."""
    R.reconfigurer_authentik(current_app._get_current_object(), qui(), tout=True)
    return jsonify({"ok": True, "message": "Authentik se reconfigure (une minute environ). Le résultat sera dans le Journal."})


@bp.post("/api/reglages")
@admin
def api_reglages():
    valeurs, erreurs = R.valider(request.get_json(silent=True) or {}, cfg())
    if erreurs:
        return json_err("Un réglage n'est pas bon.", 422, erreurs=erreurs)
    changees = R.enregistrer(get_db(), valeurs)
    if not changees:
        return jsonify({"ok": True, "message": "Rien n'a changé."})
    R.appliquer(cfg(), R.lire(get_db()))
    noms = ", ".join(c[1] for c in R.CHAMPS if c[0] in changees)
    journaliser(qui(), f"Réglages modifiés : {noms}")
    message = "Enregistré."
    if set(changees) & R.POUR_AUTHENTIK:
        R.reconfigurer_authentik(current_app._get_current_object(), qui())
        message = "Enregistré. Authentik se met à jour (quelques secondes, voir le journal)."
    return jsonify({"ok": True, "message": message})
