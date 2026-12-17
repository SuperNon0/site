"""Base SQLite du hub. Chaque module déclare ses tables (CONTRAT.schema) : voir modules/."""

from __future__ import annotations

import sqlite3
from pathlib import Path

from flask import current_app, g


def chemin_db() -> Path:
    return Path(current_app.config["HUB"].DATA_DIR) / "hub.db"


def get_db() -> sqlite3.Connection:
    if "db" not in g:
        chemin = chemin_db()
        chemin.parent.mkdir(parents=True, exist_ok=True)
        g.db = sqlite3.connect(chemin, timeout=15)   # attendre une écriture en cours plutôt que d'échouer
        g.db.row_factory = sqlite3.Row
        g.db.execute("PRAGMA journal_mode=WAL")
        g.db.execute("PRAGMA foreign_keys=ON")
    return g.db


def fermer_db(_exc=None) -> None:
    db = g.pop("db", None)
    if db is not None:
        db.close()


def init_db() -> None:
    from .modules import creer_tables
    creer_tables(get_db())


def journaliser(qui: str, quoi: str) -> None:
    db = get_db()
    db.execute("INSERT INTO journal (qui, quoi) VALUES (?, ?)", (qui, quoi))
    db.execute("DELETE FROM journal WHERE id NOT IN (SELECT id FROM journal ORDER BY id DESC LIMIT 500)")
    db.commit()
