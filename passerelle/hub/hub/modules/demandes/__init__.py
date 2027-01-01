"""Demandes d'accès : formulaire public /demande → BotPanel (Accepter / Refuser dans Discord) →
invitation Authentik par e-mail. Le code métier est dans logique.py. Voir LISEZMOI.md."""

from __future__ import annotations

import json
import time

from flask import abort, current_app, jsonify, render_template, request
from itsdangerous import BadSignature, URLSafeTimedSerializer

from ...botpanel import signature_valide
from ...identite import admin
from ...outils import cfg, ip_client, json_err, qui, tache_unique
from .. import Contrat, Nav, blueprint
from . import logique as D

bp = blueprint("demandes", __name__)

SCHEMA = """
CREATE TABLE IF NOT EXISTS demandes (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    email         TEXT NOT NULL UNIQUE,
    prenom        TEXT NOT NULL,
    nom           TEXT NOT NULL,
    message       TEXT NOT NULL DEFAULT '',
    statut        TEXT NOT NULL DEFAULT 'en_attente',  -- en_attente | acceptee | refusee | inscrite
    jeton_suivi   TEXT NOT NULL,
    invitation    TEXT,              -- pk de l'invitation Authentik
    invitation_expire TEXT,
    decide_par    TEXT,
    decide_le     TEXT,
    ip            TEXT NOT NULL DEFAULT '',
    cree_le       TEXT NOT NULL DEFAULT (datetime('now')),
    sites         TEXT               -- les sites à partager (liste JSON) ; NULL : pas encore choisis
);
"""


def migrer(db) -> None:
    if "sites" not in {r[1] for r in db.execute("PRAGMA table_info(demandes)")}:
        db.execute("ALTER TABLE demandes ADD COLUMN sites TEXT")
        # Les personnes acceptées avant : leurs sites sont déjà réglés dans Personnes, on ne les redemande pas.
        db.execute("UPDATE demandes SET sites = '[]' WHERE statut IN ('acceptee', 'inscrite')")


def en_attente() -> int:
    """Nombre de demandes en attente (pastille du menu, bandeau de l'accueil)."""
    return D.compter_en_attente()


CONTRAT = Contrat(
    id="demandes", titre="Demandes d'accès", js=True,
    description="Inscription sur approbation : formulaire, BotPanel, invitation Authentik.",
    nav=[Nav("Demandes", "/admin/demandes", "mail", "demandes", admin=True, ordre=30, onglet=True,
             pastille="demandes")],
    raccourcis=lambda v: [{"titre": "Demandes d'accès", "sous": "Accepter ou refuser", "icone": "mail",
                           "mots": "inscription", "href": "/admin/demandes"}] if v.admin else [],
    schema=SCHEMA, migrer=migrer,
    # Les demandes acceptées dont le compte existe : vu en arrière-plan, la page n'attend plus Authentik (22/12/2026).
    demarrer=lambda app: tache_unique(app, "demandes", 60, lambda _app: D.rafraichir_inscrites()),
)


def _serialiseur():
    return URLSafeTimedSerializer(current_app.config["SECRET_KEY"], salt="demande")


# ------------------------------------------------------------------ public
@bp.route("/demande", methods=["GET", "POST"])
def demande():
    depuis_google = request.args.get("depuis") == "google"
    if request.method == "GET":
        return render_template("demandes/demande.html", donnees={}, erreurs={},
                               jeton=_serialiseur().dumps("ok"), depuis_google=depuis_google)

    donnees, erreurs = D.valider(request.form)
    # Anti-robots : champ piège invisible, et formulaire rempli en plus de 2 secondes.
    if request.form.get("site_web"):
        return render_template("demandes/etat.html", etat="recue", demande=None, email=donnees["email"])
    try:
        _, ts = _serialiseur().loads(request.form.get("jeton", ""), max_age=86400, return_timestamp=True)
        if time.time() - ts.timestamp() < 2:
            erreurs["general"] = "Doucement ! Réessaie dans un instant."
    except BadSignature:
        erreurs["general"] = "Le formulaire a expiré : recharge la page et réessaie."
    if not erreurs and D.trop_de_demandes(ip_client()):
        erreurs["general"] = "Trop de demandes depuis ta connexion. Réessaie dans une heure."
    if erreurs:
        return render_template("demandes/demande.html", donnees=donnees, erreurs=erreurs,
                               jeton=_serialiseur().dumps("ok"), depuis_google=False), 400
    D.soumettre(donnees, ip_client())
    # Toujours la même réponse : le formulaire est public, il ne doit pas dire qui a un compte, une demande
    # refusée ou acceptée. La vraie réponse est dans l'e-mail et sur le lien de suivi (secret).
    return render_template("demandes/etat.html", etat="recue", demande=None, email=donnees["email"])


