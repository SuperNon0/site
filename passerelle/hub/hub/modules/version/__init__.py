"""Version et nouveautés : le numéro de version et ce qui a changé, écrit à la main en français
simple dans ../../nouveautes.json (même règle que les sites, voir la charte)."""

from __future__ import annotations

import json
from pathlib import Path

from .. import Contrat, Section

FICHIER = Path(__file__).resolve().parent.parent.parent / "nouveautes.json"


def toutes() -> list[dict]:
    try:
        d = json.loads(FICHIER.read_text(encoding="utf-8"))
        return [e for e in d if isinstance(e, dict) and e.get("version")]
    except (OSError, ValueError):
        return []


def version() -> str:
    t = toutes()
    return str(t[0]["version"]) if t else "0.0"


CONTRAT = Contrat(
    id="version", titre="Version et nouveautés", commun=True,
    description="Le numéro de version et la liste des nouveautés.",
    sections=[Section("nouveautes", "Version et nouveautés", "sparkle", "version", "version/section.html",
                      sous=lambda v: f"Version {version()}", ordre=10,
                      contexte=lambda: {"nouveautes": toutes(), "version": version()})],
    raccourcis=lambda v: [{"titre": "Nouveautés", "sous": f"Version {version()}", "icone": "sparkle",
                           "mots": "version quoi de neuf", "href": "/parametres#nouveautes"}],
)
