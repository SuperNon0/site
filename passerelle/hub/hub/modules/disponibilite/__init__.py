"""Disponibilité sur 30 jours (panel 3.2) : chaque relevé de la surveillance est gardé.

Mesures brutes 2 jours, puis regroupées par heure ; tout est effacé après 30 jours.
Les minutes en maintenance ne comptent pas dans le pourcentage."""

from __future__ import annotations

import time
from datetime import date, datetime, timedelta
from statistics import median

from flask import jsonify, request

from ...db import get_db
from ...identite import admin
from ...outils import cfg, json_err, tache_unique
from .. import Contrat, blueprint

bp = blueprint("disponibilite", __name__)

SCHEMA = """
CREATE TABLE IF NOT EXISTS mesures (
    site_id     INTEGER NOT NULL,
    quand       TEXT NOT NULL DEFAULT (datetime('now')),
    n           INTEGER NOT NULL DEFAULT 1,     -- nombre de relevés (1, ou plus après regroupement)
    ok_n        INTEGER NOT NULL DEFAULT 0,     -- relevés réussis
    ms_total    INTEGER NOT NULL DEFAULT 0,     -- somme des temps de réponse des relevés réussis
    maintenance INTEGER NOT NULL DEFAULT 0,
    heure       INTEGER NOT NULL DEFAULT 0      -- 1 = ligne regroupée par heure
);
CREATE INDEX IF NOT EXISTS mesures_site ON mesures (site_id, quand);
CREATE TABLE IF NOT EXISTS pannes (
    id      INTEGER PRIMARY KEY AUTOINCREMENT,
    site_id INTEGER NOT NULL,
    debut   TEXT NOT NULL DEFAULT (datetime('now')),
    fin     TEXT,
    detail  TEXT NOT NULL DEFAULT ''
);
CREATE INDEX IF NOT EXISTS pannes_site ON pannes (site_id, debut);
"""


def noter(site_id: int, ok: bool, ms: int, maintenance: bool = False, quand: str | None = None) -> None:
    get_db().execute("INSERT INTO mesures (site_id, quand, ok_n, ms_total, maintenance) "
                     "VALUES (?, COALESCE(?, datetime('now')), ?, ?, ?)",
                     (site_id, quand, int(ok), int(ms) if ok else 0, int(maintenance)))


def debut_panne(site_id: int, detail: str, quand: str | None = None) -> None:
    db = get_db()
    if not db.execute("SELECT 1 FROM pannes WHERE site_id = ? AND fin IS NULL", (site_id,)).fetchone():
        db.execute("INSERT INTO pannes (site_id, debut, detail) VALUES (?, COALESCE(?, datetime('now')), ?)",
                   (site_id, quand, detail[:300]))


def fin_panne(site_id: int, quand: str | None = None) -> None:
    get_db().execute("UPDATE pannes SET fin = COALESCE(?, datetime('now')) WHERE site_id = ? AND fin IS NULL",
                     (quand, site_id))


def compacter(_app=None) -> None:
    """Regroupe par heure les mesures de plus de 2 jours, efface ce qui a plus de 30 jours."""
    db = get_db()
    db.execute("""INSERT INTO mesures (site_id, quand, n, ok_n, ms_total, maintenance, heure)
                  SELECT site_id, strftime('%Y-%m-%d %H:00:00', quand), SUM(n), SUM(ok_n), SUM(ms_total), maintenance, 1
                  FROM mesures WHERE heure = 0 AND quand < datetime('now', '-2 days')
                  GROUP BY site_id, strftime('%Y-%m-%d %H', quand), maintenance""")
    db.execute("DELETE FROM mesures WHERE heure = 0 AND quand < datetime('now', '-2 days')")
    db.execute("DELETE FROM mesures WHERE quand < datetime('now', '-30 days')")
    db.execute("DELETE FROM pannes WHERE fin IS NOT NULL AND fin < datetime('now', '-30 days')")
    db.commit()


