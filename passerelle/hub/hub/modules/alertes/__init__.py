"""Alertes (3.3) : chaque notification BotPanel du panel est gardée (date, site, type, message,
envoyée ou non). Une alerte ratée (BotPanel injoignable) est renvoyée plus tard."""

from __future__ import annotations

import json
import re

from flask import render_template, request

from ...botpanel import notifier
from ...db import get_db
from ...identite import admin
from ...outils import cfg, tache_unique
from .. import Contrat, Nav, blueprint

bp = blueprint("alertes", __name__)

# type → phrase affichée. Le nom de la notification BotPanel est le type lui-même
# (sauf panne / rétabli, réglables dans le .env pour les anciennes installations).
TYPES = {
    "site_en_panne": "En panne",
    "site_retabli": "De nouveau en ligne",
    "site_maj_annulee": "Mise à jour annulée",
    "site_maj_reussie": "Mise à jour réussie",
    "agent_deconnecte": "Agent déconnecté",
    "site_erreurs_en_boucle": "Erreurs en boucle",
    "sauvegarde_ratee": "Sauvegarde ratée",
    "disque_presque_plein": "Disque presque plein",
    "console_ouverte": "Console ouverte",
}

SCHEMA = """
CREATE TABLE IF NOT EXISTS alertes (
    id        INTEGER PRIMARY KEY AUTOINCREMENT,
    quand     TEXT NOT NULL DEFAULT (datetime('now')),
    site_id   INTEGER,
    site      TEXT NOT NULL DEFAULT '',
    type      TEXT NOT NULL,
    message   TEXT NOT NULL DEFAULT '',
    variables TEXT NOT NULL DEFAULT '{}',
    envoyee   INTEGER NOT NULL DEFAULT 0,
    essais    INTEGER NOT NULL DEFAULT 1,
    envoyee_le TEXT
);
CREATE INDEX IF NOT EXISTS alertes_quand ON alertes (quand);
"""


RE_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}[ T]\d{2}:\d{2}")


def slug(type_: str) -> str:
    c = cfg()
    return {"site_en_panne": c.BOTPANEL_SLUG_PANNE, "site_retabli": c.BOTPANEL_SLUG_RETABLI}.get(type_, type_)


def alerter(type_: str, site_id: int | None, site: str, message: str, **variables) -> bool:
    """Envoie la notification BotPanel et la garde dans l'historique. Ne lève jamais."""
    variables = {"site": site, "message": message, **variables}
    # Les dates partent lisibles, à l'heure de Paris (« aujourd'hui à 15 h 41 »), jamais en UTC brut ;
    # « depuis » donne aussi « duree » (« 20 min »).
    from ... import duree_fr, heure_fr
    for k, v in list(variables.items()):
        if isinstance(v, str) and RE_DATE.match(v):
            if k == "depuis":
                variables.setdefault("duree", duree_fr(v))
            variables[k] = heure_fr(v)
    if site_id is not None:
        # Pour les boutons de la notification : ouvrir le site, sa fiche dans le panel, et le webhook du panel.
        try:
            from ..agents import site_info
            info = site_info(site_id) or {}
            hub = cfg().HUB_URL.rstrip("/")
            variables.setdefault("site_id", str(site_id))
            variables.setdefault("lien", info.get("lien") or hub)
            variables.setdefault("fiche", f"{hub}/panel/sites/{site_id}")
        except Exception:  # noqa: BLE001
            pass
    db = get_db()
    # Jamais d'appel à BotPanel avec la base verrouillée : on enregistre d'abord (commit), puis on appelle.
    # Avant, l'appel (jusqu'à 8 s) se faisait au milieu d'une écriture : les battements des agents attendaient,
    # échouaient (« database is locked ») et tous les agents passaient « Déconnecté » (17/12/2026).
    cur = db.execute("INSERT INTO alertes (site_id, site, type, message, variables, envoyee) VALUES (?, ?, ?, ?, ?, 0)",
                     (site_id, site, type_, message, json.dumps(variables, ensure_ascii=False)))
    db.execute("DELETE FROM alertes WHERE quand < datetime('now', '-90 days')")
    db.commit()
    ok = False
    try:
        ok = notifier(slug(type_), **variables)
    except Exception:  # noqa: BLE001
        ok = False
    if ok:
        db.execute("UPDATE alertes SET envoyee = 1, envoyee_le = datetime('now') WHERE id = ?", (cur.lastrowid,))
        db.commit()
    return ok


def renvoyer(_app=None) -> int:
    """Renvoie les alertes ratées des dernières 24 h (au plus 20 essais chacune)."""
    db = get_db()
    n = 0
    for a in db.execute("SELECT * FROM alertes WHERE envoyee = 0 AND essais < 20 "
                        "AND quand > datetime('now', '-1 day') ORDER BY id").fetchall():
        try:
            ok = notifier(slug(a["type"]), **json.loads(a["variables"] or "{}"))
        except Exception:  # noqa: BLE001
            ok = False
        db.execute("UPDATE alertes SET essais = essais + 1, envoyee = ?, "
                   "envoyee_le = CASE WHEN ? THEN datetime('now') ELSE envoyee_le END WHERE id = ?",
                   (int(ok), int(ok), a["id"]))
        db.commit()     # à chaque alerte : la base n'est pas tenue pendant l'appel suivant à BotPanel
        n += ok
    return n


CONTRAT = Contrat(
    id="alertes", titre="Alertes",
    description="L'historique des notifications BotPanel du panel, et le renvoi des ratées.",
    raccourcis=lambda v: [{"titre": "Alertes", "sous": "Historique des notifications", "icone": "bell",
                           "href": "/panel/alertes"}] if v.admin else [],
    schema=SCHEMA,
    demarrer=lambda app: tache_unique(app, "alertes", 300, renvoyer),
)


@bp.get("/panel/alertes")
@admin
def page():
    site = request.args.get("site", type=int)
    type_ = request.args.get("type", "")
    sql, args = "SELECT * FROM alertes WHERE 1=1", []
    if site:
        sql += " AND site_id = ?"
        args.append(site)
    if type_ in TYPES:
        sql += " AND type = ?"
        args.append(type_)
    lignes = get_db().execute(sql + " ORDER BY id DESC LIMIT 300", args).fetchall()
    sites = get_db().execute("SELECT DISTINCT site_id, site FROM alertes WHERE site_id IS NOT NULL ORDER BY site").fetchall()
    return render_template("alertes/page.html", lignes=lignes, types=TYPES, sites=sites, site=site, type_=type_,
                           page="alertes", rubrique="journal")
