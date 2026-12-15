"""« Mes données » : tout exporter, tout importer (charte, point A2). Le MÊME fichier partout.

Format commun à tous les sites (un seul fichier JSON) :

    {"format": "<site>-export/1", "site": "Mon site", "version": "1.2",
     "exporte_le": "2026-12-06T10:00:00", "donnees": {"table": [{...}, ...], ...}}

Le site déclare ses tables dans TABLES (ordre : parents avant enfants). Les tables
communes (réglages, journal) ne sont pas exportées : ce sont des réglages, pas des données.
Importer REMPLACE les données des tables listées : aperçu d'abord, sauvegarde juste avant.
"""

from __future__ import annotations

import re
from datetime import datetime

from . import reglages as R
from . import sauvegardes as S

# Tables de données du site, parents avant enfants. À remplir par le site.
TABLES: list[str] = []


def _slug(nom: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", nom.lower()).strip("-") or "site"


def _colonnes(table: str) -> list[str]:
    return [r[1] for r in R.db().execute(f'PRAGMA table_info("{table}")')]


def exporter(cfg, version: str) -> dict:
    d = {t: [dict(l) for l in R.db().execute(f'SELECT * FROM "{t}"')] for t in TABLES}
    return {"format": f"{_slug(cfg.NOM_SITE)}-export/1", "site": cfg.NOM_SITE, "version": version,
            "exporte_le": datetime.now().isoformat(timespec="seconds"), "donnees": d}


def nom_fichier(cfg) -> str:
    return f"{_slug(cfg.NOM_SITE)}-export-{datetime.now():%Y%m%d}.json"


def verifier(cfg, fichier: dict) -> dict:
    """Aperçu : ce qui sera remplacé, table par table. Lève ValueError si le fichier ne va pas."""
    if not isinstance(fichier, dict) or not str(fichier.get("format", "")).endswith("-export/1"):
        raise ValueError("Ce fichier n'est pas un export de site.")
    if fichier["format"] != f"{_slug(cfg.NOM_SITE)}-export/1":
        raise ValueError(f"Ce fichier vient d'un autre site ({fichier.get('site') or fichier['format']}).")
    donnees = fichier.get("donnees")
    if not isinstance(donnees, dict):
        raise ValueError("Le fichier ne contient pas de données.")
    inconnues = [t for t in donnees if t not in TABLES]
    if inconnues:
        raise ValueError(f"Tables inconnues dans le fichier : {', '.join(inconnues)}.")
    return {"site": fichier.get("site"), "exporte_le": fichier.get("exporte_le"), "version": fichier.get("version"),
            "tables": [{"table": t, "actuel": R.db().execute(f'SELECT COUNT(*) FROM "{t}"').fetchone()[0],
                        "fichier": len(donnees.get(t) or [])} for t in TABLES]}


def importer(cfg, fichier: dict, qui: str) -> dict:
    apercu = verifier(cfg, fichier)
    S.sauvegarder(cfg, "avant-import")
    c = R.db()
    try:
        c.execute("BEGIN")
        for t in reversed(TABLES):            # enfants d'abord
            c.execute(f'DELETE FROM "{t}"')
        for t in TABLES:
            cols = _colonnes(t)
            for ligne in fichier["donnees"].get(t) or []:
                l = {k: v for k, v in ligne.items() if k in cols}
                if l:
                    c.execute(f'INSERT INTO "{t}" ({", ".join(chr(34) + k + chr(34) for k in l)}) '
                              f'VALUES ({", ".join("?" for _ in l)})', tuple(l.values()))
        c.execute("INSERT INTO journal (qui, quoi) VALUES (?, ?)", (qui, "Données importées depuis un fichier"))
        c.commit()
    except Exception:
        c.rollback()
        raise
    return apercu
