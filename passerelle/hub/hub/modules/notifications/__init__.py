"""Notifications : tout passe par BotPanel (jamais Discord en direct). Section Paramètres avec
l'état de BotPanel, les notifications utilisées par le hub et un bouton d'essai."""

from __future__ import annotations

import re

from flask import jsonify, request

from ...botpanel import notifier
from ...db import journaliser
from ...identite import admin
from ...outils import cfg, json_err, qui
from .. import Contrat, Section, blueprint

bp = blueprint("notifications", __name__)
RE_SLUG = re.compile(r"^[a-z0-9][a-z0-9_-]{0,59}$")


def _contexte() -> dict:
    c = cfg()
    return {"utilisees": [
        (c.BOTPANEL_SLUG_DEMANDE, "Nouvelle demande d'accès, avec les boutons Accepter / Refuser"),
        (c.BOTPANEL_SLUG_PANNE, "Un site ne répond plus"),
        (c.BOTPANEL_SLUG_RETABLI, "Le site répond de nouveau"),
        ("site_maj_reussie", "Panel : mise à jour faite"),
        ("site_maj_annulee", "Panel : mise à jour ratée, le site est revenu à la version d'avant"),
        ("agent_deconnecte", "Panel : l'agent d'un site ne donne plus de nouvelles"),
        ("sauvegarde_ratee", "Panel : une sauvegarde a échoué"),
    ]}


CONTRAT = Contrat(
    id="notifications", titre="Notifications", commun=True, js=True,
    description="Les notifications envoyées par BotPanel, et un essai.",
    sections=[Section("notifications", "Notifications", "bell", "administration", "notifications/section.html",
                      sous="Par BotPanel", ordre=10, admin=True, contexte=_contexte)],
    raccourcis=lambda v: [{"titre": "Notifications", "sous": "BotPanel, essai", "icone": "bell",
                           "mots": "botpanel discord alerte", "href": "/parametres#notifications"}]
    if v.admin else [],
)


@bp.post("/api/notifications/essai")
@admin
def api_essai():
    slug = str((request.get_json(silent=True) or {}).get("slug") or "").strip().lower()
    if not RE_SLUG.match(slug):
        return json_err("Écris le nom de la notification, par exemple essai.", 422)
    if not cfg().BOTPANEL_URL:
        return json_err("BotPanel n'est pas réglé : remplis son adresse dans « Connexions ».", 409)
    if not notifier(slug, site=cfg().NOM_SITE, qui=qui()):
        return json_err(f"BotPanel n'a pas envoyé « {slug} » : vérifie qu'elle existe dans BotPanel "
                        "et que le hub peut le joindre.", 502)
    journaliser(qui(), f"a envoyé la notification d'essai « {slug} »")
    return jsonify({"ok": True, "message": f"« {slug} » est partie : regarde Discord."})
