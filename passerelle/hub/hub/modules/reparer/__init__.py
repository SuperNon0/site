"""Réparer (Paramètres → Réparer) : voir ce qui remplit le disque de la Passerelle et faire le ménage sans console.

Le hub ne touche à rien lui-même : il dépose une demande dans DATA_DIR/reparer/, et le service systemd
« passerelle-reparer » (maj/reparer.py, en root dans le LXC) mesure ou fait le ménage, puis répond dans le même
dossier. Condition de Noë (22/12/2026) : le bouton fait les bonnes choses et ne casse rien. Donc une liste fermée
d'actions, montrées avant d'être faites, et choisies parmi ce que la dernière mesure a trouvé."""

from __future__ import annotations

import json
import os
import secrets
import time
from datetime import datetime, timezone
from pathlib import Path

from flask import jsonify, request

from ...db import journaliser
from ...identite import admin
from ...outils import cfg, json_err, qui
from .. import Contrat, Section, blueprint

# id → (titre, ce que ça fait, dans le « ? »). Les mêmes id que ACTIONS dans maj/reparer.py.
ACTIONS = {
    "images": ("Anciennes versions du hub et d'Authentik",
               "Chaque mise à jour laisse l'ancienne version sur le disque. Seules celles qu'aucun programme n'utilise "
               "partent. Rien ne s'arrête."),
    "cache": ("Restes de fabrication du hub",
              "Des fichiers gardés pour fabriquer le hub plus vite à la prochaine mise à jour. Ceux de moins de 3 jours "
              "restent. Rien ne s'arrête."),
    "systeme": ("Fichiers temporaires du système",
                "Les paquets d'installation déjà installés et les vieux journaux du système (les 100 derniers Mo "
                "restent). Rien ne s'arrête."),
    "base": ("Vieilles traces d'Authentik",
             "Les tâches finies depuis plus de 3 jours et les événements de plus de 30 jours. Aucun compte, aucun "
             "réglage, aucun site. Une sauvegarde complète est faite et vérifiée avant. Se connecter peut être lent "
             "pendant 1 à 5 minutes."),
}
POSTES = {
    "images": "Programmes (hub, Authentik…)", "cache": "Restes de fabrication", "journaux": "Journaux des programmes",
    "base": "Base d'Authentik", "sauvegardes": "Sauvegardes", "hub": "Données du hub",
    "systeme": "Fichiers temporaires du système", "reste": "Le système et le reste",
}
DEMANDE_MAX_S = 60          # demande jamais prise par le service
MUET_MAX_S = 2 * 60         # plus de battement : le ménage a été coupé
APERCU_MAX_S = 15 * 60      # on ne nettoie que sur une mesure récente
RESULTAT_S = 30 * 60        # le dernier résultat reste affiché ce temps-là


def _dossier() -> Path:
    return Path(cfg().DATA_DIR) / "reparer"


def _json(nom: str) -> dict:
    try:
        d = json.loads((_dossier() / nom).read_text(encoding="utf-8"))
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def _age(iso: str) -> float:
    try:
        return (datetime.now(timezone.utc) - datetime.fromisoformat(iso)).total_seconds()
    except (TypeError, ValueError):
        return 1e9


def _demande() -> dict | None:
    """La demande pas encore prise par le service, avec son âge."""
    p = _dossier() / "demande"
    try:
        age = time.time() - p.stat().st_mtime
    except OSError:
        return None
    return {**_json("demande"), "age": age}


def etat() -> dict:
    apercu, menage, demande = _json("apercu.json"), _json("etat.json"), _demande()
    phase, message = "", ""
    if demande and demande["age"] > DEMANDE_MAX_S:
        message = "Le service du ménage ne répond pas. Rien n'a été touché. Mets la Passerelle à jour pour le remettre."
    elif demande:
        phase = "menage" if demande.get("quoi") == "reparer" else "mesure"
    elif menage.get("etat") == "en_cours":
        if time.time() - float(menage.get("battement") or 0) > MUET_MAX_S:
            menage = {**menage, "etat": "echec", "fin": menage.get("debut", ""), "message": "Le ménage a été coupé en route."}
        else:
            phase = "menage"
    if not phase and not message:
        # Demande prise, réponse pas encore écrite : la mesure tourne.
        voulu = _json("voulu.json")
        if voulu.get("id") and voulu["id"] != apercu.get("id") and _age(voulu.get("quand", "")) < 3 * 60:
            phase = "mesure"
    if menage.get("etat") not in ("", None, "en_cours") and _age(menage.get("fin", "")) > RESULTAT_S:
        menage = {}

    actions = []
    for a in apercu.get("actions") or []:
        if a.get("id") in ACTIONS and a.get("utile"):
            titre, aide = ACTIONS[a["id"]]
            actions.append({"id": a["id"], "titre": titre, "aide": aide, "gain": a.get("gain", 0),
                            "au_plus": bool(a.get("au_plus")), "bloque": bool(a.get("bloque"))})
    etapes = [{**e, "titre": ACTIONS[e["id"]][0]} for e in menage.get("etapes") or [] if e.get("id") in ACTIONS]
    return {
        "service": (_dossier() / "service").exists(), "phase": phase, "message": message,
        "apercu": {"id": apercu.get("id", ""), "quand": apercu.get("quand", ""), "disque": apercu.get("disque"),
                   "recent": _age(apercu.get("quand", "")) < APERCU_MAX_S,
                   "postes": [{"titre": POSTES[p["id"]], "taille": p["taille"]} for p in apercu.get("postes") or []
                              if p.get("id") in POSTES],
                   # Une mesure ratée n'est pas « rien à nettoyer » : on le dit.
                   "pas_mesure": [ACTIONS[a["id"]][0] for a in apercu.get("actions") or []
                                  if a.get("erreur") and a.get("id") in ACTIONS],
                   "actions": actions} if apercu else None,
        "menage": {**{k: menage.get(k) for k in ("etat", "message", "problemes", "avant", "apres", "fin")},
                   "etapes": etapes} if menage else None,
    }


