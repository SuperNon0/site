"""Notifications : tout passe par BotPanel (jamais Discord en direct). Section Paramètres avec l'état de
BotPanel et les notifications du hub, décrites comme un site décrit les siennes (kit.notification) : le hub
est le modèle de référence du module BotPanel. Même dessin que Paramètres → BotPanel des sites
(Commun.botpanel, interface commune), mêmes boutons : Copier pour BotPanel, Envoyer un essai. Le hub ne crée jamais
une notification dans BotPanel (décision de Noë) : Noë la crée lui-même avec la fiche de la bulle « ? »."""

from __future__ import annotations

import re

from flask import jsonify, request

from ... import reglages_hub as R
from ...botpanel import notifier, slugs_existants
from ...db import journaliser
from ...identite import admin
from ...outils import cfg, json_err, qui
from .. import Contrat, Section, blueprint
from ..alertes import seuils

bp = blueprint("notifications", __name__)
RE_SLUG = re.compile(r"^[a-z0-9][a-z0-9_-]{0,59}$")

# Où ranger chaque message dans Discord (forums « passerelle » de Noë, un par priorité). Règle de Noë (24/12/2026) :
# HAUTE = urgence, seulement ce qu'il doit vraiment regarder (un site ou la Passerelle à terre, un disque qui va lâcher) ;
# MOYENNE = il y a un problème, ou on attend sa réponse ; INFO = passif, comme un journal.
# Les trois ont le même nom : BotPanel ne peut pas les retrouver par leur nom, il faut l'identifiant (rien de secret).
HAUTE, MOYENNE, INFO = "1580611390815608994", "1580609201506623549", "1580613449350647859"
ROUGE, JAUNE, BLEU = "#ef4444", "#e8c547", "#63b3ed"
# slug → (forum, post du forum, couleur)
RANGEMENT = {
    "passerelle_en_panne": (HAUTE, "Passerelle en panne 🚨", ROUGE),
    "passerelle_retablie": (INFO, "Passerelle rétablie", BLEU),
    "demande": (MOYENNE, "Demande", BLEU),
    "panne": (HAUTE, "Site en Panne 🚨", ROUGE),
    "retabli": (INFO, "Site rétabli 🟢", BLEU),
    "site_maj_reussie": (INFO, "Mise à jour", BLEU),
    "site_maj_annulee": (MOYENNE, "Mise à jour ratée", JAUNE),
    "agent_deconnecte": (MOYENNE, "Agent", JAUNE),
    "site_erreurs_en_boucle": (MOYENNE, "Erreur", JAUNE),
    "disque_urgence": (HAUTE, "Disque 💾", ROUGE),
    "disque_presque_plein": (MOYENNE, "Disque 💾", JAUNE),
    "disque_fatigue": (MOYENNE, "Disque 💾", JAUNE),
    "site_lent": (MOYENNE, "Site lent", JAUNE),
    "console_ouverte": (INFO, "Consoles", BLEU),
}

V_SITE = {"site": "Nom du site", "message": "Ce qui se passe, en une phrase"}


