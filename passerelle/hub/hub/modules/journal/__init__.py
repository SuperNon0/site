"""Journal : qui a fait quoi dans le hub (500 dernières lignes). `db.journaliser()` écrit ici."""

from __future__ import annotations

from flask import render_template

from ...db import get_db
from ...identite import admin
from .. import Contrat, Nav, Section, blueprint

bp = blueprint("journal", __name__)

SCHEMA = """
CREATE TABLE IF NOT EXISTS journal (
    id      INTEGER PRIMARY KEY AUTOINCREMENT,
    quand   TEXT NOT NULL DEFAULT (datetime('now')),
    qui     TEXT NOT NULL,
    quoi    TEXT NOT NULL
);
"""


def _dernieres() -> dict:
    return {"lignes": get_db().execute("SELECT * FROM journal ORDER BY id DESC LIMIT 8").fetchall()}


CONTRAT = Contrat(
    id="journal", titre="Journal", commun=True,
    description="Qui a changé quoi, et quand.",
    sections=[Section("journal", "Journal", "clock", "administration", "journal/section.html",
                      aide='Les dernières actions faites dans le hub. Les connexions sont dans Authentik (rubrique Événements).',
                      sous="Qui a changé quoi", ordre=50, admin=True, contexte=_dernieres)],
    nav=[Nav("Journal", "/admin/journal", "clock", "journal", admin=True, ordre=30, zone="outils",
             sous="Actions, alertes, erreurs")],
    raccourcis=lambda v: [{"titre": "Journal", "sous": "Qui a fait quoi", "icone": "clock",
                           "href": "/admin/journal"}] if v.admin else [],
    schema=SCHEMA,
)


@bp.get("/admin/journal")
@admin
def liste():
    lignes = get_db().execute("SELECT * FROM journal ORDER BY id DESC LIMIT 200").fetchall()
    return render_template("journal/liste.html", lignes=lignes, page="journal", rubrique="journal")
