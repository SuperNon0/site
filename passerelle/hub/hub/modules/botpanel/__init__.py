"""Module à la carte « BotPanel » (modules qui se parlent, brique 3) : les notifications et les actions
que chaque site déclare avec son kit (kit.notification, kit.action).

Le hub est le seul à parler à BotPanel : aucun site n'a d'adresse ni de secret BotPanel.
  - envoyer   : le site → POST /api/site/v1/botpanel/notifier (jeton du site) → BotPanel /api/notify.
                Le slug doit commencer par le préfixe du site (« essai_ ») : un site ne parle que pour lui.
                BotPanel arrêté : la notification attend ici et repart toute seule, dans l'ordre (24 h au plus).
  - existe    : GET /api/site/v1/botpanel/existe → les slugs du site qui existent déjà dans BotPanel.
  - créer     : jamais par le hub (décision de Noë) : Noë crée chaque notification lui-même dans BotPanel, avec
                le nom, le message et les variables montrés dans la bulle « ? ».
  - actions   : un bouton ou une commande BotPanel → POST /api/botpanel/action/<site>/<action> (signé HMAC,
                même secret que Accepter / Refuser) → le hub vérifie, puis appelle le site avec son jeton.
La fiche d'un site (Paramètres → BotPanel) est dessinée par l'interface commune, ici comme sur le site.
"""

from __future__ import annotations

import collections
import json
import re
import threading
import time
from datetime import datetime, timedelta, timezone

from flask import jsonify, request

from ...botpanel import ENVOYEE, INJOIGNABLE, envoyer, notifier, signature_valide, slugs_existants
from ...db import get_db, journaliser
from ...identite import admin
from ...outils import cfg, json_err, qui, tache_unique
from .. import Contrat, blueprint

bp = blueprint("botpanel", __name__)

SCHEMA = """
-- Notifications des sites que BotPanel n'a pas pu recevoir (arrêté, en mise à jour) : renvoyées chaque minute.
CREATE TABLE IF NOT EXISTS botpanel_attente (
    id        INTEGER PRIMARY KEY AUTOINCREMENT,
    site_id   INTEGER NOT NULL,
    slug      TEXT NOT NULL,
    variables TEXT NOT NULL DEFAULT '{}',
    quand     TEXT NOT NULL DEFAULT (datetime('now'))
);
-- Clés des notifications déjà reçues (kit 1.5.0) : un site qui n'a pas eu la réponse renvoie la même, elle ne part qu'une fois.
CREATE TABLE IF NOT EXISTS botpanel_recues (
    site_id INTEGER NOT NULL,
    cle     TEXT NOT NULL,
    quand   TEXT NOT NULL DEFAULT (datetime('now')),
    PRIMARY KEY (site_id, cle)
);
"""
ATTENTE_MAX = 200                    # par site : au-delà, les plus anciennes partent
ATTENTE_HEURES = 24                  # plus vieille, une notification n'apprend plus rien (comme les alertes du hub)

RE_NOM = re.compile(r"^[a-z][a-z0-9_]{0,40}$")
PAR_MINUTE = 30                      # au plus 30 notifications par minute et par site
_envois: dict[int, collections.deque] = {}
_verrou = threading.Lock()


def prefixe(cle_site: str) -> str:
    """Le même calcul que le kit (prefixe_botpanel) : « ciné-test » → « cin_test »."""
    return re.sub(r"[^a-z0-9]+", "_", str(cle_site).lower()).strip("_") or "site"


def _trop(site_id: int) -> bool:
    with _verrou:
        q = _envois.setdefault(site_id, collections.deque())
        maintenant = time.monotonic()
        while q and maintenant - q[0] > 60:
            q.popleft()
        if len(q) >= PAR_MINUTE:
            return True
        q.append(maintenant)
        return False


def _site_appelant():
    from ..commun import _agent_appelant
    from ..agents import site_info
    a = _agent_appelant()
    info = site_info(a["site_id"]) or {}
    return a["site_id"], info


