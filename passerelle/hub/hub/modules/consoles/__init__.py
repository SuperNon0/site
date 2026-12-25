"""Consoles : la page qui ouvre la console des machines sans passer par Proxmox (Noë, 22/12/2026).

Le hub n'ouvre AUCUNE console : c'est un service à part (passerelle/consoles/), dans son propre conteneur, qui
vérifie lui-même la clé d'accès. Le hub fait seulement trois choses : donner la commande d'installation, y envoyer
Noë, et relayer ses alertes à BotPanel. Il n'a ni la clé qui entre dans les machines, ni les clés d'accès."""

from __future__ import annotations

import hashlib
import hmac
import ipaddress
import secrets
import time

from flask import jsonify, redirect, render_template, request

from ...authentik import AuthentikErreur
from ...db import get_db, journaliser
from ...identite import admin
from ...outils import ak, cfg, json_err, qui
from ...sites import assurer_mapping_cle
from .. import Contrat, Nav, blueprint

bp = blueprint("consoles", __name__)
SOUS_DOMAINE = "consoles"
PORT = 8200
DUREE_CODE_S = 3600

SCHEMA = """
CREATE TABLE IF NOT EXISTS consoles (
    id        INTEGER PRIMARY KEY CHECK (id = 1),
    code_sha  TEXT NOT NULL DEFAULT '',   -- code d'installation (1 h, une fois)
    code_fin  INTEGER NOT NULL DEFAULT 0,
    personne  TEXT NOT NULL DEFAULT '',   -- l'e-mail de l'admin qui installe : la seule personne autorisée
    jeton_sha TEXT NOT NULL DEFAULT ''    -- le service prévient le hub avec ce jeton
);
"""


def _sha(t: str) -> str:
    return hashlib.sha256(t.encode()).hexdigest()


def _ligne():
    return get_db().execute("SELECT * FROM consoles WHERE id = 1").fetchone()


def site():
    """Le site « Consoles » du hub, ou None s'il n'est pas installé."""
    l = _ligne()
    if not l or not l["jeton_sha"]:
        return None
    return get_db().execute("SELECT * FROM sites WHERE sous_domaine = ? AND type = 'protege'", (SOUS_DOMAINE,)).fetchone()


def adresse() -> str:
    """https://consoles.<domaine>, ou "" si le service n'est pas installé."""
    return f"https://{SOUS_DOMAINE}.{cfg().DOMAINE}" if site() else ""


CONTRAT = Contrat(
    id="consoles", titre="Consoles", js=True,
    description="Ouvrir la console des machines sans passer par Proxmox (service à part).",
    nav=[Nav("Consoles", "/panel/consoles", "hash", "consoles", admin=True, ordre=42, zone="outils",
             sous="Ouvrir une machine")],
    raccourcis=lambda v: [{"titre": "Consoles", "sous": "Ouvrir la console d'une machine", "icone": "hash",
                           "href": "/panel/consoles", "mots": "terminal ssh proxmox shell machine"}] if v.admin else [],
    schema=SCHEMA,
)


@bp.get("/panel/consoles")
@admin
def page():
    a = adresse()
    if a and request.args.get("installer") is None:
        return redirect(a + "/")
    return render_template("consoles/page.html", page="consoles", installe=bool(a))


@bp.post("/api/consoles/preparer")
@admin
def api_preparer():
    """La commande d'installation, avec un code à usage unique valable une heure."""
    from ..agents import branche_suivie
    code = secrets.token_urlsafe(24)
    db = get_db()
    db.execute("INSERT INTO consoles (id, code_sha, code_fin, personne) VALUES (1, ?, ?, ?) ON CONFLICT(id) DO UPDATE SET "
               "code_sha = excluded.code_sha, code_fin = excluded.code_fin, personne = excluded.personne",
               (_sha(code), int(time.time()) + DUREE_CODE_S, qui().lower()))
    db.commit()
    journaliser(qui(), "Consoles : commande d'installation créée")
    b = branche_suivie()
    script = f"https://raw.githubusercontent.com/SuperNon0/site/{b}/passerelle/consoles/proxmox.sh"
    return jsonify({"ok": True, "commande": f'bash -c "$(curl -fsSL {script})" consoles --hub {cfg().HUB_URL} '
                                            f"--code {code} --branche {b}"})


