"""Paramètres : la page commune, construite à partir des sections que les modules déclarent
(groupes et ordre de la charte : Mon compte, Ce site, Administration, Version, Aide)."""

from __future__ import annotations

from flask import current_app, redirect, render_template

from ...identite import connecte, visiteur
from .. import Contrat, Nav, blueprint, sections

bp = blueprint("parametres", __name__)

CONTRAT = Contrat(
    id="parametres", titre="Paramètres", commun=True,
    description="La page Paramètres commune à tous les sites.",
    nav=[Nav("Paramètres", "/parametres", "gear", "parametres", ordre=90, onglet=True,
             sous="Apparence, compte, réglages")],
    raccourcis=lambda v: [{"titre": "Paramètres", "sous": "Apparence, compte, réglages", "icone": "gear",
                           "mots": "reglages", "href": "/parametres"}],
)


def _texte(valeur, v) -> str:
    return valeur(v) if callable(valeur) else (valeur or "")


@bp.get("/parametres")
@connecte
def page():
    v = visiteur()
    groupes = []
    for gid, gtitre, liste in sections(v):
        rangees = []
        for s in liste:
            try:
                ctx = s.contexte() if s.contexte else {}
                sous = _texte(s.sous, v)
                aide_ = _texte(s.aide, v)
                badge = s.badge() if s.badge else ""
            except Exception:  # noqa: BLE001 — une section en panne ne casse pas la page
                current_app.logger.exception("Section %s", s.id)
                ctx, sous, badge, aide_ = {}, "Indisponible pour l'instant", "", ""
            rangees.append({"s": s, "ctx": ctx, "sous": sous, "badge": badge, "aide": aide_})
        groupes.append((gid, gtitre, rangees))
    return render_template("parametres/page.html", groupes=groupes, page="parametres")


@bp.get("/reglages")
@connecte
def ancienne_adresse():
    # Ancienne adresse des Réglages : le navigateur garde le #section en suivant la redirection.
    return redirect("/parametres", 301)