# ------------------------------------------------------------------ le site parle au hub (jeton du site)
@bp.post("/api/site/v1/botpanel/notifier")
def relais_notifier():
    site_id, info = _site_appelant()
    c = request.get_json(silent=True) or {}
    slug, variables = str(c.get("slug") or ""), c.get("vars") if isinstance(c.get("vars"), dict) else {}
    if not slug.startswith(prefixe(info.get("cle_site", "")) + "_") or not re.fullmatch(r"[a-z0-9_]{1,64}", slug):
        return json_err("Slug refusé : il doit commencer par le nom du site.", 422)
    if not cfg().BOTPANEL_URL:
        return json_err("BotPanel n'est pas réglé dans la Passerelle (Paramètres → Notifications).", 409)
    if _trop(site_id):
        return json_err("Trop de notifications d'un coup : réessaie dans une minute.", 429)
    if _deja_recue(site_id, str(c.get("cle") or "")[:64]):
        return jsonify({"ok": True, "message": "Déjà reçue."})
    vars_ = {str(k)[:40]: str(v)[:1000] for k, v in list(variables.items())[:30]}
    # Une autre attend déjà : celle-ci se met derrière, pour que tout arrive dans l'ordre.
    attend = get_db().execute("SELECT 1 FROM botpanel_attente WHERE site_id = ?", (site_id,)).fetchone()
    resultat = INJOIGNABLE if attend else envoyer(slug, **vars_)
    if resultat == INJOIGNABLE:
        garder(site_id, slug, vars_)
        return jsonify({"ok": True, "attente": True, "message": "BotPanel ne répond pas : elle partira toute seule dès son retour."})
    if resultat != ENVOYEE:
        return json_err(f"BotPanel n'a pas envoyé « {slug} » : vérifie qu'elle existe dans BotPanel.", 422)     # pas 502 : le kit renverrait pour rien
    return jsonify({"ok": True, "message": "Envoyée."})


def _deja_recue(site_id: int, cle: str) -> bool:
    if not cle:
        return False                 # kit d'avant 1.5.0 : il n'envoie qu'une fois
    db = get_db()
    db.execute("DELETE FROM botpanel_recues WHERE quand < datetime('now', '-1 day')")
    nouvelle = db.execute("INSERT OR IGNORE INTO botpanel_recues (site_id, cle) VALUES (?, ?)", (site_id, cle)).rowcount
    db.commit()
    return not nouvelle


def garder(site_id: int, slug: str, variables: dict) -> None:
    db = get_db()
    db.execute("INSERT INTO botpanel_attente (site_id, slug, variables) VALUES (?, ?, ?)",
               (site_id, slug, json.dumps(variables, ensure_ascii=False)))
    db.execute("DELETE FROM botpanel_attente WHERE site_id = ? AND id NOT IN "
               "(SELECT id FROM botpanel_attente WHERE site_id = ? ORDER BY id DESC LIMIT ?)", (site_id, site_id, ATTENTE_MAX))
    db.commit()


def renvoyer(_app=None) -> int:
    """Chaque minute : ce qui attendait repart, dans l'ordre. BotPanel ne répond toujours pas : on arrête au premier essai."""
    db = get_db()
    if not db.execute("SELECT 1 FROM botpanel_attente LIMIT 1").fetchone():
        return 0
    perdues = db.execute("SELECT COUNT(*) FROM botpanel_attente WHERE quand < datetime('now', ?)",
                         (f"-{ATTENTE_HEURES} hours",)).fetchone()[0]
    if perdues:
        db.execute("DELETE FROM botpanel_attente WHERE quand < datetime('now', ?)", (f"-{ATTENTE_HEURES} hours",))
        db.commit()
        journaliser("panel", f"{perdues} notification(s) des sites pas envoyée(s) : BotPanel n'a pas répondu pendant {ATTENTE_HEURES} h")
    parties = 0
    for n in db.execute("SELECT * FROM botpanel_attente ORDER BY id LIMIT 60").fetchall():
        resultat = envoyer(n["slug"], **json.loads(n["variables"]))
        if resultat == INJOIGNABLE:
            break
        parties += resultat == ENVOYEE
        db.execute("DELETE FROM botpanel_attente WHERE id = ?", (n["id"],))
        db.commit()         # une par une : jamais deux fois la même si le hub s'arrête au milieu
        if resultat != ENVOYEE:
            journaliser("panel", f"Notification « {n['slug']} » refusée par BotPanel")
    if parties:
        journaliser("panel", f"{parties} notification(s) des sites parties au retour de BotPanel")
    return parties


