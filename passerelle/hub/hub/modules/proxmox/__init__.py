"""Proxmox (panel 3.5) : état du conteneur de chaque site, « Redémarrer le conteneur » et « Démarrer ».

Le hub n'a qu'un jeton d'API LIMITÉ (rôle PasserelleHub = VM.Audit + VM.PowerMgmt sur /vms) : il voit les
conteneurs et peut les démarrer ou les redémarrer, rien d'autre (ni supprimer, ni changer, ni la console : le hub ne peut
pas en ouvrir une, c'est un service à part, voir ../consoles/).
Jamais de mot de passe root. Le certificat de Proxmox (auto-signé) est vérifié par son empreinte SHA-256."""

from __future__ import annotations

import hashlib
import re
import socket
import ssl
from urllib.parse import quote, urlsplit

import requests
from flask import abort, jsonify, render_template, request
from requests.adapters import HTTPAdapter

from ...db import get_db, journaliser
from ...identite import admin
from ...outils import ecrire_reglage, json_err, qui, reglage
from .. import Contrat, Section, blueprint

bp = blueprint("proxmox", __name__)

SCHEMA = """
CREATE TABLE IF NOT EXISTS proxmox_ct (
    site_id INTEGER PRIMARY KEY,
    noeud   TEXT NOT NULL,
    vmid    INTEGER NOT NULL,
    choisi  INTEGER NOT NULL DEFAULT 0     -- 1 : choisi à la main (sinon retrouvé par l'IP)
);
"""
RE_ADRESSE = re.compile(r"^https://[A-Za-z0-9.\-\[\]:]+:\d{1,5}$")
RE_JETON_ID = re.compile(r"^[A-Za-z0-9._-]+@[A-Za-z0-9._-]+![A-Za-z0-9._-]+$")
RE_EMPREINTE = re.compile(r"^([0-9A-Fa-f]{2}:){31}[0-9A-Fa-f]{2}$")
RE_SECRET = re.compile(r"^[0-9a-fA-F-]{36}$")
GENRES = ("lxc", "qemu")
DROIT_DISQUES = "Le jeton ne peut pas encore lire les disques."
RE_NOEUD = re.compile(r"^[A-Za-z0-9.-]{1,63}$")


class ProxmoxErreur(Exception):
    pass


class ProxmoxDroit(ProxmoxErreur):
    """Il manque un droit au jeton (à donner par Noë dans Proxmox)."""


def reglages() -> dict:
    return {"adresse": reglage("PROXMOX_ADRESSE"), "jeton_id": reglage("PROXMOX_JETON_ID"),
            "secret": reglage("PROXMOX_SECRET"), "empreinte": reglage("PROXMOX_EMPREINTE")}


def regle() -> bool:
    r = reglages()
    return all(r.values())


class _Epingle(HTTPAdapter):
    """Le certificat de Proxmox est accepté seulement s'il a l'empreinte enregistrée (auto-signé)."""

    def __init__(self, empreinte: str):
        self.empreinte = empreinte.replace(":", "").lower()
        super().__init__()

    def init_poolmanager(self, *a, **kw):
        kw["assert_fingerprint"] = self.empreinte
        kw["cert_reqs"] = "CERT_NONE"
        return super().init_poolmanager(*a, **kw)


