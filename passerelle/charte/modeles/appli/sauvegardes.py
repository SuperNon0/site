"""Sauvegardes de la base (charte, point A1). Le MÊME fichier sur tous les sites.

- Une copie datée de la base est faite toute seule avant chaque mise à jour, chaque
  migration et chaque import ; on garde les GARDER dernières.
- Paramètres → Mes données : date de la dernière, « Sauvegarder maintenant »,
  « Restaurer » (une sauvegarde de l'état actuel est faite juste avant).
- Copie par l'API de sauvegarde de SQLite : sûre même quand le site tourne.
"""

from __future__ import annotations

import re
import sqlite3
from datetime import datetime
from pathlib import Path

GARDER = 10
_MOIS = ["janv.", "févr.", "mars", "avr.", "mai", "juin", "juil.", "août", "sept.", "oct.", "nov.", "déc."]
_NOM = re.compile(r"^site-\d{8}-\d{6}(-[a-z0-9-]{1,30})?\.db$")


def dossier(cfg) -> Path:
    d = Path(cfg.DATA_DIR) / "sauvegardes"
    d.mkdir(parents=True, exist_ok=True)
    return d


def base(cfg) -> Path:
    return Path(cfg.DATA_DIR) / "site.db"


def sauvegarder(cfg, raison: str = "manuelle") -> Path | None:
    """Copie la base dans data/sauvegardes/site-AAAAMMJJ-HHMMSS-raison.db. None s'il n'y a pas de base."""
    if not base(cfg).exists():
        return None
    raison = re.sub(r"[^a-z0-9-]+", "-", raison.lower()).strip("-")[:30] or "manuelle"
    cible = dossier(cfg) / f"site-{datetime.now():%Y%m%d-%H%M%S}-{raison}.db"
    source = sqlite3.connect(base(cfg), timeout=10)
    copie = sqlite3.connect(cible)
    try:
        source.backup(copie)
    finally:
        copie.close()
        source.close()
    _menage(cfg)
    return cible


def _menage(cfg) -> None:
    for vieux in liste_fichiers(cfg)[GARDER:]:
        vieux.unlink(missing_ok=True)


def liste_fichiers(cfg) -> list[Path]:
    return sorted((p for p in dossier(cfg).glob("site-*.db") if _NOM.match(p.name)),
                  key=lambda p: (p.stat().st_mtime, p.name), reverse=True)


def liste(cfg) -> list[dict]:
    out = []
    for p in liste_fichiers(cfg):
        morceaux = p.stem.split("-", 3)          # site, date, heure, raison
        quand = datetime.strptime(f"{morceaux[1]}{morceaux[2]}", "%Y%m%d%H%M%S")
        out.append({"nom": p.name, "quand": quand.isoformat(timespec="minutes"),
                    "affiche": f"{quand.day} {_MOIS[quand.month - 1]} {quand.year} à {quand:%H:%M}",
                    "raison": morceaux[3] if len(morceaux) > 3 else "", "taille": p.stat().st_size})
    return out


def restaurer(cfg, nom: str) -> None:
    """Remet une sauvegarde à la place de la base actuelle (sauvegardée juste avant)."""
    if not _NOM.match(nom or "") or not (dossier(cfg) / nom).exists():
        raise ValueError("Sauvegarde introuvable.")
    sauvegarder(cfg, "avant-restauration")
    source = sqlite3.connect(dossier(cfg) / nom)
    cible = sqlite3.connect(base(cfg), timeout=10)
    try:
        source.backup(cible)
    finally:
        cible.close()
        source.close()
