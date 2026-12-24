"""Quoi de neuf (2.5) : les nouveautés de chaque site et du hub, la plus récente en haut.

Chaque site a son fichier de nouveautés en français simple (charte) ; le hub le relève par le kit
(/api/commun/nouveautes) toutes les 30 minutes, et le sien directement. « Nouveau » = arrivé depuis ta
dernière visite de la page (gardé par personne).
"""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path

from flask import jsonify, render_template, request

from ...db import attente_courte, get_db
from ...identite import admin, visiteur
from ...outils import cfg, tache_unique
from .. import Contrat, Nav, blueprint

bp = blueprint("nouveautes", __name__)
FICHIER_HUB = Path(__file__).resolve().parent.parent.parent / "nouveautes.json"

SCHEMA = """
-- Chaque nouveauté vue une fois (site, version, titre), avec le moment où le hub l'a vue arriver.
CREATE TABLE IF NOT EXISTS nouveautes (
    site_id  INTEGER NOT NULL,
    version  TEXT NOT NULL,
    titre    TEXT NOT NULL,
    date     TEXT NOT NULL DEFAULT '',
    contenu  TEXT NOT NULL DEFAULT '{}',
    arrivee  TEXT NOT NULL DEFAULT (datetime('now')),
    PRIMARY KEY (site_id, version, titre)
);
-- Dernière visite de la page, par personne (pour « nouveau »).
CREATE TABLE IF NOT EXISTS nouveautes_visites (
    email TEXT PRIMARY KEY,
    le    TEXT NOT NULL
);
"""


# Autant que la page en montre : le hub a passé les 50 versions, les premières disparaissaient.
MAX_VERSIONS = 200
MONTREES = 15


def normaliser(n: dict) -> dict | None:
    """Une entrée de nouveautes.json, quel que soit son format (points, ou ajouts + corrections)."""
    if not isinstance(n, dict):
        return None
    def liste(*cles):
        return [str(p)[:300] for k in cles if isinstance(n.get(k), list) for p in n[k]
                if isinstance(p, (str, int, float))][:30]
    return {"version": str(n.get("version") or "")[:40], "date": str(n.get("date") or "")[:10],
            "titre": str(n.get("titre") or "")[:200], "resume": str(n.get("resume") or "")[:600],
            "points": liste("points", "ajouts"), "corrections": liste("corrections")}


def ranger(site_id: int, liste: list) -> int:
    """Garde les nouveautés d'un site ; rend le nombre de nouvelles."""
    db = get_db()
    n = 0
    for brut in (liste or [])[:MAX_VERSIONS]:
        e = normaliser(brut)
        if not e or not (e["version"] or e["titre"]):
            continue
        cur = db.execute("INSERT OR IGNORE INTO nouveautes (site_id, version, titre, date, contenu) VALUES (?, ?, ?, ?, ?)",
                         (site_id, e["version"], e["titre"], e["date"], json.dumps(e, ensure_ascii=False)))
        n += cur.rowcount
    db.commit()
    return n


def relever(_app=None) -> None:
    from ..commun import demander_a_tous
    try:
        ranger(0, json.loads(FICHIER_HUB.read_text(encoding="utf-8")))
    except (OSError, ValueError):
        pass
    ids = [a["site_id"] for a in
           get_db().execute("SELECT site_id FROM agents WHERE connecte = 1 AND revoque = 0 AND site_id != 0")]
    for site_id, d in demander_a_tous(ids, "/api/commun/nouveautes"):
        if isinstance(d.get("nouveautes"), list):
            ranger(site_id, d["nouveautes"])


CONTRAT = Contrat(
    id="nouveautes", titre="Quoi de neuf",
    description="Les nouveautés de tous les sites et du hub, la plus récente en haut.", js=True,
    nav=[Nav("Quoi de neuf", "/panel/nouveautes", "sparkle", "nouveautes", admin=True, ordre=39, zone="outils",
             sous="Tous les sites")],
    raccourcis=lambda v: [{"titre": "Quoi de neuf", "sous": "Tous les sites", "icone": "sparkle",
                           "href": "/panel/nouveautes", "mots": "nouveautes version changements"}] if v.admin else [],
    schema=SCHEMA,
    demarrer=lambda app: tache_unique(app, "nouveautes", 1800, relever),
)


def _num_version(v) -> tuple:
    return tuple(int(x) if x.isdigit() else 0 for x in str(v or "").split("."))


@bp.get("/panel/nouveautes")
@admin
def page():
    db = get_db()
    email = visiteur().email.lower()
    v = db.execute("SELECT le FROM nouveautes_visites WHERE email = ?", (email,)).fetchone()
    derniere = v["le"] if v else ""
    site = request.args.get("site", type=int)
    sql, args = "SELECT * FROM nouveautes", []
    if site is not None:
        sql += " WHERE site_id = ?"
        args.append(site)
    lignes = db.execute(sql + " ORDER BY date DESC, arrivee DESC LIMIT ?", [*args, MAX_VERSIONS]).fetchall()
    infos = {s["id"]: s for s in db.execute("SELECT id, nom, icone, logo FROM sites")}
    from ..logos import logo_hub, logo_site
    logos = {0: logo_hub(), **{i: logo_site(s) for i, s in infos.items()}}
    noms = {0: cfg().NOM_SITE, **{i: s["nom"] for i, s in infos.items()}}
    entrees = [{**json.loads(l["contenu"]), "site_id": l["site_id"], "site": noms.get(l["site_id"], "?"),
                "icone": "shield" if l["site_id"] == 0 else ((infos.get(l["site_id"]) or {"icone": ""})["icone"] or "compass"),
                "logo": logos.get(l["site_id"]),
                "nouveau": bool(derniere) and l["arrivee"] > derniere} for l in lignes]
    # Le plus récent en haut : par jour, puis par version (1.10 après 1.9).
    entrees.sort(key=lambda e: (str(e.get("date") or ""), _num_version(e.get("version"))), reverse=True)
    # Les plus récentes seulement (et tout ce qui est « nouveau ») ; le reste sur demande : 200 versions d'un coup
    # faisaient une page de 22 000 pixels sur le téléphone.
    total = len(entrees)
    if not request.args.get("tout"):
        neuves = max((i + 1 for i, e in enumerate(entrees) if e["nouveau"]), default=0)
        entrees = entrees[:max(MONTREES, neuves)]
    jours: list[tuple[str, list]] = []
    for e in entrees:
        if not jours or jours[-1][0] != (e.get("date") or ""):
            jours.append((e.get("date") or "", []))
        jours[-1][1].append(e)
    sites = [(r["site_id"], noms.get(r["site_id"], "?")) for r in
             db.execute("SELECT DISTINCT site_id FROM nouveautes ORDER BY site_id")]
    with attente_courte(0.2):       # la page n'attend pas la base : au pire, la visite se note la fois suivante
        try:
            db.execute("INSERT INTO nouveautes_visites (email, le) VALUES (?, datetime('now')) "
                       "ON CONFLICT(email) DO UPDATE SET le = excluded.le", (email,))
            db.commit()
        except sqlite3.OperationalError:
            db.rollback()
    return render_template("nouveautes/page.html", entrees=entrees, jours=jours, reste=total - len(entrees), sites=sites, site=site,
                           premiere=not derniere, page="nouveautes")


@bp.post("/api/panel/nouveautes/relever")
@admin
def relever_maintenant():
    relever()
    return jsonify({"ok": True})
