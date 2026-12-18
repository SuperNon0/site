"""Apparence partagée (1.7) et confort (2.10) : couleur, thème, taille du texte, contraste,
animations. Le choix vaut pour tous les sites du domaine (cookie « encre-apparence ») et pour
tous les appareils (gardé ici, sur le compte). Voir LISEZMOI.md."""

from __future__ import annotations

import time

from flask import jsonify, request

from ...db import get_db
from ...identite import connecte, visiteur
from ...outils import json_err
from .. import Contrat, Section, blueprint

bp = blueprint("apparence", __name__)

# Mêmes valeurs que encre.js (Encre.apparence.CHOIX) : à garder ensemble.
CHOIX = {
    "accent": ("or", "ambre", "corail", "rose", "lavande"),
    "theme": ("auto", "clair", "sombre"),
    "taille": ("normale", "grande", "plus-grande", "tres-grande"),
    "contraste": ("normal", "renforce"),
    "mouvement": ("normal", "reduit"),
}
DEFAUT = {"accent": "lavande", "theme": "auto", "taille": "normale", "contraste": "normal", "mouvement": "normal"}

SCHEMA = """
-- Apparence choisie par chaque personne (Encre), partagée par tous les sites.
CREATE TABLE IF NOT EXISTS apparence (
    email     TEXT PRIMARY KEY,
    accent    TEXT NOT NULL,
    theme     TEXT NOT NULL,
    taille    TEXT NOT NULL DEFAULT 'normale',
    contraste TEXT NOT NULL DEFAULT 'normal',
    mouvement TEXT NOT NULL DEFAULT 'normal',
    t         INTEGER NOT NULL DEFAULT 0      -- moment du choix (ms), le plus récent gagne
);
"""


def migrer(db) -> None:
    colonnes = {c["name"] for c in db.execute("PRAGMA table_info(apparence)")}
    for col in ("taille", "contraste", "mouvement"):
        if col not in colonnes:   # base créée avant Encre 1.5
            db.execute(f"ALTER TABLE apparence ADD COLUMN {col} TEXT NOT NULL DEFAULT '{DEFAUT[col]}'")


def _raccourcis(_v) -> list[dict]:
    return [{"titre": "Apparence", "sous": "Couleur, thème, taille du texte", "icone": "palette",
             "mots": "couleur theme sombre clair texte taille contraste animations", "href": "/parametres#apparence"}]


CONTRAT = Contrat(
    id="apparence", titre="Apparence", commun=True, js=True,
    description="Couleur, thème, taille du texte, contraste et animations, partagés par tous les sites.",
    sections=[Section("apparence", "Apparence", "palette", "compte", "apparence/section.html",
                      sous="Couleur, thème, texte, pour tous les sites", ordre=10,
                      aide="Tout s'enregistre dès que tu changes un réglage, et s'applique à tous tes sites et à tous tes appareils.")],
    raccourcis=_raccourcis, schema=SCHEMA, migrer=migrer,
)


def lire_pour(email: str) -> dict | None:
    """L'apparence gardée sur le compte (None : jamais choisie). Aussi pour les sites (relais, étape 3)."""
    l = get_db().execute("SELECT accent, theme, taille, contraste, mouvement, t FROM apparence WHERE email = ?",
                         (email.lower(),)).fetchone()
    return dict(l) if l else None


def enregistrer_pour(email: str, d: dict) -> str:
    """Garde un choix d'apparence. Rend "" si c'est bon, sinon le message d'erreur."""
    try:
        t = int(d.get("t") or 0)
    except (TypeError, ValueError):
        t = 0
    if t <= 0 or d.get("accent") not in CHOIX["accent"] or d.get("theme") not in CHOIX["theme"]:
        return "Apparence inconnue."
    for cle in ("taille", "contraste", "mouvement"):   # absents : un site encore en Encre 1.4
        if cle in d and d[cle] not in CHOIX[cle]:
            return "Apparence inconnue."
    t = min(t, int(time.time() * 1000) + 60_000)   # pas de choix « dans le futur »
    db = get_db()
    email = email.lower()
    avant = db.execute("SELECT * FROM apparence WHERE email = ?", (email,)).fetchone()
    if avant and avant["t"] >= t:
        return ""   # un choix plus récent est déjà gardé
    p = {k: d.get(k) or (avant[k] if avant else DEFAUT[k]) for k in CHOIX}
    db.execute("""INSERT INTO apparence (email, accent, theme, taille, contraste, mouvement, t)
                  VALUES (:email, :accent, :theme, :taille, :contraste, :mouvement, :t)
                  ON CONFLICT(email) DO UPDATE SET accent = excluded.accent, theme = excluded.theme,
                    taille = excluded.taille, contraste = excluded.contraste, mouvement = excluded.mouvement,
                    t = excluded.t
                  WHERE excluded.t > apparence.t""", {**p, "email": email, "t": t})
    db.commit()
    return ""


@bp.get("/api/apparence")
@connecte
def lire():
    return jsonify({"ok": True, "apparence": lire_pour(visiteur().email)})


@bp.put("/api/apparence")
@connecte
def enregistrer():
    v = visiteur()
    err = enregistrer_pour(v.email, request.get_json(silent=True) or {})
    if not err and v.admin:
        from ..logos import noter_admin
        noter_admin(v.email)        # son accent colore les icônes des applis installées
    return json_err(err, 422) if err else jsonify({"ok": True})
