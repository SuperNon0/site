"""Idées regroupées (3.7) : le fichier d'idées de chaque site (docs/IDEES.md, ou celui que nomme son
passerelle.json) et celui du hub, rangés par site, avec « Copier pour Claude ».

L'agent lit le fichier (action lire_idees) : toutes les 6 heures, et sur le bouton « Relever ».
Pour ajouter une idée, Noë continue de la dire à Claude dans le projet du site.
"""

from __future__ import annotations

import re

from flask import jsonify, render_template

from ...db import get_db
from ...identite import admin
from ...outils import cfg, qui, tache_unique
from .. import Contrat, Nav, blueprint

bp = blueprint("idees", __name__)

SCHEMA = """
CREATE TABLE IF NOT EXISTS idees (
    site_id INTEGER PRIMARY KEY,
    texte   TEXT NOT NULL DEFAULT '',
    le      TEXT NOT NULL DEFAULT (datetime('now'))
);
"""


def garder(site_id: int, texte: str) -> None:
    """Appelé quand l'agent rend le fichier (module agents, ordre lire_idees fini)."""
    get_db().execute("INSERT INTO idees (site_id, texte, le) VALUES (?, ?, datetime('now')) "
                     "ON CONFLICT(site_id) DO UPDATE SET texte = excluded.texte, le = excluded.le",
                     (site_id, (texte or "")[:200_000]))


def demander(_app=None, par: str = "panel") -> int:
    """Demande le fichier d'idées à chaque agent connecté. Rend le nombre de demandes."""
    from ..agents import ordonner
    n = 0
    for a in get_db().execute("SELECT site_id FROM agents WHERE connecte = 1 AND revoque = 0").fetchall():
        deja = get_db().execute("SELECT 1 FROM ordres WHERE site_id = ? AND action = 'lire_idees' "
                                "AND etat IN ('attente', 'envoye', 'en_cours')", (a["site_id"],)).fetchone()
        if not deja:
            ordonner(a["site_id"], "lire_idees", par=par)
            n += 1
    return n


CONTRAT = Contrat(
    id="idees", titre="Idées",
    description="Les idées notées pour chaque site, au même endroit.", js=True,
    nav=[Nav("Idées", "/panel/idees", "star", "idees", admin=True, ordre=41, zone="outils", sous="Tous les sites")],
    raccourcis=lambda v: [{"titre": "Idées", "sous": "Tous les sites", "icone": "star", "href": "/panel/idees",
                           "mots": "idees envies a faire"}] if v.admin else [],
    schema=SCHEMA,
    demarrer=lambda app: tache_unique(app, "idees", 6 * 3600, demander),
)


@bp.get("/panel/idees")
@admin
def page():
    db = get_db()
    noms = {0: cfg().NOM_SITE, **{s["id"]: s["nom"] for s in db.execute("SELECT id, nom FROM sites")}}
    blocs = []
    for l in db.execute("SELECT * FROM idees ORDER BY site_id").fetchall():
        texte = l["texte"].strip()
        nom = noms.get(l["site_id"], f"site {l['site_id']}")
        nombre = sum(1 for x in texte.splitlines() if re.match(r"\s*([-*+]|\d+[.)])\s+\S", x))
        blocs.append({"site_id": l["site_id"], "site": nom, "texte": texte, "le": l["le"], "nombre": nombre,
                      "claude": f"Idées notées pour le site « {nom} » (fichier IDEES.md) :\n\n{texte}\n"})
    return render_template("idees/page.html", blocs=blocs, page="idees")


@bp.post("/api/panel/idees/relever")
@admin
def relever():
    n = demander(par=qui())
    return jsonify({"ok": True, "demandes": n,
                    "message": f"Demandé à {n} site{'s' if n > 1 else ''} : la page se met à jour dans quelques secondes."})
