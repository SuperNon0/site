"""Lanceur : la liste des sites pour le logiciel MultiOutils (lanceur de tous les sites).

GET /api/lanceur/sites, derrière Authentik : le logiciel l'appelle avec sa session de connexion. Seulement
les sites qui ont un agent branché (règle de Noë), le hub en premier (numéro 0). Même source que l'appli
« Mes sites » du téléphone (telephone._sites). Le choix « quels sites et dans quel ordre » est rangé dans
les Paramètres du logiciel, pas ici. Voir LISEZMOI.md."""

from __future__ import annotations

from flask import jsonify

from ...identite import connecte, visiteur
from ...outils import cfg
from .. import Contrat, blueprint

bp = blueprint("lanceur", __name__)

CONTRAT = Contrat(
    id="lanceur", titre="Lanceur",
    description="La liste des sites pour le logiciel MultiOutils.",
)


def sites_du_lanceur(v) -> list[dict]:
    from ..telephone import _sites
    c = cfg()
    sortie = []
    from ..consoles import site as site_consoles
    consoles = site_consoles()
    for s in _sites(v, details=True):
        # Les consoles n'ont pas d'agent, exprès (../consoles/LISEZMOI.md) : elles sont quand même dans le lanceur.
        branche = s["agent"] or (consoles is not None and s["numero"] == consoles["id"])
        if not branche or not s["cadre"]:
            continue
        logo = s["image"] or ""
        if logo.startswith("/"):
            logo = c.HUB_URL + logo
        sortie.append({"id": s["numero"], "nom": s["nom"], "adresse": s["url"], "logo": logo,
                       "couleur": s["teinte"], "icone": s["icone"], "ordre": s["ordre"], "etat": s["etat"],
                       "version": s["version"], "nouvelle_version": s["nouvelle_version"]})
    sortie.sort(key=lambda x: (x["id"] != 0, x["ordre"]))
    return sortie


@bp.get("/api/lanceur/sites")
@connecte
def api_sites():
    resp = jsonify({"ok": True, "format": 1, "sites": sites_du_lanceur(visiteur())})
    resp.headers["Cache-Control"] = "no-store"
    return resp
