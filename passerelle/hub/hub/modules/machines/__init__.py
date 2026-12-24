"""Machines : le processeur et la mémoire de chaque machine de Proxmox, et la santé des disques du serveur
(demandés par Noë le 24/12/2026). Onglet de la page Sites. Voir LISEZMOI.md.

Les courbes viennent de Proxmox, qui les garde déjà : le hub ne copie rien. Les disques sont lus une fois par jour."""

from __future__ import annotations

import json
import logging
import re
import time
from datetime import datetime, timedelta, timezone

from flask import jsonify, render_template, request

from ...db import get_db, journaliser
from ...identite import admin
from ...outils import cfg, ecrire_reglage, json_err, lire_json, reglage, tache_unique
from .. import Contrat, blueprint
from ..proxmox import GENRES, RE_NOEUD, Client, ProxmoxDroit, ProxmoxErreur, regle

log = logging.getLogger(__name__)
bp = blueprint("machines", __name__)

PERIODES = {"24h": ("day", 86400), "30j": ("month", 30 * 86400)}
PALIERS_USURE = (20, 10, 5)         # % de vie restante d'un SSD : une alerte à chaque palier passé
SANTE_OK = ("PASSED", "OK")
SANTE_INCONNUE = ("", "UNKNOWN", "SMART Disabled")
RELEVE_H = 23                       # un relevé par jour (la tâche passe toutes les heures)
# Compteurs SMART qui annoncent une panne : secteurs réalloués, erreurs non corrigées, secteurs en attente, illisibles.
ATTRIBUTS_ERREURS = {5, 187, 197, 198}
RE_ERREURS_TEXTE = re.compile(r"^\s*(?:Media and Data Integrity Errors|Elements in grown defect list)\s*:\s*([\d,.]+)", re.M)

SCHEMA = """
-- Les disques du serveur Proxmox, au dernier relevé (une ligne par disque).
CREATE TABLE IF NOT EXISTS disques (
    cle     TEXT PRIMARY KEY,               -- nœud + numéro de série (sinon l'emplacement)
    noeud   TEXT NOT NULL,
    chemin  TEXT NOT NULL DEFAULT '',       -- /dev/sda
    modele  TEXT NOT NULL DEFAULT '',
    genre   TEXT NOT NULL DEFAULT '',       -- ssd | nvme | hdd | usb…
    taille  INTEGER NOT NULL DEFAULT 0,
    sante   TEXT NOT NULL DEFAULT '',       -- ce que dit SMART : PASSED, OK, FAILED…
    reste   INTEGER,                        -- vie restante en % (SSD), NULL si le disque ne le dit pas
    erreurs INTEGER,                        -- secteurs abîmés et erreurs, NULL si inconnu
    signale TEXT NOT NULL DEFAULT '{}',     -- ce qui a déjà donné une alerte
    vu_le   TEXT NOT NULL DEFAULT (datetime('now'))
);
"""


# ------------------------------------------------------------------ disques
def erreurs_smart(d: dict) -> int | None:
    """Le nombre d'erreurs annoncées par SMART, None si le disque n'en dit rien."""
    if d.get("type") == "text":
        trouves = RE_ERREURS_TEXTE.findall(str(d.get("text") or ""))
        return sum(int(re.sub(r"\D", "", t) or 0) for t in trouves) if trouves else None
    total, vu = 0, False
    for a in d.get("attributes") or []:
        try:
            if int(str(a.get("id")).strip()) not in ATTRIBUTS_ERREURS:
                continue
        except ValueError:
            continue
        m = re.match(r"\s*(\d+)", str(a.get("raw") or ""))      # « 0 » ou « 12 (3 4) »
        if m:
            total, vu = total + int(m[1]), True
    return total if vu else None


def _palier(reste: int | None) -> int:
    return min((p for p in PALIERS_USURE if reste is not None and reste <= p), default=100)


def problemes_du_disque(d) -> list[str]:
    """Ce qui ne va pas sur un disque, en phrases courtes (vide = tout va bien)."""
    out = []
    if d["sante"] not in SANTE_OK + SANTE_INCONNUE:
        out.append("Le disque se dit lui-même en mauvais état : à remplacer vite.")
    if d["reste"] is not None and d["reste"] <= PALIERS_USURE[0]:
        out.append(f"Il lui reste {d['reste']} % de vie.")
    if d["erreurs"]:
        out.append(f"{d['erreurs']} erreur{'s' if d['erreurs'] > 1 else ''} notée{'s' if d['erreurs'] > 1 else ''} par le disque.")
    return out


def disques() -> list[dict]:
    return [{**dict(d), "problemes": problemes_du_disque(d)} for d in
            get_db().execute("SELECT * FROM disques ORDER BY noeud, chemin")]