@bp.post("/api/consoles/installer")
def api_installer():
    """Appelé par l'installeur, sans connexion : le code à usage unique fait foi. Crée le site dans Authentik
    (admins seulement) avec sa propre clé, et rend au service ce qu'il lui faut."""
    d = request.get_json(silent=True) or {}
    l = _ligne()
    if not l or not l["code_sha"] or l["code_fin"] < time.time() \
            or not hmac.compare_digest(l["code_sha"], _sha(str(d.get("code") or ""))):
        return json_err("Code d'installation faux ou expiré : reprends la commande dans le hub.", 403)
    try:
        ip = ipaddress.ip_address(str(d.get("ip") or ""))
    except ValueError:
        ip = None
    if ip is None or ip.version != 4 or not ip.is_private or ip.is_loopback:
        return json_err("Adresse du conteneur invalide.", 422)

    db = get_db()
    # Brûlé avant de parler à Authentik : deux appels en même temps ne passent pas tous les deux.
    pris = db.execute("UPDATE consoles SET code_sha = '' WHERE id = 1 AND code_sha = ?", (l["code_sha"],)).rowcount
    db.commit()
    if not pris:
        return json_err("Code d'installation déjà utilisé.", 403)

    from ..sites import enregistrer
    cle, jeton = secrets.token_urlsafe(32), secrets.token_urlsafe(32)
    ancien = db.execute("SELECT id FROM sites WHERE sous_domaine = ?", (SOUS_DOMAINE,)).fetchone()
    try:
        # Sa propre clé d'en-tête, posée avant le site : le fournisseur d'Authentik la prend à la création.
        assurer_mapping_cle(ak(), SOUS_DOMAINE, cle)
    except AuthentikErreur as exc:
        return json_err(f"Authentik : {exc}", 502)
    corps, statut = enregistrer({
        "nom": "Consoles", "sous_domaine": SOUS_DOMAINE, "cible": f"{ip}:{PORT}", "type": "seul", "acces": "admins",
        "description": "Ouvrir la console d'une machine", "categorie": "", "chemins_publics": "",
        "logo": {"symbole": "console", "touche": True}}, ancien["id"] if ancien else None)
    if statut != 200:
        return json_err(corps.get("message") or "Le site n'a pas pu être créé.", statut)
    db.execute("UPDATE consoles SET jeton_sha = ? WHERE id = 1", (_sha(jeton),))
    db.commit()
    journaliser(l["personne"], f"Consoles : service installé sur {ip}")
    return jsonify({"ok": True, "hote": f"{SOUS_DOMAINE}.{cfg().DOMAINE}", "hub": cfg().HUB_URL, "port": PORT,
                    "cle": cle, "jeton": jeton, "personnes": [l["personne"]]})


@bp.post("/api/consoles/evenement")
def api_evenement():
    """Le service prévient : console ouverte, clé d'accès ajoutée ou retirée. Relayé à BotPanel."""
    l = _ligne()
    recu = request.headers.get("Authorization", "").removeprefix("Bearer ").strip()
    if not l or not l["jeton_sha"] or not hmac.compare_digest(l["jeton_sha"], _sha(recu)):
        return json_err("Jeton refusé.", 401)
    d = request.get_json(silent=True) or {}
    t = lambda k, n: str(d.get(k) or "").strip()[:n]  # noqa: E731
    message = t("message", 200)
    if not message:
        return json_err("Message vide.", 422)
    s = site()
    journaliser(t("qui", 120) or "consoles", f"Consoles : {message}")
    from ..alertes import alerter
    alerter("console_ouverte", s["id"] if s else None, "Consoles", message,
            machine=t("machine", 80) or "—", avec=t("avec", 80) or "—", qui=t("qui", 120))
    return jsonify({"ok": True})       # l'alerte est gardée et renvoyée par le module alertes si BotPanel est absent
