"""Journal : qui a fait quoi dans le hub (500 dernières lignes). `db.journaliser()` écrit ici."""

from __future__ import annotations

import re
from itertools import groupby

from flask import render_template, request

from ... import _instant, jour_fr
from ...db import get_db
from ...identite import admin, visiteur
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


# Le genre d'une action, lu dans sa phrase : (id, nom affiché, icône, mots). Le premier qui correspond gagne.
GENRES = [
    ("pannes", "Pannes", "alert", r"en panne|de nouveau en ligne|ne répondait plus|: lent|plus lent|agent déconnecté|se sont tus|Disque |: éteint"),
    ("maj", "Mises à jour", "download", r"mis à jour|mise à jour|mettre à jour|version (précédente|d'avant)|sauvegarde"),
    ("personnes", "Personnes", "users", r"accepté|refusé|accès|invitation|la demande de|bloqué|sites (pas tous partagés|de )|personnes"),
    ("reglages", "Réglages", "gear", r"réglages|Mes alertes|logo|Plafond|notification|Claude du hub|branche suivie|Authentik"),
    ("sites", "Sites", "layers", r"site|agent|maintenance|redémarr|conteneur|clé|Consoles|a vérifié|logiciel"),
]
AUTRE = ("autre", "Autre", "clock")


def _qui(nom: str, moi: str) -> str:
    """« Toi », « Claude » ou « Le hub » plutôt qu'une adresse."""
    if moi and nom.lower() == moi:
        return "Toi"
    m = re.fullmatch(r"Claude \((.*)\)", nom)
    if m:
        return "Claude" if m[1].lower() == moi else f"Claude ({m[1]})"
    return "Le hub" if nom in ("panel", "surveillance", "consoles", "?") else nom


def presenter(lignes, moi: str) -> list[dict]:
    """Chaque ligne, prête à lire : la phrase sans son sujet (« Modifié le site Ciné »), qui, l'heure, l'icône."""
    moi, sortie = (moi or "").lower(), []
    for l in lignes:
        quoi = l["quoi"]
        gid, _nom, icone = next(((g, n, i) for g, n, i, mots in GENRES if re.search(mots, quoi, re.I)), AUTRE)
        phrase = re.sub(r"^a (?=\w)", "", quoi)
        d = _instant(l["quand"])
        sortie.append({"quoi": phrase[:1].upper() + phrase[1:], "qui": _qui(l["qui"], moi), "genre": gid, "icone": icone,
                       "quand": l["quand"], "jour": jour_fr(l["quand"]), "heure": f"{d.hour} h {d.minute:02d}" if d else l["quand"]})
    return sortie


def _dernieres() -> dict:
    v = visiteur()
    return {"lignes": presenter(get_db().execute("SELECT * FROM journal ORDER BY quand DESC, id DESC LIMIT 8").fetchall(), v.email if v else "")}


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
    genres = [(g[0], g[1]) for g in GENRES] + [AUTRE[:2]]
    genre = request.args.get("genre", "")
    genre = genre if genre in dict(genres) else ""
    lignes = presenter(get_db().execute("SELECT * FROM journal ORDER BY quand DESC, id DESC LIMIT 500").fetchall(), visiteur().email)
    lignes = [l for l in lignes if not genre or l["genre"] == genre][:200]
    jours = [(j, list(ls)) for j, ls in groupby(lignes, key=lambda l: l["jour"])]
    return render_template("journal/liste.html", jours=jours, genres=genres, genre=genre, page="journal", rubrique="journal")
