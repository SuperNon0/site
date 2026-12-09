"""Erreurs (2.4) : les dernières erreurs de tous les sites et du hub, sur une seule page.

Toutes les minutes, le hub relève /api/commun/erreurs de chaque site branché (adresse locale + jeton
du site). Une erreur qui se répète est regroupée (nombre, première et dernière fois). Plus de 20 erreurs
en 10 minutes sur un site : alerte site_erreurs_en_boucle par BotPanel (une par heure au plus).
Les erreurs du hub lui-même sont notées ici aussi (site 0).
"""

from __future__ import annotations

import hashlib
import json
import logging
import re
import traceback
from datetime import datetime, timedelta, timezone

from flask import jsonify, render_template, request
from werkzeug.exceptions import HTTPException

from ...db import get_db
from ...identite import admin
from ...outils import json_err, tache_unique
from .. import Contrat, Nav, blueprint

log = logging.getLogger(__name__)
bp = blueprint("erreurs", __name__)

BOUCLE_NOMBRE, BOUCLE_MINUTES = 20, 10

SCHEMA = """
-- Erreurs regroupées : une ligne par erreur différente d'un site (même message, même adresse).
CREATE TABLE IF NOT EXISTS erreurs (
    id        INTEGER PRIMARY KEY AUTOINCREMENT,
    site_id   INTEGER NOT NULL,
    cle       TEXT NOT NULL,                 -- empreinte (site, message sans nombres, adresse)
    message   TEXT NOT NULL,
    detail    TEXT NOT NULL DEFAULT '',
    chemin    TEXT NOT NULL DEFAULT '',
    version   TEXT NOT NULL DEFAULT '',
    nombre    INTEGER NOT NULL DEFAULT 1,
    premiere  TEXT NOT NULL,
    derniere  TEXT NOT NULL,
    vu        INTEGER NOT NULL DEFAULT 0,
    UNIQUE (site_id, cle)
);
-- Chaque occurrence (pour « en boucle »), gardée 1 jour.
CREATE TABLE IF NOT EXISTS erreurs_vues (
    site_id INTEGER NOT NULL,
    quand   TEXT NOT NULL
);
-- Jusqu'où on a lu les erreurs de chaque site (moment de la dernière erreur reçue).
CREATE TABLE IF NOT EXISTS erreurs_curseur (
    site_id    INTEGER PRIMARY KEY,
    t          REAL NOT NULL DEFAULT 0,
    alerte_le  TEXT
);
"""


def _cle(site_id: int, message: str, chemin: str) -> str:
    # « id 123 introuvable » et « id 456 introuvable » : la même erreur.
    sans_nombres = re.sub(r"\d+", "#", message)[:300]
    return hashlib.sha256(f"{site_id}|{sans_nombres}|{chemin}".encode()).hexdigest()[:24]


def _iso(t: float) -> str:
    return datetime.fromtimestamp(t, timezone.utc).strftime("%Y-%m-%d %H:%M:%S")


def noter(site_id: int, message: str, detail: str = "", chemin: str = "", version: str = "",
          t: float | None = None) -> None:
    """Garde une erreur (regroupée avec les mêmes)."""
    t = t or datetime.now(timezone.utc).timestamp()
    quand = _iso(t)
    db = get_db()
    db.execute("""INSERT INTO erreurs (site_id, cle, message, detail, chemin, version, premiere, derniere)
                  VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                  ON CONFLICT(site_id, cle) DO UPDATE SET nombre = nombre + 1, derniere = excluded.derniere,
                    detail = excluded.detail, version = excluded.version, vu = 0""",
               (site_id, _cle(site_id, message, chemin), message[:500], detail[-4000:], chemin[:200],
                version[:40], quand, quand))
    db.execute("INSERT INTO erreurs_vues (site_id, quand) VALUES (?, ?)", (site_id, quand))


def _en_boucle(site_id: int) -> None:
    db = get_db()
    n = db.execute("SELECT COUNT(*) FROM erreurs_vues WHERE site_id = ? AND quand > datetime('now', ?)",
                   (site_id, f"-{BOUCLE_MINUTES} minutes")).fetchone()[0]
    if n <= BOUCLE_NOMBRE:
        return
    c = db.execute("SELECT alerte_le FROM erreurs_curseur WHERE site_id = ?", (site_id,)).fetchone()
    if c and c["alerte_le"] and c["alerte_le"] > (datetime.now(timezone.utc) - timedelta(hours=1)).strftime("%Y-%m-%d %H:%M:%S"):
        return
    db.execute("INSERT INTO erreurs_curseur (site_id, alerte_le) VALUES (?, datetime('now')) "
               "ON CONFLICT(site_id) DO UPDATE SET alerte_le = datetime('now')", (site_id,))
    db.commit()
    from ..agents import _alerter
    _alerter("site_erreurs_en_boucle", site_id, f"{n} erreurs en {BOUCLE_MINUTES} minutes", nombre=str(n))