@bp.get("/demande/suivi/<jeton>")
def suivi(jeton):
    d = D.par_jeton(jeton)
    if not d:
        abort(404)
    return render_template("demandes/etat.html", etat=d["statut"], demande=d, suivi=True)


@bp.post("/api/botpanel/decision")
def botpanel_decision():
    """Bouton « Accepter » / « Refuser » cliqué dans Discord (bouton webhook de BotPanel)."""
    c = cfg()
    corps = request.get_data(cache=True)
    if not signature_valide(corps, request.headers.get("X-BotPanel-Timestamp", ""),
                            request.headers.get("X-BotPanel-Signature", ""), c.BOTPANEL_WEBHOOK_SECRET):
        return json_err("Signature BotPanel invalide.", 401)
    try:
        charge = json.loads(corps or b"{}")
    except ValueError:
        return json_err("JSON invalide.")
    data = charge.get("data") or {}
    variables = charge.get("vars") or {}
    action = str(data.get("action") or "").strip().lower()
    try:
        demande_id = int(data.get("id") or variables.get("id") or 0)
    except (TypeError, ValueError):
        demande_id = 0
    par = "Discord : " + str((charge.get("user") or {}).get("name") or "?")
    if not demande_id or action not in ("accepter", "refuser"):
        return jsonify({"ok": False, "message": "❌ Demande ou action inconnue (data : action + id)."}), 400
    res = D.accepter(demande_id, par) if action == "accepter" else D.refuser(demande_id, par)
    if res.ok and action == "accepter" and demande_id in {d["id"] for d in D.sans_sites()}:
        res.message += " Choisis ses sites dans le hub, page Demandes."
    prefixe = "✅ " if res.ok else "❌ "
    return jsonify({"ok": res.ok, "message": prefixe + res.message})


# ------------------------------------------------------------------ admins
@bp.get("/admin/demandes")
@admin
def liste():
    toutes = D.lister()
    compte: dict[str, int] = {}
    for d in toutes:
        compte[d["statut"]] = compte.get(d["statut"], 0) + 1
    partageables = D.partageables()
    noms = {s["id"]: s["nom"] for s in partageables}
    a_choisir = {d["id"] for d in D.sans_sites()}
    return render_template("demandes/admin.html", demandes=toutes, compte=compte, page="demandes", partageables=partageables,
                           a_choisir=a_choisir, sites_de={d["id"]: [noms[i] for i in D.sites_de(d) if i in noms] for d in toutes})


@bp.put("/api/demandes/<int:demande_id>/sites")
@admin
def api_sites(demande_id):
    """Les sites à partager avec une personne acceptée : {sites: [id, …]} (liste vide : aucun, c'est voulu)."""
    sites = (request.get_json(silent=True) or {}).get("sites")
    if not D.sites_valides(sites):
        return json_err("Liste de sites invalide.", 422)
    res = D.choisir_sites(demande_id, sites, qui())
    return jsonify({"ok": res.ok, "message": res.message}), (200 if res.ok else 400)


@bp.post("/api/demandes/<int:demande_id>/<action>")
@admin
def api_action(demande_id, action):
    fonctions = {"accepter": D.accepter, "refuser": D.refuser, "renvoyer": D.renvoyer, "oublier": D.oublier}
    if action not in fonctions:
        abort(404)
    sites = (request.get_json(silent=True) or {}).get("sites")
    if sites is not None and (action != "accepter" or not D.sites_valides(sites)):
        return json_err("Liste de sites invalide.", 422)
    res = D.accepter(demande_id, qui(), sites) if action == "accepter" else fonctions[action](demande_id, qui())
    return jsonify({"ok": res.ok, "message": res.message, "lien": res.lien}), (200 if res.ok else 400)