def _pct(site_id: int, depuis: str) -> float | None:
    r = get_db().execute("SELECT SUM(n) AS n, SUM(ok_n) AS ok FROM mesures WHERE site_id = ? AND maintenance = 0 "
                         "AND quand >= datetime('now', ?)", (site_id, depuis)).fetchone()
    return round(100 * r["ok"] / r["n"], 2) if r and r["n"] else None


def stats(site_id: int) -> dict:
    """Pourcentages 24 h / 7 j / 30 j, temps moyen (24 h), pannes et barres par jour (30 jours)."""
    db = get_db()
    r = db.execute("SELECT SUM(ms_total) AS ms, SUM(ok_n) AS ok FROM mesures WHERE site_id = ? "
                   "AND quand >= datetime('now', '-1 day')", (site_id,)).fetchone()
    jours = {j["jour"]: j for j in db.execute(
        "SELECT date(quand, 'localtime') AS jour, SUM(n) AS n, SUM(ok_n) AS ok FROM mesures WHERE site_id = ? "
        "AND maintenance = 0 AND quand >= datetime('now', '-30 days') GROUP BY jour", (site_id,))}
    aujourdhui = date.today()
    barres = []
    for i in range(29, -1, -1):
        j = (aujourdhui - timedelta(days=i)).isoformat()
        l = jours.get(j)
        barres.append({"jour": j, "pct": round(100 * l["ok"] / l["n"], 2) if l and l["n"] else None})
    pannes = [dict(p) for p in db.execute(
        "SELECT debut, fin, detail, CAST((julianday(COALESCE(fin, datetime('now'))) - julianday(debut)) * 1440 AS INTEGER) "
        "AS minutes FROM pannes WHERE site_id = ? AND debut >= datetime('now', '-30 days') ORDER BY debut DESC LIMIT 50",
        (site_id,))]
    return {"24h": _pct(site_id, "-1 day"), "7j": _pct(site_id, "-7 days"), "30j": _pct(site_id, "-30 days"),
            "ms": round(r["ms"] / r["ok"]) if r and r["ok"] else None, "pannes": pannes, "barres": barres}


# ------------------------------------------------------------------ temps de réponse (24/12/2026)
PERIODES = {"24h": ("-1 day", 600), "30j": ("-30 days", 7200)}      # depuis quand, taille d'un point (secondes)
LENT_FENETRE_MIN, LENT_MESURES_MIN = 10, 6
LENT_ECART_MS = 300         # 3 fois plus lent que 8 ms, ça ne se voit pas : il faut aussi un vrai écart
HABITUEL_HEURES_MIN = 24    # pas d'« habitude » avant une journée de mesures
_HABITUEL: dict[tuple, tuple[float, int | None]] = {}       # calculé une fois par heure et par site


def reponse(site_id: int, periode: str) -> list[list]:
    """La courbe du temps de réponse : [[instant, ms ou None], …], un point toutes les 10 min (24 h) ou 2 h (30 jours).
    None = aucune réponse à ce moment (panne, hub arrêté) : la courbe s'interrompt."""
    depuis, pas = PERIODES[periode]
    lignes = {r["t"]: r["ms"] for r in get_db().execute(
        "SELECT CAST(strftime('%s', quand) AS INTEGER) / ? AS t, SUM(ms_total) * 1.0 / NULLIF(SUM(ok_n), 0) AS ms "
        "FROM mesures WHERE site_id = ? AND quand >= datetime('now', ?) GROUP BY t ORDER BY t", (pas, site_id, depuis))}
    if not lignes:
        return []
    return [[t * pas, round(lignes[t]) if lignes.get(t) is not None else None] for t in range(min(lignes), max(lignes) + 1)]