def recevoir(site_id: int, liste: list) -> int:
    """Garde les erreurs d'un site plus récentes que le curseur. Rend le nombre de nouvelles."""
    db = get_db()
    c = db.execute("SELECT t FROM erreurs_curseur WHERE site_id = ?", (site_id,)).fetchone()
    curseur = c["t"] if c else 0.0
    nouvelles = sorted((e for e in liste if isinstance(e, dict) and isinstance(e.get("t"), (int, float))
                        and e["t"] > curseur), key=lambda e: e["t"])
    for e in nouvelles[-200:]:
        noter(site_id, str(e.get("message") or "?"), str(e.get("detail") or ""), str(e.get("chemin") or ""),
              str(e.get("version") or ""), float(e["t"]))
    if nouvelles:
        db.execute("INSERT INTO erreurs_curseur (site_id, t) VALUES (?, ?) "
                   "ON CONFLICT(site_id) DO UPDATE SET t = excluded.t", (site_id, nouvelles[-1]["t"]))
    db.execute("DELETE FROM erreurs_vues WHERE quand < datetime('now', '-1 day')")
    db.commit()
    if nouvelles:
        _en_boucle(site_id)
    return len(nouvelles)


def relever(_app=None) -> None:
    """Toutes les minutes : les erreurs de chaque site branché et connecté."""
    from ..agents import PASSERELLE
    from ..commun import appeler_site
    db = get_db()
    for a in db.execute("SELECT site_id FROM agents WHERE connecte = 1 AND revoque = 0").fetchall():
        if a["site_id"] == PASSERELLE:
            continue
        try:
            code, d = appeler_site(a["site_id"], "GET", "/api/commun/erreurs", delai=5)
        except RuntimeError:
            continue
        if code == 200 and isinstance(d.get("erreurs"), list):
            recevoir(a["site_id"], d["erreurs"])


def _nom_sites() -> dict[int, str]:
    from ...outils import cfg
    noms = {0: cfg().NOM_SITE}
    for s in get_db().execute("SELECT id, nom FROM sites"):
        noms[s["id"]] = s["nom"]
    return noms


def _pastille() -> int:
    return get_db().execute("SELECT COUNT(*) FROM erreurs WHERE vu = 0").fetchone()[0]


CONTRAT = Contrat(
    id="erreurs", titre="Erreurs", js=True,
    description="Les dernières erreurs de tous les sites et du hub, regroupées.",
    nav=[Nav("Erreurs", "/panel/erreurs", "alert", "erreurs", admin=True, ordre=38, zone="outils",
             sous="Tous les sites")],
    raccourcis=lambda v: [{"titre": "Erreurs", "sous": "Tous les sites", "icone": "alert", "href": "/panel/erreurs",
                           "mots": "bug plantage journal"}] if v.admin else [],
    schema=SCHEMA,
    demarrer=lambda app: tache_unique(app, "erreurs", 60, relever),
)


# ------------------------------------------------------------------ erreurs du hub lui-même
@bp.app_errorhandler(Exception)
def erreur_du_hub(e):
    if isinstance(e, HTTPException):
        return e
    log.exception("Erreur du hub")
    try:
        noter(0, f"{type(e).__name__} : {e}", traceback.format_exc(), request.path,
              "")
        get_db().commit()
    except Exception:  # noqa: BLE001 — noter ne doit jamais aggraver
        pass
    if request.path.startswith("/api/"):
        return json_err("Erreur du hub : elle est notée dans la page Erreurs.", 500)
    return render_template("erreur.html", titre="Oups", icone="alert", classe="warn",
                           texte="Une erreur est arrivée. Elle est notée dans la page Erreurs."), 500


# ------------------------------------------------------------------ page
def _texte_claude(e, nom: str) -> str:
    return (f"Erreur sur le site « {nom} » (version {e['version'] or '?'})\n"
            f"Adresse : {e['chemin'] or '?'}\n"
            f"Vue {e['nombre']} fois, la première le {e['premiere']} UTC, la dernière le {e['derniere']} UTC.\n"
            f"Message : {e['message']}\n\nDétail :\n{e['detail'] or '(aucun)'}\n")


@bp.get("/panel/erreurs")
@admin
def page():
    site = request.args.get("site", type=int)
    toutes = request.args.get("toutes") == "1"
    sql, args = "SELECT * FROM erreurs WHERE 1=1", []
    if site is not None:
        sql += " AND site_id = ?"
        args.append(site)
    if not toutes:
        sql += " AND vu = 0"
    lignes = get_db().execute(sql + " ORDER BY derniere DESC LIMIT 200", args).fetchall()
    noms = _nom_sites()
    sites = [(r["site_id"], noms.get(r["site_id"], f"site {r['site_id']}"))
             for r in get_db().execute("SELECT DISTINCT site_id FROM erreurs ORDER BY site_id")]
    erreurs = [{**dict(e), "site": noms.get(e["site_id"], f"site {e['site_id']}"),
                "claude": _texte_claude(e, noms.get(e["site_id"], "?"))} for e in lignes]
    return render_template("erreurs/page.html", erreurs=erreurs, sites=sites, site=site, toutes=toutes, page="erreurs")


@bp.post("/api/panel/erreurs/vu")
@admin
def marquer_vu():
    d = request.get_json(silent=True) or {}
    db = get_db()
    if d.get("tout"):
        if isinstance(d.get("site"), int):
            db.execute("UPDATE erreurs SET vu = 1 WHERE site_id = ?", (d["site"],))
        else:
            db.execute("UPDATE erreurs SET vu = 1")
    elif isinstance(d.get("id"), int):
        db.execute("UPDATE erreurs SET vu = 1 WHERE id = ?", (d["id"],))
    else:
        return json_err("Rien à marquer.", 422)
    db.commit()
    return jsonify({"ok": True, "reste": _pastille()})


@bp.post("/api/panel/erreurs/relever")
@admin
def relever_maintenant():
    relever()
    return jsonify({"ok": True, "reste": _pastille()})


def json_dumps(x) -> str:  # pour le gabarit
    return json.dumps(x, ensure_ascii=False)