CONTRAT = Contrat(id="botpanel", titre="BotPanel des sites",
                  description="Notifications et actions BotPanel déclarées par chaque site (module à la carte).",
                  schema=SCHEMA, demarrer=lambda app: tache_unique(app, "botpanel", 60, renvoyer))


@bp.get("/api/site/v1/botpanel/existe")
def relais_existe():
    _, info = _site_appelant()
    slugs, erreur = slugs_existants()
    if slugs is None:
        return json_err(erreur, 502)
    pre = prefixe(info.get("cle_site", "")) + "_"
    return jsonify({"ok": True, "slugs": [s for s in slugs if s.startswith(pre)]})


# ------------------------------------------------------------------ fiche du site dans le panel (admins du hub)
def _fiches(site_id: int) -> tuple[int, dict]:
    from ..commun import appeler_site
    code, d = appeler_site(site_id, "GET", "/api/commun/botpanel")
    if code == 200 and d.get("actif") and (d.get("notifications") or d.get("actions")):
        slugs, erreur = slugs_existants()
        d["existe"] = slugs
        d["botpanel"] = erreur
    return code, d


@bp.get("/api/panel/sites/<int:site_id>/commun/botpanel")
@admin
def fiche_botpanel(site_id):
    try:
        code, d = _fiches(site_id)
    except RuntimeError as e:
        return json_err(str(e), 502)
    return jsonify(d), code


@bp.post("/api/panel/sites/<int:site_id>/commun/botpanel/<quoi>")
@admin
def fiche_botpanel_agir(site_id, quoi):
    from ..commun import appeler_site
    if quoi not in ("essai", "essai-action"):
        return json_err("Inconnu.", 404)
    c = request.get_json(silent=True) or {}
    try:
        if quoi == "essai-action":
            code, d = appeler_site(site_id, "POST", f"/api/commun/botpanel/action/{c.get('action')}",
                                   {"donnees": c.get("donnees") or {}, "qui": f"essai ({qui()})"}, delai=15) \
                if RE_NOM.match(str(c.get("action") or "")) else (404, {"ok": False, "message": "Action inconnue."})
            return jsonify({**d, "ok": bool(d.get("ok")) and code == 200}), code
        code, d = appeler_site(site_id, "GET", "/api/commun/botpanel")
    except RuntimeError as e:
        return json_err(str(e), 502)
    fiche = next((n for n in d.get("notifications") or [] if n.get("slug") == c.get("slug")), None)
    if code != 200 or fiche is None:
        return json_err("Notification inconnue.", 404)
    if not notifier(fiche["slug"], **{v["nom"]: f"({v['texte']})" for v in fiche.get("variables") or []}):
        return json_err(f"BotPanel n'a pas envoyé « {fiche['slug']} » : vérifie qu'elle existe dans BotPanel.", 502)
    return jsonify({"ok": True, "message": f"« {fiche['slug']} » est partie : regarde Discord."})


# ------------------------------------------------------------------ BotPanel agit sur un site (webhook signé)
def _site_du_prefixe(pre: str) -> int | None:
    from ..agents import PASSERELLE, site_info
    for a in get_db().execute("SELECT site_id FROM agents WHERE revoque = 0 AND site_id != ?", (PASSERELLE,)):
        info = site_info(a["site_id"])
        if info and prefixe(info["cle_site"]) == pre:
            return a["site_id"]
    return None


# Boutons des notifications du panel (hub) : une petite liste fermée d'ordres pour l'agent d'un site.
ACTIONS_PANEL = {"redemarrer": "redémarrage", "mettre_a_jour": "mise à jour", "revenir": "retour à la version d'avant"}