def en_cours() -> bool:
    return etat()["phase"] == "menage"


def _deposer(quoi: str, **plus) -> None:
    """Écrit la demande d'un coup (jamais lue à moitié). voulu.json garde son numéro pour suivre la mesure."""
    d = _dossier()
    ident = secrets.token_hex(8)
    for nom, contenu in (("voulu.json", {"id": ident, "quand": datetime.now(timezone.utc).isoformat()}),
                         ("demande", {"id": ident, "quoi": quoi, **plus})):
        tmp = d / f".{nom}.{ident}"
        tmp.write_text(json.dumps(contenu), encoding="utf-8")
        os.replace(tmp, d / nom)


CONTRAT = Contrat(
    id="reparer", titre="Réparer", js=True,
    description="Voir ce qui remplit le disque de la Passerelle et faire le ménage sans console.",
    sections=[Section("reparer", "Réparer", "wrench", "administration", "reparer/section.html",
                      sous="Place sur le disque, ménage", ordre=42, admin=True,
                      aide="Montre ce qui prend de la place sur le disque de la Passerelle et ce qui peut partir sans "
                           "risque. Rien ne se fait avant que tu confirmes. Jamais touchés : tes comptes, tes réglages, "
                           "tes sites et les données du hub. Pendant le ménage, le hub vérifie après chaque "
                           "étape que tout tourne encore, et s'arrête au premier problème.")],
    raccourcis=lambda v: [{"titre": "Réparer", "sous": "Place sur le disque, ménage", "icone": "wrench",
                           "mots": "disque plein place menage nettoyer panne", "href": "/parametres#reparer"}]
    if v.admin else [],
)

bp = blueprint("reparer", __name__)
SANS_SERVICE = "Le bouton Réparer s'installe à la prochaine mise à jour de la Passerelle (Paramètres → Mise à jour)."


@bp.get("/api/reparer")
@admin
def api_etat():
    return jsonify({"ok": True, **etat()})


class Refuse(Exception):
    """Pas maintenant, ou pas ça : le message dit pourquoi, et rien n'a été demandé."""

    def __init__(self, message: str, code: int = 409):
        super().__init__(message)
        self.code = code


def _libre(e: dict) -> None:
    if not e["service"]:
        raise Refuse(SANS_SERVICE)
    if e["phase"]:
        raise Refuse("C'est déjà en cours.")


def regarder() -> None:
    _libre(etat())
    _deposer("regarder")


def lancer(ident, choix, par: str) -> list[str]:
    """Demande le ménage. Le même contrôle pour le bouton du hub et pour Claude (module mcp) : seulement des lignes
    montrées par la dernière mesure, désignée par son numéro. Rend les actions demandées."""
    e = etat()
    _libre(e)
    a = e["apercu"]
    if not a or not a["recent"] or ident != a["id"]:
        raise Refuse("La mesure a changé depuis : regarde la liste à nouveau.")
    possibles = [x["id"] for x in a["actions"] if not x["bloque"]]
    if not isinstance(choix, list) or not choix or any(c not in possibles for c in choix):
        raise Refuse("Choisis au moins une ligne de la liste.", 422)
    from ..maj import etat as etat_maj
    if etat_maj()["maj"].get("etat") in ("en_attente", "en_cours"):
        raise Refuse("Une mise à jour est en cours : attends qu'elle soit finie.")
    choix = [c for c in possibles if c in choix]
    journaliser(par, "Réparer : " + ", ".join(ACTIONS[c][0][0].lower() + ACTIONS[c][0][1:] for c in choix))
    _deposer("reparer", actions=choix)
    return choix


@bp.post("/api/reparer/regarder")
@admin
def api_regarder():
    try:
        regarder()
    except Refuse as r:
        return json_err(str(r), r.code)
    return jsonify({"ok": True})


@bp.post("/api/reparer/lancer")
@admin
def api_lancer():
    corps = request.get_json(silent=True)
    corps = corps if isinstance(corps, dict) else {}
    try:
        lancer(corps.get("apercu"), corps.get("actions"), qui())
    except Refuse as r:
        return json_err(str(r), r.code)
    return jsonify({"ok": True})
