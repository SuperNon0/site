"""Accueil : la page « / » avec les sites que la personne peut ouvrir."""

from __future__ import annotations

from itertools import groupby

from flask import render_template

from ...db import get_db
from ...identite import connecte, visiteur
from ...sites import site_visible
from .. import Contrat, Nav, blueprint
from ..statut import surveillance

bp = blueprint("accueil", __name__)

CONTRAT = Contrat(
    id="accueil", titre="Accueil", description="La liste des sites, filtrée selon les groupes de la personne.",
    nav=[Nav("Accueil", "/", "home", "accueil", ordre=10, onglet=True)],
    raccourcis=lambda v: [{"titre": "Accueil", "sous": "Tous les sites", "icone": "home", "href": "/"}],
)


@bp.get("/")
@connecte
def accueil():
    v = visiteur()
    lignes = get_db().execute("SELECT * FROM sites ORDER BY categorie = '', categorie, ordre, nom").fetchall()
    sites = [s for s in lignes if site_visible(s, v)]
    groupes = [(cat, list(items)) for cat, items in groupby(sites, key=lambda s: s["categorie"])]
    sante = surveillance.etats(get_db()) if v.admin else {}
    try:
        from ..agents import a_mettre_a_jour as _maj
        maj = _maj() if v.admin else []
    except Exception:  # noqa: BLE001 — l'accueil s'affiche toujours
        maj = []
    return render_template("accueil/accueil.html", a_mettre_a_jour=maj, groupes=groupes, nb_sites=len(sites), est_admin=v.admin,
                           page="accueil", sante=sante)
