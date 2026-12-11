"""Statut : /sante (le hub vit), /statut (état détaillé, même format que les sites) et la
surveillance des sites (relève leur /statut, prévient par BotPanel). Voir LISEZMOI.md."""

from __future__ import annotations

import shutil
import time

from flask import current_app, jsonify

from ...db import get_db
from ...outils import cfg
from .. import Contrat, blueprint, problemes
from . import surveillance

bp = blueprint("statut", __name__)
DEMARRE = time.time()

CONTRAT = Contrat(
    id="statut", titre="Statut", commun=True,
    description="État du hub (/statut) et surveillance des sites.",
    schema=surveillance.SCHEMA, migrer=surveillance.migrer, demarrer=surveillance.demarrer,
)


@bp.get("/sante")
def sante():
    return jsonify({"ok": True})


@bp.get("/statut")
def statut():
    """État détaillé du hub, au même format que le /statut des sites (charte). Aucune donnée personnelle."""
    soucis = []
    try:
        get_db().execute("SELECT 1").fetchone()
    except Exception:  # noqa: BLE001
        soucis.append("La base de données ne répond pas.")
    libre = None
    try:
        u = shutil.disk_usage(cfg().DATA_DIR)
        libre = round(100 * u.free / u.total, 1)
        if libre < 5:
            soucis.append(f"Disque presque plein ({libre} % libre).")
    except OSError:
        soucis.append("Le dossier des données est introuvable.")
    soucis += problemes()
    corps = {"ok": not soucis, "site": cfg().NOM_SITE, "fichiers": current_app.config["VERSION"],
             "depuis_s": int(time.time() - DEMARRE), "disque_libre_pct": libre, "problemes": soucis}
    return jsonify(corps), 200 if not soucis else 503, {"Cache-Control": "no-store"}
