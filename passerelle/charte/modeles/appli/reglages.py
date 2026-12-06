"""Réglages modifiables dans Paramètres, gardés en base : ils passent avant le .env.

Pour ajouter un réglage propre au site : une ligne dans CHAMPS, puis le champ
dans templates/parametres.html (section « Ce site »). Rien à faire ailleurs.
"""

from __future__ import annotations

import sqlite3
from pathlib import Path

from flask import current_app, g

SCHEMA = """
CREATE TABLE IF NOT EXISTS reglages (
    cle    TEXT PRIMARY KEY,
    valeur TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS journal (
    id     INTEGER PRIMARY KEY AUTOINCREMENT,
    quand  TEXT NOT NULL DEFAULT (datetime('now')),
    qui    TEXT NOT NULL,
    quoi   TEXT NOT NULL
);
"""

# (clé, libellé, longueur maximale). La clé est aussi l'attribut de Config.
CHAMPS = [
    ("NOM_SITE", "Nom affiché", 40),
    ("BOTPANEL_URL", "Adresse de BotPanel", 200),
]


def db() -> sqlite3.Connection:
    if "db" not in g:
        chemin = Path(current_app.config["SITE"].DATA_DIR) / "site.db"
        chemin.parent.mkdir(parents=True, exist_ok=True)
        g.db = sqlite3.connect(chemin, timeout=10)
        g.db.row_factory = sqlite3.Row
        g.db.execute("PRAGMA journal_mode=WAL")
    return g.db


def fermer(_exc=None) -> None:
    d = g.pop("db", None)
    if d is not None:
        d.close()


# Migrations de la base du site, dans l'ordre, jamais modifiées une fois publiées :
# on en AJOUTE une à la fin. Une sauvegarde est faite toute seule avant (charte, point A1).
MIGRATIONS: list[str] = [
    # "ALTER TABLE notes ADD COLUMN couleur TEXT",
]


def init() -> None:
    db().executescript(SCHEMA)
    db().execute("CREATE TABLE IF NOT EXISTS schema_version (n INTEGER NOT NULL)")
    if db().execute("SELECT COUNT(*) FROM schema_version").fetchone()[0] == 0:
        db().execute("INSERT INTO schema_version (n) VALUES (?)", (len(MIGRATIONS),))   # base neuve
    db().commit()
    faites = db().execute("SELECT n FROM schema_version").fetchone()[0]
    if faites < len(MIGRATIONS):
        from . import sauvegardes
        sauvegardes.sauvegarder(current_app.config["SITE"], "avant-migration")
        for sql in MIGRATIONS[faites:]:
            db().executescript(sql)
        db().execute("UPDATE schema_version SET n = ?", (len(MIGRATIONS),))
        db().commit()


def appliquer(cfg) -> None:
    """Recopie dans la configuration les réglages enregistrés (ils gagnent sur le .env)."""
    for cle, valeur in db().execute("SELECT cle, valeur FROM reglages"):
        if any(cle == c for c, _l, _m in CHAMPS):
            setattr(cfg, cle, valeur)


def valider(donnees: dict) -> tuple[dict, dict]:
    valeurs, erreurs = {}, {}
    for cle, libelle, maxi in CHAMPS:
        if cle not in donnees:
            continue
        v = str(donnees[cle] or "").strip()
        if len(v) > maxi:
            erreurs[cle] = f"{libelle} : {maxi} caractères au plus."
        elif cle == "NOM_SITE" and not v:
            erreurs[cle] = "Le nom ne peut pas être vide."
        elif cle.endswith("_URL") and v and not v.startswith(("http://", "https://")):
            erreurs[cle] = "Une adresse commence par http:// ou https://."
        else:
            valeurs[cle] = v.rstrip("/") if cle.endswith("_URL") else v
    return valeurs, erreurs


def enregistrer(valeurs: dict, qui: str) -> list[str]:
    cfg = current_app.config["SITE"]
    changees = [k for k, v in valeurs.items() if getattr(cfg, k, None) != v]
    for k in changees:
        db().execute("INSERT INTO reglages (cle, valeur) VALUES (?, ?) "
                     "ON CONFLICT(cle) DO UPDATE SET valeur = excluded.valeur", (k, valeurs[k]))
        setattr(cfg, k, valeurs[k])
    if changees:
        noms = ", ".join(lib for c, lib, _m in CHAMPS if c in changees)
        db().execute("INSERT INTO journal (qui, quoi) VALUES (?, ?)", (qui, f"Paramètres modifiés : {noms}"))
    db().commit()
    return changees


def effacer(qui: str) -> None:
    """Zone sensible : revient aux valeurs du .env."""
    db().execute("DELETE FROM reglages")
    db().execute("INSERT INTO journal (qui, quoi) VALUES (?, ?)", (qui, "Paramètres remis à zéro"))
    db().commit()