def habituel(site_id: int) -> int | None:
    """Le temps de réponse habituel : la médiane des heures des 7 derniers jours (une mauvaise heure n'y change rien).
    None tant qu'il n'y a pas une journée de mesures."""
    cle = (cfg().DATA_DIR, site_id)
    quand, valeur = _HABITUEL.get(cle, (0.0, None))
    if quand and time.monotonic() - quand < 3600:
        return valeur
    heures = [r["ms"] for r in get_db().execute(
        "SELECT SUM(ms_total) * 1.0 / SUM(ok_n) AS ms FROM mesures WHERE site_id = ? AND maintenance = 0 AND ok_n > 0 "
        "AND quand >= datetime('now', '-7 days') AND quand < datetime('now', '-1 hour') "
        "GROUP BY strftime('%Y-%m-%d %H', quand)", (site_id,))]
    valeur = round(median(heures)) if len(heures) >= HABITUEL_HEURES_MIN else None
    _HABITUEL[cle] = (time.monotonic(), valeur)
    return valeur


def lenteur(site_id: int, facteur: int, deja: bool = False) -> tuple[bool, int | None, int | None]:
    """(lent ?, temps actuel, temps habituel). Le temps actuel est la médiane des 10 dernières minutes : une seule réponse
    lente ne compte pas. « deja » : pour ne plus être lent, il faut être vraiment revenu à la normale (1,5 fois)."""
    base = habituel(site_id)
    recents = [r["ms_total"] for r in get_db().execute(
        "SELECT ms_total FROM mesures WHERE site_id = ? AND heure = 0 AND ok_n = 1 AND maintenance = 0 "
        "AND quand >= datetime('now', ?)", (site_id, f"-{LENT_FENETRE_MIN} minutes"))]
    if base is None or len(recents) < LENT_MESURES_MIN:
        return False, None, base
    actuel = round(median(recents))
    if deja:
        return actuel > max(1.5 * base, base + LENT_ECART_MS / 2), actuel, base
    return actuel >= facteur * base and actuel >= base + LENT_ECART_MS, actuel, base


def dernier_ms(site_id: int) -> int | None:
    r = get_db().execute("SELECT ms_total FROM mesures WHERE site_id = ? AND heure = 0 AND ok_n = 1 "
                         "ORDER BY quand DESC LIMIT 1", (site_id,)).fetchone()
    return r["ms_total"] if r else None


def svg(barres: list[dict]) -> str:
    """30 barres (une par jour) : lavande = en ligne, corail = part en panne, trait gris = pas de mesure."""
    L, H, pas = 300, 48, 10
    morceaux = [f'<svg class="dispo-svg" viewBox="0 0 {L} {H}" preserveAspectRatio="none" role="img" aria-label="Disponibilité sur 30 jours">']
    for i, b in enumerate(barres):
        x = i * pas + 1
        j = datetime.fromisoformat(b["jour"]).strftime("%d/%m")
        if b["pct"] is None:
            morceaux.append(f'<rect x="{x}" y="{H - 3}" width="{pas - 2}" height="3" rx="1.5" class="d-vide">'
                            f'<title>{j} : pas de mesure</title></rect>')
            continue
        panne = 0 if b["pct"] >= 100 else max(3, round(H * (100 - b["pct"]) / 100))
        texte = f"{j} : {b['pct']:.2f} %".replace(".", ",")
        morceaux.append(f'<g><title>{texte}</title>'
                        f'<rect x="{x}" y="{panne}" width="{pas - 2}" height="{H - panne}" rx="2" class="d-ok"/>'
                        + (f'<rect x="{x}" y="0" width="{pas - 2}" height="{panne}" rx="2" class="d-panne"/>' if panne else "")
                        + "</g>")
    morceaux.append("</svg>")
    return "".join(morceaux)


CONTRAT = Contrat(
    id="disponibilite", titre="Disponibilité",
    description="Disponibilité des sites sur 30 jours, temps de réponse et pannes.",
    schema=SCHEMA,
    demarrer=lambda app: tache_unique(app, "disponibilite", 3600, compacter),
)


@bp.get("/api/panel/sites/<int:site_id>/reponse")
@admin
def api_reponse(site_id):
    periode = request.args.get("p", "24h")
    if periode not in PERIODES:
        return json_err("Période inconnue.", 422)
    return jsonify({"ok": True, "points": reponse(site_id, periode), "habituel": habituel(site_id)})