def fiches() -> list[dict]:
    """Les notifications du hub, avec leurs variables (ce que le hub envoie vraiment) et un message proposé."""
    c = cfg()
    hub = c.HUB_URL.rstrip("/")

    cles = {c.BOTPANEL_SLUG_DEMANDE: "demande", c.BOTPANEL_SLUG_PANNE: "panne", c.BOTPANEL_SLUG_RETABLI: "retabli"}

    def f(slug, titre, quand, variables, message, boutons=(), champs=()):
        salon, post, couleur = RANGEMENT[cles.get(slug, slug)]
        return {"slug": slug, "court": slug, "titre": titre, "quand": quand, "message": message, "sur": "",
                "pied": c.NOM_SITE, "salon_id": salon, "post": post, "couleur": couleur, "groupe": "Passerelle",
                "variables": [{"nom": k, "texte": v} for k, v in variables.items()], "boutons": list(boutons),
                "champs": [{"nom": c[0], "valeur": c[1], "en_ligne": c[2] if len(c) > 2 else True} for c in champs]}
    decision = lambda libelle, action, style="primary": {"libelle": libelle, "action": action, "style": style,
                                                         "url": f"{hub}/api/botpanel/decision",
                                                         "donnees": {"action": action, "id": "{var:id}"}}
    # Boutons des alertes du panel : un lien (ouvre une page) ou un webhook (ordre pour l'agent du site).
    lien = lambda libelle, url: {"libelle": libelle, "type": "lien", "style": "secondary", "url": url, "donnees": {}}
    ordre = lambda libelle, action, style="primary": {"libelle": libelle, "action": action, "style": style,
                                                      "url": f"{hub}/api/botpanel/panel/{action}",
                                                      "donnees": {"site": "{var:site_id}"}}
    ouvrir, fiche = lien("Ouvrir le site", "{var:lien}"), lien("Voir dans le panel", "{var:fiche}")
    V_BOUTONS = {"site_id": "Numéro du site (pour les boutons)", "lien": "Adresse du site", "fiche": "Sa fiche dans le panel"}
    V_PASSERELLE = {"site": "Nom de la Passerelle", "message": "Ce qui se passe, en une phrase", "depuis": "Depuis quand",
                    "lien": "Adresse de la Passerelle"}
    return [
        # Ces deux-là, c'est BotPanel qui les envoie : en panne, la Passerelle ne peut pas prévenir elle-même.
        f("passerelle_en_panne", "La Passerelle est tombée", "Quand la Passerelle ne répond plus depuis 5 minutes. Envoyée par BotPanel lui-même, qui la surveille de l'extérieur.",
          {**V_PASSERELLE, "probleme": "Ce que BotPanel a vu"},
          "🚨 **{var:site}** ne répond plus : aucun site ne s'ouvre", [lien("Ouvrir la Passerelle", "{var:lien}")],
          champs=[("Problème", "{var:probleme}", False), ("Depuis", "{var:depuis}")]),
        f("passerelle_retablie", "La Passerelle est revenue", "Quand la Passerelle répond de nouveau. Envoyée par BotPanel lui-même.",
          {**V_PASSERELLE, "depuis": "Début de la panne", "duree": "Combien de temps elle a duré"},
          "✅ **{var:site}** répond de nouveau", [lien("Ouvrir la Passerelle", "{var:lien}")],
          champs=[("En panne pendant", "{var:duree}"), ("Depuis", "{var:depuis}")]),
        f(c.BOTPANEL_SLUG_DEMANDE, "Nouvelle demande d'accès", "Quand quelqu'un demande à entrer, avec Accepter et Refuser.",
          {"nom_complet": "Prénom et nom", "email": "Son adresse e-mail", "message": "Le mot laissé dans la demande",
           "lien": "La page des demandes", "id": "Numéro de la demande", "site": "Nom de la Passerelle"},
          "🔑 **{var:nom_complet}** demande l'accès",
          [decision("Accepter", "accepter"), decision("Refuser", "refuser", "danger"), lien("Voir les demandes", "{var:lien}")],
          [("E-mail", "{var:email}"), ("Demande n°", "{var:id}"), ("Son message", "{var:message}", False)]),
        f(c.BOTPANEL_SLUG_PANNE, "Un site ne répond plus", "Quand la surveillance voit un site en panne.",
          {**V_SITE, "adresse": "Adresse locale du site", "probleme": "Ce qui ne va pas", "depuis": "Depuis quand", "duree": "Depuis combien de temps",
           **V_BOUTONS},
          "🔴 **{var:site}** ne répond plus", [ordre("Redémarrer", "redemarrer"), ouvrir, fiche],
          champs=[("Problème", "{var:probleme}", False), ("Depuis", "{var:depuis}"), ("Adresse", "{var:adresse}")]),
        f(c.BOTPANEL_SLUG_RETABLI, "Le site répond de nouveau", "Quand un site en panne répond de nouveau.",
          {**V_SITE, "adresse": "Adresse locale du site", "depuis": "Depuis quand il était en panne",
           "duree": "Combien de temps il est resté en panne", **V_BOUTONS},
          "🟢 **{var:site}** répond de nouveau", [ouvrir],
          champs=[("En panne pendant", "{var:duree}"), ("Depuis", "{var:depuis}"), ("Adresse", "{var:adresse}")]),
        f("site_maj_reussie", "Mise à jour faite", "Quand le panel a mis un site à jour.", {**V_SITE, "version": "La nouvelle version", **V_BOUTONS},
          "⬆️ **{var:site}** est à jour", [ouvrir, ordre("Revenir à la version d'avant", "revenir", "danger")],
          champs=[("Version", "{var:version}")]),
        f("site_maj_annulee", "Mise à jour ratée", "Quand une mise à jour rate et que le site revient à la version d'avant.", {**V_SITE, "adresse": "Adresse locale du site", **V_BOUTONS},
          "↩️ **{var:site}** : la mise à jour a raté, retour à la version d'avant.", [ordre("Réessayer", "mettre_a_jour"), fiche],
          champs=[("Ce qui s'est passé", "{var:message}", False)]),
        f("agent_deconnecte", "Agent sans nouvelles", "Quand l'agent d'un site ne parle plus au panel depuis 10 minutes.", {**V_SITE, "depuis": "Dernières nouvelles", "duree": "Depuis combien de temps", **V_BOUTONS},
          "⚠️ **{var:site}** : l'agent ne donne plus de nouvelles", [fiche],
          champs=[("Dernières nouvelles", "{var:depuis}")]),
        f("site_erreurs_en_boucle", "Erreurs en boucle", "Quand un site note beaucoup d'erreurs en peu de temps.", {**V_SITE, "nombre": "Nombre d'erreurs", **V_BOUTONS},
          "⚠️ **{var:site}** : des erreurs en boucle", [lien("Voir les erreurs", f"{hub}/panel/erreurs"), fiche],
          champs=[("Erreurs", "{var:nombre}"), ("Où les voir", "Journal → Erreurs du site")]),
        f("disque_urgence", "Disque : à regarder tout de suite", "Quand un site ou la Passerelle a moins de 10 % de place libre, ou quand un disque du serveur se dit lui-même en mauvais état.",
          {**V_SITE, **V_BOUTONS}, "🚨 **{var:site}** : un disque est à regarder tout de suite", [fiche],
          champs=[("Ce qui ne va pas", "{var:message}", False)]),
        f("disque_presque_plein", "Disque presque plein", f"Quand il reste moins de {seuils.lire()['disque']} % de place sur le disque d'un site (une fois par jour au plus). Le seuil se change dans Paramètres → Mes alertes.",
          {**V_SITE, "libre": "Place libre (en %)", **V_BOUTONS},
          "💾 **{var:site}** : le disque est presque plein", [fiche],
          champs=[("Place libre", "{var:libre}")]),
        f("site_lent", "Site lent", "Quand un site répond bien plus lentement que d'habitude pendant 10 minutes. Se règle dans Paramètres → Mes alertes.",
          {**V_SITE, "actuel": "Son temps de réponse", "habituel": "Son temps habituel", "depuis": "Depuis quand", **V_BOUTONS},
          "🐢 **{var:site}** est lent", [fiche],
          champs=[("Ce qui se passe", "{var:message}", False)]),
        f("disque_fatigue", "Un disque du serveur fatigue", "Quand Proxmox voit de nouvelles erreurs sur un disque, ou une usure avancée. Regardé une fois par jour.",
          {"site": "Le serveur", "message": "Ce qui ne va pas, en une phrase", "disque": "Le modèle et l'emplacement du disque",
           "fiche": "La page Machines du hub", "lien": "Adresse du hub"},
          "💽 Un disque du serveur fatigue", [lien("Voir les disques", "{var:fiche}")],
          champs=[("Disque", "{var:disque}"), ("Ce qui ne va pas", "{var:message}", False)]),
        f("console_ouverte", "Console ouverte", "À chaque ouverture d'une console, et quand une clé d'accès des consoles change.",
          {"site": "Consoles", "adresse": "Adresse locale du service", "message": "Ce qui s'est passé, en une phrase", "machine": "La machine ouverte",
           "avec": "La clé d'accès (ou le code) utilisée", "qui": "Qui l'a fait", **V_BOUTONS},
          "🖥️ {var:message}", [lien("Ouvrir les consoles", "{var:lien}")],
          champs=[("Machine", "{var:machine}"), ("Avec", "{var:avec}")]),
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
