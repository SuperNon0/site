"""Alertes (3.3) : chaque notification BotPanel du panel est gardée (date, site, type, message,
envoyée ou non). Une alerte ratée (BotPanel injoignable) est renvoyée plus tard."""

from __future__ import annotations

import json
import logging
import os
import re
import threading
from datetime import datetime

from flask import current_app, jsonify, render_template, request

from ...botpanel import notifier, slugs_existants
from ...db import get_db, journaliser
from ...identite import admin
from ...outils import cfg, json_err, qui, tache_unique
from .. import Contrat, Section, blueprint
from . import seuils

bp = blueprint("alertes", __name__)
log = logging.getLogger(__name__)

# Pourquoi une alerte n'est pas partie (colonne « raison », affichée telle quelle).
A_CREER = "À créer dans BotPanel"
INJOIGNABLE = "BotPanel n'a pas répondu"
PERIMEE = "Plus d'actualité"
RETENUE = "Attend le matin"

# type → phrase affichée. Le nom de la notification BotPanel est le type lui-même
# (sauf panne / rétabli, réglables dans le .env pour les anciennes installations).
TYPES = {
    "site_en_panne": "En panne",
    "site_retabli": "De nouveau en ligne",
    "site_maj_annulee": "Mise à jour annulée",
    "site_maj_reussie": "Mise à jour réussie",
    "agent_deconnecte": "Agent déconnecté",
    "site_erreurs_en_boucle": "Erreurs en boucle",
    "disque_urgence": "Disque à regarder tout de suite",
    "disque_presque_plein": "Disque presque plein",
    "disque_fatigue": "Disque qui fatigue",
    "site_lent": "Site lent",
    "console_ouverte": "Console ouverte",
    "demande_acces": "Demande d'accès",
    "passerelle_en_panne": "Passerelle en panne",
}
ANCIENS = {"sauvegarde_ratee": "Sauvegarde ratée"}     # n'existe plus (17/12/2026), encore dans l'historique 90 jours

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
    envoyee_le TEXT,
    raison    TEXT NOT NULL DEFAULT ''          -- pas partie : pourquoi
);
CREATE INDEX IF NOT EXISTS alertes_quand ON alertes (quand);
"""


def migrer(db) -> None:
    if "raison" not in {r[1] for r in db.execute("PRAGMA table_info(alertes)")}:
        db.execute("ALTER TABLE alertes ADD COLUMN raison TEXT NOT NULL DEFAULT ''")


RE_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}[ T]\d{2}:\d{2}")


def slug(type_: str) -> str:
    c = cfg()
    return {"site_en_panne": c.BOTPANEL_SLUG_PANNE, "site_retabli": c.BOTPANEL_SLUG_RETABLI,
            "demande_acces": c.BOTPANEL_SLUG_DEMANDE}.get(type_, type_)


def alerter(type_: str, site_id: int | None, site: str, message: str, /, **variables) -> bool:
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
            variables.setdefault("adresse", info.get("cible") or "")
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
    if os.environ.get("HUB_TACHES", "1") == "0":      # tests : tout de suite, sans fil à part
        return _envoyer(cur.lastrowid)
    # Dans un fil à part : une page ou le battement d'un agent n'attend jamais BotPanel (jusqu'à 8 s).
    app, ident = current_app._get_current_object(), cur.lastrowid

    def fil():
        try:
            with app.app_context():
                _envoyer(ident)
        except Exception:  # noqa: BLE001 : l'alerte est gardée, elle sera renvoyée
            log.exception("Alerte %s", type_)
    threading.Thread(target=fil, name="alerte", daemon=True).start()
    return True


def _envoyer(ident: int, essai: int = 0) -> bool:
    """Envoie une alerte gardée et note le résultat (« raison » : pourquoi elle n'est pas partie)."""
    db = get_db()
    a = db.execute("SELECT * FROM alertes WHERE id = ?", (ident,)).fetchone()
    if seuils.silence(a["type"]):       # « Silence la nuit » : renvoyer() la fera partir le matin
        db.execute("UPDATE alertes SET raison = ? WHERE id = ?", (RETENUE, ident))
        db.commit()
        return False
    nom, ok, raison = slug(a["type"]), False, ""
    try:
        existants, _ = slugs_existants()
        if existants is not None and nom not in existants:
            existants, _ = slugs_existants(frais=True)       # Noë vient peut-être de la créer
        if existants is not None and nom not in existants:
            raison = A_CREER      # inutile d'appeler : BotPanel ne la connaît pas
        else:
            ok = notifier(nom, **json.loads(a["variables"] or "{}"))
    except Exception:  # noqa: BLE001
        log.exception("Alerte %s", nom)
    db.execute("UPDATE alertes SET essais = essais + ?, envoyee = ?, raison = ?, "
               "envoyee_le = CASE WHEN ? THEN datetime('now') ELSE envoyee_le END WHERE id = ?",
               (essai, int(ok), "" if ok else raison or INJOIGNABLE, int(ok), ident))
    db.commit()     # à chaque alerte : la base n'est pas tenue pendant l'appel suivant à BotPanel
    return ok


def renvoyer(_app=None) -> int:
    """Renvoie les alertes ratées des dernières 24 h. Une panne déjà finie n'est plus renvoyée : « De nouveau en
    ligne » dit déjà combien de temps elle a duré."""
    db = get_db()
    db.execute("UPDATE alertes SET raison = ? WHERE envoyee = 0 AND type = 'site_en_panne' AND EXISTS "
               "(SELECT 1 FROM alertes r WHERE r.type = 'site_retabli' AND r.site_id = alertes.site_id AND r.id > alertes.id)",
               (PERIMEE,))
    # Retenue pendant la nuit et déjà réglée le matin : inutile d'en parler, elle reste dans le Journal.
    db.execute("UPDATE alertes SET raison = ? WHERE envoyee = 0 AND raison = ? AND ("
               "(type = 'site_lent' AND EXISTS (SELECT 1 FROM surveillance s WHERE s.site_id = alertes.site_id AND s.lent_depuis = '')) "
               "OR (type = 'agent_deconnecte' AND EXISTS (SELECT 1 FROM agents g WHERE g.site_id = alertes.site_id AND g.connecte = 1)))",
               (PERIMEE, RETENUE))
    db.commit()
    # Moins d'une minute : le premier envoi est peut-être encore en cours (jamais deux fois la même alerte).
    return sum(_envoyer(a["id"], essai=1) for a in db.execute(
        "SELECT id FROM alertes WHERE envoyee = 0 AND raison != ? AND quand > datetime('now', '-1 day') "
        "AND quand < datetime('now', '-1 minute') ORDER BY id", (PERIMEE,)).fetchall())


def panne_passerelle(debut: datetime, fin: datetime) -> bool:
    """La Passerelle est tombée, BotPanel l'a vu et a prévenu lui-même : on range la panne avec les autres alertes.
    Rend False si elle y est déjà (BotPanel peut répéter son message)."""
    from ... import duree_fr
    db, quand = get_db(), debut.strftime("%Y-%m-%d %H:%M:%S")
    if db.execute("SELECT 1 FROM alertes WHERE type = 'passerelle_en_panne' AND quand = ?", (quand,)).fetchone():
        return False
    db.execute("INSERT INTO alertes (quand, site_id, site, type, message, envoyee, envoyee_le) VALUES (?, 0, ?, "
               "'passerelle_en_panne', ?, 1, datetime('now'))",
               (quand, cfg().NOM_SITE, f"Injoignable pendant {duree_fr(debut.isoformat(), fin)} (vu par BotPanel)."))
    db.commit()
    return True


def _sous() -> str:
    r = seuils.lire()
    return f"Silence de {r['nuit_de']} h à {r['nuit_a']} h" if r["nuit"] == "oui" else "Quand me prévenir"


CONTRAT = Contrat(
    id="alertes", titre="Alertes",
    description="L'historique des notifications BotPanel du panel, le renvoi des ratées, et « Mes alertes ».", js=True,
    sections=[Section("alertes", "Mes alertes", "filter", "administration", "alertes/seuils.html",
                      sous=lambda v: _sous(), ordre=11, admin=True, contexte=lambda: {"r": seuils.lire()},
                      aide="À partir de quand tu es prévenu. Tout s'enregistre dès que tu changes un réglage.")],
    raccourcis=lambda v: [{"titre": "Alertes", "sous": "Historique des notifications", "icone": "bell",
                           "href": "/panel/alertes"},
                          {"titre": "Mes alertes", "sous": "Quand me prévenir", "icone": "filter", "href": "/parametres#alertes",
                           "mots": "seuil silence nuit disque panne lent notification"}] if v.admin else [],
    schema=SCHEMA, migrer=migrer,
    demarrer=lambda app: tache_unique(app, "alertes", 300, renvoyer),
)


@bp.get("/panel/alertes")
@admin
def page():
    site = request.args.get("site", type=int)
    type_ = request.args.get("type", "")
    sql, args = "SELECT * FROM alertes WHERE 1=1", []
    if site is not None:
        sql += " AND site_id = ?"
        args.append(site)
    if type_ in TYPES:
        sql += " AND type = ?"
        args.append(type_)
    lignes = get_db().execute(sql + " ORDER BY id DESC LIMIT 300", args).fetchall()
    sites = get_db().execute("SELECT site_id, MAX(site) AS site FROM alertes WHERE site_id IS NOT NULL GROUP BY site_id ORDER BY site").fetchall()
    return render_template("alertes/page.html", lignes=lignes, types=TYPES, noms={**ANCIENS, **TYPES}, sites=[(s["site_id"], s["site"]) for s in sites], site=site, type_=type_, retenue=RETENUE,
                           page="alertes", rubrique="journal")


@bp.put("/api/alertes/seuils")
@admin
def api_seuils():
    d = request.get_json(silent=True)
    err = seuils.ecrire(d if isinstance(d, dict) else {})
    if err:
        return json_err(err, 422)
    journaliser(qui(), "Mes alertes : réglages changés")
    return jsonify({"ok": True, "reglages": seuils.lire()})