class Client:
    def __init__(self, r: dict | None = None):
        r = r or reglages()
        if not all(r.values()):
            raise ProxmoxErreur("Proxmox n'est pas réglé (Paramètres → Proxmox).")
        self.base = r["adresse"].rstrip("/") + "/api2/json"
        self.s = requests.Session()
        self.s.mount("https://", _Epingle(r["empreinte"]))
        self.s.headers["Authorization"] = f"PVEAPIToken={r['jeton_id']}={r['secret']}"

    def _requete(self, methode: str, chemin: str, delai: float = 8, droit: str = ""):
        try:
            rep = self.s.request(methode, self.base + chemin, timeout=delai, verify=False)
        except requests.exceptions.SSLError:
            raise ProxmoxErreur("Le certificat de Proxmox ne correspond pas à l'empreinte enregistrée.") from None
        except requests.RequestException:
            raise ProxmoxErreur("Proxmox est injoignable depuis la passerelle (adresse, port 8006, pare-feu).") from None
        if rep.status_code == 401:
            raise ProxmoxErreur("Proxmox refuse le jeton (identifiant ou secret faux).")
        if rep.status_code == 403:
            if droit:
                raise ProxmoxDroit(droit)
            raise ProxmoxErreur("Le jeton n'a pas le droit de faire ça : il lui faut le rôle PasserelleHub "
                                "(VM.Audit + VM.PowerMgmt) sur /vms, donné à l'utilisateur hub@pve et au jeton.")
        if rep.status_code >= 400:
            raise ProxmoxErreur(f"Proxmox a répondu {rep.status_code}.")
        try:
            return rep.json().get("data")
        except ValueError:
            raise ProxmoxErreur("Réponse de Proxmox illisible.") from None

    def conteneurs(self) -> list[dict]:
        return [c for c in (self._requete("GET", "/cluster/resources?type=vm") or []) if c.get("type") == "lxc"]

    def ressources(self) -> list[dict]:
        """Toutes les machines (conteneurs et machines virtuelles), avec leur charge du moment."""
        return [c for c in (self._requete("GET", "/cluster/resources?type=vm") or [])
                if c.get("type") in GENRES and not c.get("template") and c.get("node") and c.get("vmid")]

    def courbes(self, noeud: str, genre: str, vmid: int, periode: str) -> list[dict]:
        """Processeur et mémoire dans le temps : Proxmox les garde lui-même (rien n'est copié dans le hub)."""
        return self._requete("GET", f"/nodes/{noeud}/{genre}/{int(vmid)}/rrddata?timeframe={periode}&cf=AVERAGE") or []

    def noeuds(self) -> list[str]:
        return [n["node"] for n in (self._requete("GET", "/nodes") or [])
                if RE_NOEUD.match(str(n.get("node") or "")) and n.get("status", "online") == "online"]

    def disques(self, noeud: str) -> list[dict]:
        """Les disques du serveur : état SMART et usure. Droit Sys.Audit nécessaire."""
        return self._requete("GET", f"/nodes/{noeud}/disks/list", 30, DROIT_DISQUES) or []

    def smart(self, noeud: str, disque: str) -> dict:
        return self._requete("GET", f"/nodes/{noeud}/disks/smart?disk={quote(disque, safe='')}", 30, DROIT_DISQUES) or {}

    def config(self, noeud: str, vmid: int) -> dict:
        return self._requete("GET", f"/nodes/{noeud}/lxc/{int(vmid)}/config") or {}

    def etat(self, noeud: str, vmid: int) -> dict:
        return self._requete("GET", f"/nodes/{noeud}/lxc/{int(vmid)}/status/current") or {}

    def action(self, noeud: str, vmid: int, quoi: str) -> str:
        if quoi not in ("reboot", "start"):
            raise ProxmoxErreur("Action refusée.")
        return str(self._requete("POST", f"/nodes/{noeud}/lxc/{int(vmid)}/status/{quoi}") or "")


def ip_du_site(site_id: int) -> str:
    s = get_db().execute("SELECT cible FROM sites WHERE id = ?", (site_id,)).fetchone()
    if not s or not s["cible"]:
        return ""
    return urlsplit(s["cible"]).hostname or ""


