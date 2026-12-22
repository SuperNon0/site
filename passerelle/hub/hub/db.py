"""Base SQLite du hub. Chaque module déclare ses tables (CONTRAT.schema) : voir modules/."""

from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from pathlib import Path

from flask import current_app, g

ATTENTE_S = 15      # attendre une écriture en cours plutôt que d'échouer


def chemin_db() -> Path:
    return Path(current_app.config["HUB"].DATA_DIR) / "hub.db"


def _ouvrir(**options) -> sqlite3.Connection:
    """synchronous=NORMAL : en mode WAL, une écriture n'attend plus le disque en tenant le verrou de la base (c'était
    la cause de « database is locked » quand le disque est saturé, 22/12/2026). La base ne peut pas s'abîmer ; une
    coupure de courant peut seulement faire perdre les toutes dernières secondes."""
    chemin = chemin_db()
    chemin.parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(chemin, timeout=ATTENTE_S, **options)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA journal_mode=WAL")
    db.execute("PRAGMA synchronous=NORMAL")
    db.execute("PRAGMA foreign_keys=ON")
    return db


def get_db() -> sqlite3.Connection:
    if "db" not in g:
        g.db = _ouvrir()
    return g.db


@contextmanager
def attente_courte(secondes: float):
    """Dans ce bloc, une base occupée fait échouer l'écriture après ce délai au lieu de 15 s
    (sqlite3.OperationalError) : pour ce qui repassera de toute façon, ou ne doit pas faire attendre une page."""
    db = get_db()
    db.execute(f"PRAGMA busy_timeout = {int(secondes * 1000)}")
    try:
        yield db
    finally:
        db.execute(f"PRAGMA busy_timeout = {ATTENTE_S * 1000}")


def garder_ouverte(app) -> None:
    """Une connexion reste ouverte par processus. Sinon, chaque demande qui ferme la dernière connexion oblige
    SQLite à recopier son journal (WAL) dans la base puis à l'effacer : des écritures disque pour rien."""
    db = _ouvrir(check_same_thread=False)
    db.execute("SELECT COUNT(*) FROM sqlite_master").fetchone()     # la connexion ne compte qu'après une lecture
    app.extensions["base_ouverte"] = db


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
