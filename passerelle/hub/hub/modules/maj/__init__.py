"""Mise à jour du hub depuis GitHub, lancée depuis Paramètres. Le travail est fait hors du
conteneur par le service de mise à jour (mettre-a-jour.sh) ; le hub dépose une demande et lit
son état (service.py)."""

from __future__ import annotations

from flask import jsonify

from ...db import journaliser
from ...identite import admin
from ...outils import cfg, json_err, qui
from .. import Contrat, Section, blueprint
from . import service as M


def _sous(_v) -> str:
    e = M.etat(cfg())
    if e["dispo"].get("etat") == "nouveau":
        n = e["dispo"].get("nombre", 0)
        return f"{n} nouveauté{'s' if n != 1 else ''} disponible{'s' if n != 1 else ''}"
    return f"Version {e['version']['id']}" if e["version"].get("id") else "Version du hub"


def _badge() -> str:
    return "Nouveau" if M.etat(cfg())["dispo"].get("etat") == "nouveau" else ""


def _statut() -> list[str]:
    return ["La dernière mise à jour du hub a échoué."] if M.etat(cfg())["maj"]["etat"] == "echec" else []


CONTRAT = Contrat(
    id="maj", titre="Mise à jour", commun=True, js=True,
    description="Mettre à jour la passerelle depuis GitHub, sans ligne de commande.",
    sections=[Section("maj", "Mise à jour", "download", "administration", "maj/section.html",
                      aide='La passerelle (hub et Authentik) se met à jour depuis GitHub. Le hub redémarre pendant une minute ou deux : la page attend toute seule.',
                      sous=_sous, ordre=40, admin=True, contexte=lambda: {"maj": M.etat(cfg())}, badge=_badge)],
    raccourcis=lambda v: [{"titre": "Mise à jour", "sous": "Mettre le hub à jour", "icone": "download",
                           "mots": "version github nouveautes", "href": "/parametres#maj"}] if v.admin else [],
    statut=_statut,
)

bp = blueprint("maj", __name__)
SANS_SERVICE = "Le service de mise à jour n'est pas installé : lance une fois ./mettre-a-jour.sh dans le conteneur."


@bp.get("/api/maj")
@admin
def api_maj():
    return jsonify({"ok": True, **M.etat(cfg())})


@bp.post("/api/maj/verifier")
@admin
def api_verifier():
    if not M.etat(cfg())["service"]:
        return json_err(SANS_SERVICE, 409)
    M.demander(cfg(), "verif")
    return jsonify({"ok": True, "message": "Vérification lancée."})


@bp.post("/api/maj/lancer")
@admin
def api_lancer():
    e = M.etat(cfg())
    if not e["service"]:
        return json_err(SANS_SERVICE, 409)
    if e["maj"]["etat"] in ("en_attente", "en_cours"):
        return json_err("Une mise à jour est déjà en cours.", 409)
    M.demander(cfg(), "maj")
    journaliser(qui(), "Mise à jour lancée depuis le hub")
    return jsonify({"ok": True, "message": "Mise à jour lancée. Le hub va redémarrer pendant quelques instants."})