def trouver(client: Client, site_id: int) -> tuple[str, int] | None:
    """Le conteneur du site : celui choisi, sinon celui dont net0..net9 porte l'IP du site."""
    r = get_db().execute("SELECT * FROM proxmox_ct WHERE site_id = ?", (site_id,)).fetchone()
    if r:
        return r["noeud"], r["vmid"]
    ip = ip_du_site(site_id)
    if not ip:
        return None
    for c in client.conteneurs():
        conf = client.config(c["node"], c["vmid"])
        for k, v in conf.items():
            if re.fullmatch(r"net\d", k) and re.search(rf"(^|,)ip={re.escape(ip)}(/|,|$)", str(v)):
                get_db().execute("INSERT OR REPLACE INTO proxmox_ct (site_id, noeud, vmid, choisi) VALUES (?, ?, ?, 0)",
                                 (site_id, c["node"], int(c["vmid"])))
                get_db().commit()
                return c["node"], int(c["vmid"])
    return None


def contexte_fiche(site_id: int) -> dict:
    return {"regle": regle(), "site_id": site_id}


def empreinte_de(adresse: str) -> str:
    """L'empreinte SHA-256 du certificat présenté par Proxmox (à faire confirmer par Noë)."""
    p = urlsplit(adresse)
    contexte = ssl.create_default_context()
    contexte.check_hostname = False
    contexte.verify_mode = ssl.CERT_NONE
    with socket.create_connection((p.hostname, p.port or 8006), timeout=6) as brut, \
            contexte.wrap_socket(brut, server_hostname=p.hostname) as tls:
        der = tls.getpeercert(binary_form=True)
    h = hashlib.sha256(der).hexdigest().upper()
    return ":".join(h[i:i + 2] for i in range(0, 64, 2))


CONTRAT = Contrat(
    id="proxmox", titre="Proxmox", js=True,
    description="État des conteneurs et redémarrage, avec un jeton Proxmox limité.",
    sections=[Section("proxmox", "Proxmox", "cloud", "administration", "proxmox/section.html",
                      aide="Le hub voit l'état des conteneurs et peut les démarrer ou les redémarrer, avec un jeton limité : jamais le mot de passe root.",
                      sous=lambda v: "Réglé" if regle() else "Pas encore réglé", ordre=46, admin=True,
                      contexte=lambda: {k: v for k, v in reglages().items() if k != "secret"} | {"secret_la": bool(reglage("PROXMOX_SECRET"))})],
    schema=SCHEMA,
)


# ------------------------------------------------------------------ réglages
@bp.put("/api/proxmox/reglages")
@admin
def api_reglages():
    d = request.get_json(silent=True) or {}
    adresse = str(d.get("adresse") or "").strip().rstrip("/")
    jeton_id = str(d.get("jeton_id") or "").strip()
    secret = str(d.get("secret") or "").strip()
    empreinte = str(d.get("empreinte") or "").strip().upper()
    if adresse and not re.fullmatch(r"https://[^/:]+:\d+", adresse):
        adresse += ":8006" if re.fullmatch(r"https://[^/:]+", adresse) else ""
    if not RE_ADRESSE.match(adresse):
        return json_err("Adresse attendue : https://<IP de Proxmox>:8006", 422, champ="adresse")
    if not RE_JETON_ID.match(jeton_id):
        return json_err("Identifiant attendu : hub@pve!panel", 422, champ="jeton_id")
    if secret and not RE_SECRET.match(secret):
        return json_err("Le secret du jeton ressemble à xxxxxxxx-xxxx-xxxx-xxxx-xxxxxxxxxxxx.", 422, champ="secret")
    if not secret and not reglage("PROXMOX_SECRET"):
        return json_err("Colle le secret du jeton.", 422, champ="secret")
    if not RE_EMPREINTE.match(empreinte):
        return json_err("Empreinte attendue : 32 paires comme AB:CD:…, ou touche « Lire l'empreinte ».", 422, champ="empreinte")
    ecrire_reglage("PROXMOX_ADRESSE", adresse)
    ecrire_reglage("PROXMOX_JETON_ID", jeton_id)
    ecrire_reglage("PROXMOX_EMPREINTE", empreinte)
    if secret:
        ecrire_reglage("PROXMOX_SECRET", secret)
    journaliser(qui(), "Proxmox : réglages enregistrés")
    return jsonify({"ok": True, "message": "Enregistré."})


