"""Erreurs (2.4) : les dernières erreurs de tous les sites et du hub, sur une seule page.

Toutes les minutes, le hub relève /api/commun/erreurs de chaque site branché (adresse locale + jeton
du site). Une erreur qui se répète est regroupée (nombre, première et dernière fois). Plus de 20 erreurs
en 10 minutes sur un site : alerte site_erreurs_en_boucle par BotPanel (une par heure au plus).
Les erreurs du hub lui-même sont notées ici aussi (site 0).
"""

from __future__ import annotations

import hashlib
import logging
import re
import traceback
from datetime import datetime, timedelta, timezone

from flask import jsonify, render_template, request
from werkzeug.exceptions import HTTPException

from ...db import attente_courte, get_db
from ...identite import admin
from ...outils import json_err, tache_unique
from .. import Contrat, blueprint

log = logging.getLogger(__name__)
bp = blueprint("erreurs", __name__)

BOUCLE_NOMBRE, BOUCLE_MINUTES = 20, 10
GARDEES_JOURS = 90          # une erreur déjà vue, et plus revenue depuis, part au bout de 3 mois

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
CREATE INDEX IF NOT EXISTS erreurs_vues_site ON erreurs_vues (site_id, quand);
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
    from ..commun import demander_a_tous
    db = get_db()
    ids = [a["site_id"] for a in db.execute("SELECT site_id FROM agents WHERE connecte = 1 AND revoque = 0")
           if a["site_id"] != PASSERELLE]
    # Seulement ce qu'on n'a pas déjà (kit 1.5.0) : un site renvoyait toutes ses erreurs, avec leur détail, chaque minute.
    # Un kit plus ancien ignore « depuis » : recevoir() trie comme avant.
    curseurs = {c["site_id"]: c["t"] for c in db.execute("SELECT site_id, t FROM erreurs_curseur")}
    db.execute("DELETE FROM erreurs WHERE vu = 1 AND derniere < datetime('now', ?)", (f"-{GARDEES_JOURS} days",))
    db.commit()
    for site_id, d in demander_a_tous(ids, lambda i: "/api/commun/erreurs"
                                      + (f"?depuis={float(curseurs[i])!r}" if curseurs.get(i) else "")):
        if isinstance(d.get("erreurs"), list):
            recevoir(site_id, d["erreurs"])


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
    detail = traceback.format_exc()
    try:
        get_db().rollback()     # ce que la demande avait commencé à écrire n'est pas gardé à moitié
        with attente_courte(1) as db:       # si l'erreur est « base occupée », ne pas attendre 15 s de plus
            noter(0, f"{type(e).__name__} : {e}", detail, request.path, "")
            db.commit()
    except Exception:  # noqa: BLE001 — noter ne doit jamais aggraver
        pass
    if request.path.startswith("/api/"):
        return json_err("Erreur du hub : elle est notée dans la page Erreurs.", 500)
    return render_template("erreur.html", titre="Oups", icone="alert", classe="warn",
                           texte="Une erreur est arrivée. Elle est notée dans la page Erreurs."), 500


# ------------------------------------------------------------------ page
# Les erreurs courantes dites simplement ; le message d'origine reste dans le détail. Le premier qui correspond gagne.
PHRASES = [(re.compile(m, re.I), p) for m, p in (
    (r"database is locked|SQLITE_BUSY", "La base de données était occupée"),
    (r"database disk image is malformed", "La base de données est abîmée"),
    (r"no such (table|column)", "Il manque quelque chose dans la base de données"),
    (r"UNIQUE constraint|IntegrityError", "Cet élément existe déjà"),
    (r"No space left|ENOSPC|disk is full", "Le disque est plein"),
    (r"Permission denied|EACCES|EPERM|PermissionError", "Le site n'a pas le droit d'ouvrir un fichier"),
    (r"out of memory|MemoryError|ENOMEM", "Il n'y a plus assez de mémoire"),
    (r"EADDRINUSE|Address already in use", "Le site est déjà lancé, son adresse est prise"),
    (r"certificate|\bSSL|\bTLS", "La connexion sécurisée avec un autre service a échoué"),
    (r"ENOTFOUND|EAI_AGAIN|getaddrinfo|Name or service not known|name resolution", "Un autre service est introuvable sur le réseau"),
    (r"timed? ?out|ETIMEDOUT|TimeoutError|AbortError", "Un autre service a mis trop de temps à répondre"),
    (r"ECONNREFUSED|ECONNRESET|Connection ?(refused|reset|error|aborted)|RemoteDisconnected|socket hang up|fetch failed|Max retries",
     "Un autre service ne répond pas"),
    (r"\b429\b|rate.?limit|too many requests", "Un autre service demande d'attendre un peu"),
    (r"\b(401|403)\b|Unauthorized|Forbidden", "Un autre service a refusé l'accès"),
    (r"JSONDecodeError|Unexpected token|in JSON|Expecting value", "Une réponse reçue est illisible"),
    (r"ENOENT|No such file|FileNotFoundError", "Un fichier est introuvable"),
    (r"TemplateNotFound|TemplateSyntaxError|UndefinedError", "Une page n'a pas pu s'afficher"),
    (r"^(Uncaught )?(TypeError|KeyError|AttributeError|NameError|ReferenceError|IndexError|ValueError|RangeError|UnboundLocalError)\b"
     r"|Cannot read propert|is not a function|is not defined", "Un bug dans le code du site"),
)]


