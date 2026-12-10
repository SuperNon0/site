"""Notifications : tout passe par BotPanel (jamais Discord en direct). Section Paramètres avec l'état de
BotPanel et les notifications du hub, décrites comme un site décrit les siennes (kit.notification) : le hub
est le modèle de référence du module BotPanel. Même dessin que Paramètres → BotPanel des sites
(Commun.botpanel, interface commune), mêmes boutons : Copier la fiche, Créer dans BotPanel, Envoyer un essai."""

from __future__ import annotations

import re

from flask import jsonify, request

from ... import reglages_hub as R
from ...botpanel import creer, notifier, slugs_existants
from ...db import journaliser
from ...identite import admin
from ...outils import cfg, json_err, qui
from .. import Contrat, Section, blueprint

bp = blueprint("notifications", __name__)
RE_SLUG = re.compile(r"^[a-z0-9][a-z0-9_-]{0,59}$")

V_SITE = {"site": "Nom du site", "message": "Ce qui se passe, en une phrase"}


def fiches() -> list[dict]:
    """Les notifications du hub, avec leurs variables (ce que le hub envoie vraiment) et un message proposé."""
    c = cfg()
    hub = c.HUB_URL.rstrip("/")

    def f(slug, titre, quand, variables, message, boutons=()):
        return {"slug": slug, "court": slug, "titre": titre, "quand": quand, "message": message, "sur": "",
                "variables": [{"nom": k, "texte": v} for k, v in variables.items()], "boutons": list(boutons)}
    decision = lambda libelle, action: {"libelle": libelle, "action": action, "url": f"{hub}/api/botpanel/decision",
                                        "donnees": {"action": action, "id": "{var:id}"}}
    return [
        f(c.BOTPANEL_SLUG_DEMANDE, "Nouvelle demande d'accès", "Quand quelqu'un demande à entrer, avec Accepter et Refuser.",
          {"nom_complet": "Prénom et nom", "email": "Son adresse e-mail", "message": "Le mot laissé dans la demande",
           "lien": "La page des demandes", "id": "Numéro de la demande", "site": "Nom de la Passerelle"},
          "🔑 **{var:nom_complet}** ({var:email}) demande l'accès\n{var:message}",
          [decision("Accepter", "accepter"), decision("Refuser", "refuser")]),
        f(c.BOTPANEL_SLUG_PANNE, "Un site ne répond plus", "Quand la surveillance voit un site en panne.",
          {**V_SITE, "adresse": "Adresse locale du site", "probleme": "Ce qui ne va pas", "depuis": "Depuis quand"},
          "🔴 **{var:site}** ne répond plus : {var:probleme} (depuis {var:depuis})"),
        f(c.BOTPANEL_SLUG_RETABLI, "Le site répond de nouveau", "Quand un site en panne répond de nouveau.",
          {**V_SITE, "adresse": "Adresse locale du site", "depuis": "Depuis quand il était en panne"},
          "🟢 **{var:site}** répond de nouveau"),
        f("site_maj_reussie", "Mise à jour faite", "Quand le panel a mis un site à jour.", {**V_SITE, "version": "La nouvelle version"},
          "⬆️ **{var:site}** est à jour : version {var:version}"),
        f("site_maj_annulee", "Mise à jour ratée", "Quand une mise à jour rate et que le site revient à la version d'avant.", V_SITE,
          "↩️ **{var:site}** : la mise à jour a raté, retour à la version d'avant.\n{var:message}"),
        f("agent_deconnecte", "Agent sans nouvelles", "Quand l'agent d'un site ne répond plus au panel.", {**V_SITE, "depuis": "Dernières nouvelles"},
          "⚠️ **{var:site}** : l'agent ne donne plus de nouvelles (depuis {var:depuis})"),
        f("sauvegarde_ratee", "Sauvegarde ratée", "Quand une sauvegarde d'un site échoue.", V_SITE, "⚠️ **{var:site}** : {var:message}"),
        f("site_erreurs_en_boucle", "Erreurs en boucle", "Quand un site note beaucoup d'erreurs en peu de temps.", {**V_SITE, "nombre": "Nombre d'erreurs"},
          "⚠️ **{var:site}** : {var:nombre} erreurs en quelques minutes"),
    ]


def _fiche(slug: str) -> dict | None:
    return next((x for x in fiches() if x["slug"] == slug), None)


CONTRAT = Contrat(
    id="notifications", titre="Notifications", commun=True, js=True,
    description="Les notifications envoyées par BotPanel : ce qu'il faut y créer, et un essai.",
    sections=[Section("notifications", "Notifications", "bell", "administration", "notifications/section.html",
                      sous="BotPanel : connexion et messages", ordre=10, admin=True,
                      contexte=lambda: {"champs": R.etat(cfg(), ("botpanel",))},
                      aide="Tout ce qui touche BotPanel est ici. Le hub est le seul branché à BotPanel : les sites lui "
                           "passent leurs notifications, et les clics sur les boutons Discord reviennent par lui. "
                           "Chaque message se crée une fois dans BotPanel ; les sites décrivent les leurs de la même façon, "
                           "dans leurs Paramètres → BotPanel. Un essai libre envoie les variables {var:site} et {var:qui}.")],
    raccourcis=lambda v: [{"titre": "Notifications", "sous": "BotPanel : connexion et messages", "icone": "bell",
                           "mots": "botpanel discord alerte webhook cle secret", "href": "/parametres#notifications"}]
    if v.admin else [],
)


@bp.get("/api/notifications/fiches")
@admin
def api_fiches():
    slugs, erreur = slugs_existants(frais=request.args.get("frais") == "1")
    return jsonify({"ok": True, "actif": True, "prefixe": "", "notifications": fiches(), "actions": [],
                    "existe": slugs, "botpanel": erreur})


@bp.post("/api/notifications/essai")
@admin
def api_essai():
    slug = str((request.get_json(silent=True) or {}).get("slug") or "").strip().lower()
    if not RE_SLUG.match(slug):
        return json_err("Écris le nom de la notification, par exemple essai.", 422)
    if not cfg().BOTPANEL_URL:
        return json_err("BotPanel n'est pas réglé : Paramètres → Notifications → Régler.", 409)
    f = _fiche(slug)
    variables = {v["nom"]: f"({v['texte']})" for v in f["variables"]} if f else {}
    if not notifier(slug, **{**variables, "site": cfg().NOM_SITE, "qui": qui()}):
        return json_err(f"BotPanel n'a pas envoyé « {slug} » : vérifie qu'elle existe dans BotPanel "
                        "et que le hub peut le joindre.", 502)
    journaliser(qui(), f"a envoyé la notification d'essai « {slug} »")
    return jsonify({"ok": True, "message": f"« {slug} » est partie : regarde Discord."})


@bp.post("/api/notifications/creer")
@admin
def api_creer():
    f = _fiche(str((request.get_json(silent=True) or {}).get("slug") or ""))
    if f is None:
        return json_err("Notification inconnue.", 404)
    ok, message = creer(f)
    if not ok:
        return json_err(message, 502)
    journaliser(qui(), f"notification « {f['slug']} » créée dans BotPanel")
    return jsonify({"ok": True, "message": message})