def _lire_disques(client: Client) -> tuple[list[dict], list[str]]:
    """Tous les disques de tous les serveurs qui répondent, et les nœuds lus. Aucune écriture ici (appels réseau)."""
    lus, noeuds = [], []
    for noeud in client.noeuds():
        for d in client.disques(noeud):
            chemin = str(d.get("devpath") or "")
            if not chemin:
                continue
            try:
                erreurs = erreurs_smart(client.smart(noeud, chemin))
            except ProxmoxErreur:       # disque sans SMART (USB…), ou droit donné seulement sur /nodes
                erreurs = None
            try:
                reste = max(0, min(100, int(float(d.get("wearout")))))
            except (TypeError, ValueError):
                reste = None            # « N/A » : disque dur, ou SSD qui ne le dit pas
            lus.append({"cle": f"{noeud}|{d.get('serial') if d.get('serial') not in (None, '', 'unknown') else chemin}",
                        "noeud": noeud, "chemin": chemin, "modele": str(d.get("model") or "").strip()[:80],
                        "genre": str(d.get("type") or "")[:20], "taille": int(d.get("size") or 0),
                        "sante": str(d.get("health") or "")[:40], "reste": reste, "erreurs": erreurs})
        noeuds.append(noeud)
    return lus, noeuds


def relever_disques(client: Client | None = None) -> None:
    """Lit les disques, garde leur état et prévient quand ça se dégrade (jamais deux fois pour la même chose)."""
    from ..alertes import alerter
    db = get_db()
    try:
        lus, noeuds = _lire_disques(client or Client())
    except ProxmoxDroit:
        ecrire_reglage("DISQUES_ETAT", "droit")
        return
    except ProxmoxErreur as exc:
        ecrire_reglage("DISQUES_ETAT", str(exc))
        return
    a_dire = []
    avant = {d["cle"]: d for d in db.execute("SELECT * FROM disques")}
    for d in lus:
        ancien = avant.get(d["cle"])
        signale = lire_json(ancien["signale"], {}) if ancien else {}
        if d["erreurs"] is None and ancien:
            d["erreurs"] = ancien["erreurs"]        # pas lu cette fois : on garde le dernier chiffre connu
        phrases = []
        mourant = d["sante"] not in SANTE_OK + SANTE_INCONNUE and signale.get("sante") != d["sante"]
        if mourant:
            phrases.append("Il se dit lui-même en mauvais état : à remplacer vite.")
        if _palier(d["reste"]) < signale.get("palier", 100):
            phrases.append(f"Il lui reste {d['reste']} % de vie.")
        if (d["erreurs"] or 0) > signale.get("erreurs", 0):
            n = d["erreurs"]
            phrases.append(f"{n} erreur{'s' if n > 1 else ''} au total, contre {signale.get('erreurs', 0)} avant.")
        signale = {"sante": d["sante"] if d["sante"] not in SANTE_OK + SANTE_INCONNUE else "",
                   "palier": min(_palier(d["reste"]), signale.get("palier", 100)),
                   "erreurs": max(d["erreurs"] or 0, signale.get("erreurs", 0))}
        db.execute("INSERT OR REPLACE INTO disques (cle, noeud, chemin, modele, genre, taille, sante, reste, erreurs, signale) "
                   "VALUES (:cle, :noeud, :chemin, :modele, :genre, :taille, :sante, :reste, :erreurs, :signale)",
                   {**d, "signale": json.dumps(signale)})
        if phrases:
            a_dire.append((d, " ".join(phrases), "disque_urgence" if mourant else "disque_fatigue"))
    vus = {d["cle"] for d in lus}
    partis = [d for c, d in avant.items() if c not in vus and d["noeud"] in noeuds]
    for d in partis:
        db.execute("DELETE FROM disques WHERE cle = ?", (d["cle"],))
    db.commit()
    for d in partis:
        journaliser("panel", f"Disque {d['modele'] or d['chemin']} : il n'est plus dans le serveur {d['noeud']}")
    ecrire_reglage("DISQUES_ETAT", "")
    ecrire_reglage("DISQUES_LU_LE", datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S"))
    hub = cfg().HUB_URL.rstrip("/")
    for d, message, type_ in a_dire:
        nom = f"{d['modele'] or 'Disque'} ({d['chemin']}, {d['noeud']})"
        journaliser("panel", f"{nom} : {message}")
        alerter(type_, None, "Le serveur", f"{nom} : {message}", disque=nom, lien=hub, fiche=f"{hub}/panel/machines")


def _chaque_heure(_app=None) -> None:
    if not regle():
        return
    lu = reglage("DISQUES_LU_LE")
    limite = (datetime.now(timezone.utc) - timedelta(hours=RELEVE_H)).strftime("%Y-%m-%d %H:%M:%S")
    if not lu or lu < limite or reglage("DISQUES_ETAT"):        # pas de droit ou injoignable : on réessaie dans l'heure
        relever_disques()


CONTRAT = Contrat(
    id="machines", titre="Machines", js=True,
    description="Processeur et mémoire de chaque machine de Proxmox, santé des disques du serveur.",
    raccourcis=lambda v: [{"titre": "Machines", "sous": "Processeur, mémoire, disques", "icone": "chart",
                           "href": "/panel/machines", "mots": "proxmox cpu ram lent courbe disque smart serveur"}] if v.admin else [],
    schema=SCHEMA,
    demarrer=lambda app: tache_unique(app, "disques", 3600, _chaque_heure),
)


def commandes_droit() -> str:
    """Les 3 lignes qui donnent la lecture des disques au jeton déjà créé (Sys.Audit : lire, jamais changer)."""
    jeton = reglage("PROXMOX_JETON_ID") or "hub@pve!panel"      # vérifié par RE_JETON_ID à l'enregistrement
    return ('pveum role add PasserelleLecture -privs "Sys.Audit"\n'
            f"pveum acl modify / --users {jeton.split('!')[0]} --roles PasserelleLecture\n"
            f"pveum acl modify / --tokens '{jeton}' --roles PasserelleLecture")


# ------------------------------------------------------------------ page
def _ctx_disques() -> dict:
    return {"disques": disques(), "etat": reglage("DISQUES_ETAT"), "lu_le": reglage("DISQUES_LU_LE"),
            "commandes": commandes_droit(), "regle": regle()}


@bp.get("/panel/machines")
@admin
def page():
    return render_template("machines/page.html", regle=regle(), ds=_ctx_disques(), page="machines", rubrique="panel")


@bp.get("/api/panel/machines")
@admin
def api_machines():
    try:
        liste = Client().ressources()
    except ProxmoxErreur as exc:
        return json_err(str(exc), 502)
    sites = {(r["noeud"], r["vmid"]): r for r in get_db().execute(
        "SELECT p.noeud, p.vmid, p.site_id, s.nom FROM proxmox_ct p LEFT JOIN sites s ON s.id = p.site_id")}
    out = []
    for m in liste:
        s = sites.get((m["node"], int(m["vmid"])))
        marche = m.get("status") == "running"
        out.append({"cle": f"{m['node']}/{m['type']}/{int(m['vmid'])}", "vmid": int(m["vmid"]), "nom": str(m.get("name") or m["vmid"]),
                    "genre": m["type"], "marche": marche, "uptime": int(m.get("uptime") or 0) if marche else 0,
                    "cpu": round(100 * float(m.get("cpu") or 0), 1) if marche else None,
                    "mem": round(100 * float(m.get("mem") or 0) / float(m["maxmem"]), 1) if marche and m.get("maxmem") else None,
                    "mem_go": round(float(m.get("mem") or 0) / 2**30, 1), "maxmem_go": round(float(m.get("maxmem") or 0) / 2**30, 1),
                    "site": s["site_id"] if s else None})
    # Celle qui travaille le plus d'abord ; les machines éteintes à la fin.
    out.sort(key=lambda m: (not m["marche"], -(m["cpu"] or 0), m["nom"].lower()))
    return jsonify({"ok": True, "machines": out})


def _nombre(v) -> float | None:
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


@bp.get("/api/panel/machines/<noeud>/<genre>/<int:vmid>/courbes")
@admin
def api_courbes(noeud, genre, vmid):
    periode = request.args.get("p", "24h")
    if periode not in PERIODES or genre not in GENRES or not RE_NOEUD.match(noeud):
        return json_err("Machine ou période inconnue.", 422)
    nom_px, duree = PERIODES[periode]
    try:
        lignes = Client().courbes(noeud, genre, vmid, nom_px)
    except ProxmoxErreur as exc:
        return json_err(str(exc), 502)
    depuis, cpu, mem = time.time() - duree, [], []
    for l in sorted(lignes, key=lambda x: _nombre(x.get("time")) or 0):
        t = _nombre(l.get("time"))
        if t is None or t < depuis:
            continue
        c, m, total = _nombre(l.get("cpu")), _nombre(l.get("mem")), _nombre(l.get("maxmem"))
        cpu.append([int(t), round(100 * c, 1) if c is not None else None])
        mem.append([int(t), round(100 * m / total, 1) if m is not None and total else None])
    return jsonify({"ok": True, "cpu": cpu, "mem": mem})


@bp.post("/api/panel/machines/disques")
@admin
def api_disques():
    if not regle():
        return json_err("Proxmox n'est pas réglé (Paramètres → Proxmox).", 409)
    relever_disques()
    return jsonify({"ok": True, "html": render_template("machines/_disques.html", ds=_ctx_disques())})