def phrase(message: str) -> str:
    """« OperationalError : database is locked » → « La base de données était occupée ». Vide : pas de phrase connue."""
    return next((p for m, p in PHRASES if m.search(message or "")), "")


# Ce qui ressemble à un secret ne part pas dans le message copié (jeton, mot de passe, clé, en-tête d'accès).
SECRET = re.compile(r"""(?ix) ( \b(?:[\w-]*(?:password|passwd|mot_de_passe|secret|token|jeton|api[_-]?key)|(?:[\w-]*[_-])?cle|authorization|cookie|
                        x-passerelle-cle) ["']? \s*[:=]\s* ["']? (?:bearer\s+|basic\s+)? | \bbearer\s+ | ://[^/\s:@]+: )
                        [^\s"'&,;@)}\]]{4,}""")
AVANT_MIN = 30          # « juste avant » : la demi-heure qui précède l'erreur


def _sans_secret(t: str) -> str:
    return SECRET.sub(r"\1***", t)


def _paris(t: str, forme: str = "%d/%m à %H h %M") -> str:
    from ... import _instant
    d = _instant(t)
    return d.strftime(forme) if d else t


def _juste_avant(e, nom: str) -> list[str]:
    """Ce qui s'est passé sur ce site dans la demi-heure avant l'erreur : ordres du panel, pannes, autres erreurs,
    Journal du hub quand il parle de ce site."""
    from ..agents import ACTIONS, LIBELLES
    db, fin = get_db(), e["derniere"]
    debut = (datetime.fromisoformat(fin) - timedelta(minutes=AVANT_MIN)).strftime("%Y-%m-%d %H:%M:%S")
    faits = []
    for o in db.execute("SELECT action, etat, cree_le FROM ordres WHERE site_id = ? AND cree_le BETWEEN ? AND ?", (e["site_id"], debut, fin)):
        if ACTIONS.get(o["action"]):        # les ordres qui touchent au site, pas les relevés
            faits.append((o["cree_le"], LIBELLES[o["action"]] + (" (échec)" if o["etat"] == "echec" else "")))
    for p in db.execute("SELECT debut, detail FROM pannes WHERE site_id = ? AND debut BETWEEN ? AND ?", (e["site_id"], debut, fin)):
        faits.append((p["debut"], f"le site ne répondait plus ({p['detail'] or 'sans détail'})"))
    for x in db.execute("SELECT message, chemin, derniere FROM erreurs WHERE site_id = ? AND id != ? AND derniere BETWEEN ? AND ? "
                        "ORDER BY derniere DESC LIMIT 5", (e["site_id"], e["id"], debut, fin)):
        faits.append((x["derniere"], f"autre erreur : {x['message'][:160]}" + (f" ({x['chemin']})" if x["chemin"] else "")))
    for j in db.execute("SELECT quand, quoi FROM journal WHERE quand BETWEEN ? AND ? ORDER BY id DESC LIMIT 40", (debut, fin)):
        if e["site_id"] == 0 or nom.lower() in j["quoi"].lower():
            faits.append((j["quand"], j["quoi"][:160]))
    return [f"- {_paris(t, '%H h %M')} : {f}" for t, f in sorted(set(faits))[-12:]]


def _texte_claude(e, nom: str) -> str:
    """Le message tout écrit de « Corriger avec Claude » : Noë le colle dans le projet du site."""
    fois = f"Vue {e['nombre']} fois, la première le {_paris(e['premiere'])}, la dernière le {_paris(e['derniere'])} (heure de Paris)." \
        if e["nombre"] > 1 else f"Vue une fois, le {_paris(e['derniere'])} (heure de Paris)."
    avant = _juste_avant(e, nom)
    return _sans_secret(
        f"Corrige cette erreur du site « {nom} »{', version ' + e['version'] if e['version'] else ''}.\n\n"
        f"Erreur : {e['message']}\n"
        + (f"Page ou adresse : {e['chemin']}\n" if e["chemin"] else "") + fois + "\n\n"
        + f"Ce qui s'est passé dans la demi-heure d'avant :\n{chr(10).join(avant) if avant else '- rien de noté par le hub'}\n\n"
        + (f"Détail technique :\n{e['detail'].strip()}\n\n" if e["detail"].strip() else "")
        + "Trouve la vraie cause dans le code avant de corriger, vérifie qu'elle n'existe pas ailleurs, ajoute un test, "
          "monte la version avec une ligne dans « corrections », puis explique-moi en deux phrases simples ce qui n'allait pas.\n")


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
                "phrase": phrase(e["message"]), "claude": _texte_claude(e, noms.get(e["site_id"], "?"))} for e in lignes]
    return render_template("erreurs/page.html", erreurs=erreurs, sites=sites, site=site, toutes=toutes, page="erreurs", rubrique="journal")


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
