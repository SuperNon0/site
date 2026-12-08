"""Brancher un projet : la clé X-Passerelle-Cle, les jetons des machines et le code à copier
dans un site (kit). Page d'aide pour les admins."""

from __future__ import annotations

from flask import render_template

from ...identite import admin
from .. import Contrat, Nav, blueprint

bp = blueprint("brancher", __name__)

CONTRAT = Contrat(
    id="brancher", titre="Brancher un projet", js=True,
    description="Clé, jetons et kit pour brancher un site sur la passerelle.",
    nav=[Nav("Brancher un projet", "/admin/brancher", "plug", "brancher", admin=True, ordre=20, zone="outils",
             sous="Clé, jetons, code pour tes sites")],
    raccourcis=lambda v: [{"titre": "Brancher un projet", "sous": "Clé, jetons, kit", "icone": "plug",
                           "href": "/admin/brancher"}] if v.admin else [],
)


@bp.get("/admin/brancher")
@admin
def page():
    return render_template("brancher/page.html", page="brancher")
