"""Version et nouveautés (charte, point A4). Le MÊME fichier sur tous les sites.

La version du site est celle de la première entrée de nouveautes.json (à la racine du
dépôt), écrit à la main en français simple, du point de vue de la personne :
- un AJOUT (même petit) = nouvelle entrée en tête, version suivante (1.4 → 1.5),
  date du jour, titre, resume (une ou deux phrases), ajouts ;
- une CORRECTION = une ligne dans « corrections » de l'entrée en tête, version inchangée ;
- le premier chiffre ne change que si Noë le demande.
Le numéro affiché ajoute le commit en place (ex. « 1.5 · a1b2c3d »).
"""

from __future__ import annotations

import json
from pathlib import Path

FICHIER = Path(__file__).resolve().parent.parent / "nouveautes.json"


def toutes() -> list[dict]:
    try:
        d = json.loads(FICHIER.read_text(encoding="utf-8"))
        return [e for e in d if isinstance(e, dict) and e.get("version")]
    except (OSError, ValueError):
        return []


def version() -> str:
    t = toutes()
    return str(t[0]["version"]) if t else "0.0"