@bp.post("/api/botpanel/panel/<action>")
def webhook_panel(action):
    """Bouton BotPanel d'une notification du panel → ordre pour l'agent du site (données : {"site": id})."""
    corps = request.get_data(cache=True)
    if not signature_valide(corps, request.headers.get("X-BotPanel-Timestamp", ""),
                            request.headers.get("X-BotPanel-Signature", ""), cfg().BOTPANEL_WEBHOOK_SECRET):
        return json_err("Signature BotPanel invalide.", 401)
    if action not in ACTIONS_PANEL:
        return jsonify({"ok": False, "message": "❌ Action inconnue."}), 404
    try:
        charge = json.loads(corps or b"{}")
    except ValueError:
        return json_err("JSON invalide.")
    data = charge.get("data") if isinstance(charge.get("data"), dict) else {}
    par = "Discord : " + str((charge.get("user") or {}).get("name") or "?")[:60] \
        if isinstance(charge.get("user"), dict) else "Discord"
    from ..agents import ordonner, site_info
    try:
        site_id = int(str(data.get("site") or ""))
    except ValueError:
        return jsonify({"ok": False, "message": "❌ Site inconnu."})
    info = site_info(site_id)
    if info is None:
        return jsonify({"ok": False, "message": "❌ Site inconnu."})
    params: dict = {}
    try:
        ordonner(site_id, action, params, par=par)
    except ValueError as e:
        return jsonify({"ok": False, "message": f"❌ {info['nom']} : {e}"})
    journaliser(par, f"{info['nom']} : {ACTIONS_PANEL[action]} demandée depuis Discord")
    return jsonify({"ok": True, "message": f"✅ {info['nom']} : {ACTIONS_PANEL[action]} lancée. Suis-la dans le panel."})


@bp.post("/api/botpanel/passerelle")
def webhook_passerelle():
    """BotPanel surveille la Passerelle de l'extérieur. Une panne finie : il donne son début et sa fin
    ({"debut", "fin"} en ISO avec fuseau) et le hub la range avec les autres alertes."""
    corps = request.get_data(cache=True)
    if not signature_valide(corps, request.headers.get("X-BotPanel-Timestamp", ""),
                            request.headers.get("X-BotPanel-Signature", ""), cfg().BOTPANEL_WEBHOOK_SECRET):
        return json_err("Signature BotPanel invalide.", 401)
    try:
        d = json.loads(corps or b"{}")
        debut, fin = (datetime.fromisoformat(d[k]).astimezone(timezone.utc) for k in ("debut", "fin"))
    except (ValueError, KeyError, TypeError):
        return json_err("Dates illisibles.")
    if not debut < fin <= datetime.now(timezone.utc) + timedelta(minutes=5):
        return json_err("Dates impossibles.")
    from ..alertes import panne_passerelle
    if panne_passerelle(debut, fin):
        journaliser("BotPanel", "la Passerelle ne répondait plus, elle est revenue")
    return jsonify({"ok": True})


@bp.post("/api/botpanel/action/<pre>/<nom>")
def webhook_action(pre, nom):
    """Bouton ou commande BotPanel → action déclarée d'un site. Réponse { message } montrée dans Discord."""
    corps = request.get_data(cache=True)
    if not signature_valide(corps, request.headers.get("X-BotPanel-Timestamp", ""),
                            request.headers.get("X-BotPanel-Signature", ""), cfg().BOTPANEL_WEBHOOK_SECRET):
        return json_err("Signature BotPanel invalide.", 401)
    if not RE_NOM.match(pre) or not RE_NOM.match(nom):
        return jsonify({"ok": False, "message": "❌ Adresse inconnue."}), 404
    site_id = _site_du_prefixe(pre)
    if site_id is None:
        return jsonify({"ok": False, "message": "❌ Ce site n'est pas branché au panel."}), 404
    try:
        charge = json.loads(corps or b"{}")
    except ValueError:
        return json_err("JSON invalide.")
    data = charge.get("data") if isinstance(charge.get("data"), dict) else {}
    par = "Discord : " + str((charge.get("user") or {}).get("name") or "?")[:60] \
        if isinstance(charge.get("user"), dict) else "Discord"
    from ..agents import site_info
    from ..commun import appeler_site
    nom_site = (site_info(site_id) or {}).get("nom", "?")
    try:
        code, d = appeler_site(site_id, "POST", f"/api/commun/botpanel/action/{nom}",
                               {"donnees": {str(k)[:40]: str(v)[:500] for k, v in list(data.items())[:20]}, "qui": par},
                               delai=8)
    except RuntimeError as e:
        return jsonify({"ok": False, "message": f"❌ {nom_site} : {e}"})
    if code == 404:
        return jsonify({"ok": False, "message": f"❌ {nom_site} ne connaît pas l'action « {nom} »."})
    journaliser(par, f"{nom_site} : action BotPanel « {nom} »{'' if d.get('ok') else ' refusée'}")
    return jsonify({"ok": bool(d.get("ok")), "message": str(d.get("message") or d.get("erreur") or "Fait.")[:1500]})
