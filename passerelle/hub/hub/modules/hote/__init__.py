"""Hôte d'essai : une page qui joue « l'hôte » du mode intégré (contrat « hôte » v1, interface commune).

Elle ouvre un site dans un cadre, dessine SES menus dans sa propre barre (comme le logiciel MultiOutils ou
l'appli « Mes sites » le feront), et montre tous les messages échangés. Sert à essayer un site en mode intégré
sans le logiciel, et au développement de MultiOutils. Admins seulement, hors des menus. Voir LISEZMOI.md."""

from __future__ import annotations

from flask import render_template

from ...identite import admin, visiteur
from .. import Contrat, blueprint

bp = blueprint("hote", __name__)

CONTRAT = Contrat(
    id="hote", titre="Hôte d'essai",
    description="Essayer un site en mode intégré (comme dans le logiciel MultiOutils), avec les messages échangés.",
    raccourcis=lambda v: [{"titre": "Hôte d'essai", "sous": "Un site en mode intégré", "icone": "layers",
                           "href": "/hote-essai", "mots": "integre multioutils logiciel lanceur hote essai"}]
    if v.admin else [],
)


@bp.get("/hote-essai")
@admin
def page():
    from ..telephone import _sites
    sites = [s for s in _sites(visiteur()) if s["cadre"]]
    return render_template("hote/page.html", sites=sites, page="hote")