@bp.post("/api/proxmox/empreinte")
@admin
def api_empreinte():
    adresse = str((request.get_json(silent=True) or {}).get("adresse") or "").strip().rstrip("/")
    if not RE_ADRESSE.match(adresse):
        return json_err("Adresse attendue : https://<IP de Proxmox>:8006", 422, champ="adresse")
    try:
        return jsonify({"ok": True, "empreinte": empreinte_de(adresse)})
    except (OSError, ssl.SSLError):
        return json_err("Impossible de joindre Proxmox à cette adresse.", 502)


@bp.post("/api/proxmox/tester")
@admin
def api_tester():
    try:
        n = len(Client().conteneurs())
    except ProxmoxErreur as exc:
        return json_err(str(exc), 502)
    if n == 0:
        return jsonify({"ok": True, "message": "Proxmox répond, mais le jeton ne voit aucun conteneur : donne aussi le rôle "
                        "PasserelleHub à l'utilisateur (pveum acl modify /vms --users hub@pve --roles PasserelleHub)."})
    return jsonify({"ok": True, "message": f"Proxmox répond : {n} conteneur{'s' if n != 1 else ''} visible{'s' if n != 1 else ''}."})


# ------------------------------------------------------------------ fiche du site
@bp.get("/api/proxmox/sites/<int:site_id>")
@admin
def api_site(site_id):
    from ..consoles import adresse as adresse_consoles
    ctx: dict = {"site_id": site_id, "regle": regle(), "console": adresse_consoles()}
    if ctx["regle"]:
        try:
            c = Client()
            ct = None if request.args.get("liste") else trouver(c, site_id)
            if ct:
                ctx["noeud"], ctx["vmid"] = ct
                ctx["etat"] = c.etat(*ct)
            else:
                ctx["liste"] = sorted(c.conteneurs(), key=lambda x: int(x.get("vmid", 0)))
                ctx["ip"] = ip_du_site(site_id)
        except ProxmoxErreur as exc:
            ctx["erreur"] = str(exc)
    return jsonify({"ok": True, "html": render_template("proxmox/_etat.html", px=ctx)})


@bp.post("/api/proxmox/sites/<int:site_id>/choisir")
@admin
def api_choisir(site_id):
    d = request.get_json(silent=True) or {}
    noeud = str(d.get("noeud") or "")
    db = get_db()
    if not noeud:          # « Changer de conteneur » : on oublie le choix, la fiche remontre la liste
        db.execute("DELETE FROM proxmox_ct WHERE site_id = ?", (site_id,))
        db.commit()
        return jsonify({"ok": True})
    try:
        vmid = int(d.get("vmid"))
    except (TypeError, ValueError):
        return json_err("Conteneur invalide.", 422)
    if not RE_NOEUD.match(noeud) or not 100 <= vmid <= 999_999_999:
        return json_err("Conteneur invalide.", 422)
    else:
        db.execute("INSERT OR REPLACE INTO proxmox_ct (site_id, noeud, vmid, choisi) VALUES (?, ?, ?, 1)",
                   (site_id, noeud, vmid))
    db.commit()
    return jsonify({"ok": True})


@bp.post("/api/proxmox/sites/<int:site_id>/<quoi>")
@admin
def api_action(site_id, quoi):
    if quoi not in ("reboot", "start"):
        abort(404)
    try:
        c = Client()
        ct = trouver(c, site_id)
        if not ct:
            return json_err("Conteneur introuvable : choisis-le dans l'onglet Proxmox.", 404)
        c.action(*ct, quoi)
    except ProxmoxErreur as exc:
        return json_err(str(exc), 502)
    from ..agents import site_info
    nom = (site_info(site_id) or {"nom": f"site {site_id}"})["nom"]
    journaliser(qui(), f"{nom} : conteneur {ct[1]} {'redémarré' if quoi == 'reboot' else 'démarré'} dans Proxmox")
    return jsonify({"ok": True, "message": "Demandé à Proxmox." if quoi == "start" else "Redémarrage demandé à Proxmox."})
