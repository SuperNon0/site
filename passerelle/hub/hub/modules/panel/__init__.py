"""Panel (1.8) : le tableau de bord de tous les sites et la fiche de chaque site.

Le hub gère les sites par leur agent (module agents) : mettre à jour, revenir, redémarrer,
maintenance. La page se met à jour toute seule (toutes les 5 s)."""

from __future__ import annotations

import hashlib
import json
import re
import secrets

from flask import abort, current_app, jsonify, render_template, request

from ...db import get_db, journaliser
from ...identite import admin
from ...outils import ecrire_reglage, json_err, lire_json, qui
from .. import Contrat, Nav, Section, blueprint
from ..agents import (LIBELLES, PASSERELLE, RE_BRANCHE, agent, branche_suivie, deja_a_jour, en_maintenance,
                      est_logiciel, nouveautes_de, ordonner, recherche_ratee, site_info)
from ..alertes import seuils
from ..statut import surveillance

bp = blueprint("panel", __name__)

SCHEMA = """
CREATE TABLE IF NOT EXISTS site_modules (
    site_id INTEGER NOT NULL,
    module  TEXT NOT NULL,
    actif   INTEGER NOT NULL DEFAULT 1,
    options TEXT NOT NULL DEFAULT '{}',
    PRIMARY KEY (site_id, module)
);
"""

# Les modules communs qu'un site peut annoncer dans son passerelle.json (ARCHITECTURE §5).
MODULES_SITE = {
    "parametres": ("Paramètres", "La page Paramètres commune", "gear"),
    "apparence": ("Apparence", "Thème, couleur, taille du texte (partagés)", "palette"),
    "identite": ("Identité", "Qui est connecté (clé propre au site)", "user"),
    "compte": ("Mon compte", "Nom, déconnexion", "user"),
    "ecran_accueil": ("Écran d'accueil", "Installer en application", "download"),
    "donnees": ("Mes données", "Export et import", "layers"),
    "maj": ("Mise à jour", "Depuis le panel", "download"),
    "version": ("Version et nouveautés", "Ce qui a changé", "sparkle"),
    "journal": ("Journal et erreurs", "Ce qui s'est passé", "clock"),
    "statut": ("Statut", "Surveillance par le hub", "signal"),
    "mcp": ("Claude (MCP)", "Connecteur Claude", "sparkle"),
    "botpanel": ("BotPanel", "Notifications et actions Discord déclarées par le site", "bell"),
    "aide": ("Aide « ? »", "Bulles d'aide", "help"),
    "maintenance": ("Maintenance", "Bandeau pour tous", "wrench"),
}
# Les modules à la carte : le site les a ou non selon les réponses données à l'assistant Nouveau site
# (docs/modules-nouveau-site.md). Tous les autres sont la base, toujours là (Noë, 9/12 puis 17/12/2026).
A_LA_CARTE = ("mcp", "botpanel")
BASE = tuple(m for m in MODULES_SITE if m not in A_LA_CARTE)
# Un logiciel PC n'a ni adresse web, ni Authentik, ni LXC, ni sauvegarde : seulement ces onglets (H2).
ONGLETS_LOGICIEL = [("resume", "Résumé"), ("journal", "Journal"), ("cle", "Clé")]
# Plus d'onglet Modules (choisis avec l'assistant Nouveau site), Sauvegardes (Proxmox Backup Server) ni Vérification
# (faite seule, une pastille sur la carte quand il y a un problème) : Noë, 17/12/2026.
ONGLETS = [("resume", "Résumé"), ("parametres", "Paramètres"), ("journal", "Journal"), ("acces", "Accès"),
           ("proxmox", "Proxmox"), ("cle", "Clé")]


def ids_sites() -> list[int]:
    """La passerelle d'abord, puis chaque site protégé (ceux qui ont un LXC), puis les logiciels PC."""
    return [PASSERELLE] + [r["id"] for r in get_db().execute(
        "SELECT id FROM sites WHERE type IN ('protege', 'logiciel') "
        "ORDER BY type = 'logiciel', categorie = '', categorie, ordre, nom")]


def resume(site_id: int) -> dict | None:
    """Tout ce que la carte et la fiche affichent pour un site."""
    info = site_info(site_id)
    if info is None:
        return None
    a = agent(site_id)
    sa = surveillance.etat(get_db(), site_id) if site_id != PASSERELLE else None
    from ..maintenance import etat as etat_maintenance
    m = etat_maintenance(site_id)
    r = {**info, "maintenance": m, "agent": "absent", "etat_agent": {}, "maj": {}, "maj_ratee": None, "sauvegardes": [],
         "en_ligne": None, "detail": "", "ms": None, "depuis": "", "ordre": None, "version": "", "date": "",
         "disque": None, "disque_bas": False, "a_jour": False, "lent_depuis": "", "habituel": None, "releve": "", "releve_vieux": False, "derniere": None, "commande": "", "genre": info.get("genre", "site"), "problemes": 0}
    if site_id != PASSERELLE:
        from ..verification import problemes_du_site
        r["problemes"] = len((problemes_du_site(site_id) or {}).get("problemes") or [])
    if sa:
        r["en_ligne"] = {"ok": True, "panne": False}.get(sa["etat"])
        r["detail"], r["ms"], r["depuis"] = sa["detail"], sa["ms"], sa["depuis"]
        r["releve"] = sa["releve_le"]
        r["lent_depuis"], r["habituel"] = sa["lent_depuis"], sa["habituel"]
    if a is not None and not info.get("sans_agent"):
        e = lire_json(a["etat"], {})
        r["agent"] = ("revoque" if a["revoque"] else "connecte" if a["connecte"]
                      else "deconnecte" if a["vu_le"] else "attente")
        r["etat_agent"] = e
        r["version_agent"] = a["version"]
        r["version"] = e.get("version") or (e.get("commit") or "")[:7]
        r["date"] = e.get("commit_date") or ""
        r["disque"] = e.get("disque_libre_pct")
        limite = int(seuils.lire()["disque"])
        r["disque_bas"] = isinstance(r["disque"], (int, float)) and r["disque"] < limite
        r["disque_seuils"] = f"{limite} {limite + 15}"       # l'anneau : corail quand l'alerte part, orange un peu avant
        r["maj"], r["maj_ratee"] = nouveautes_de(a), recherche_ratee(a)
        r["a_jour"] = deja_a_jour(a) and not r["maj_ratee"]
        r["sauvegardes"] = lire_json(a["sauvegardes"], [])
        r["derniere"] = r["sauvegardes"][0] if r["sauvegardes"] else e.get("derniere_sauvegarde")
        r["precedente"] = bool(e.get("precedente"))
        r["dossier"] = a["dossier"]
        r["cle_active"] = bool(a["cle_active"])
        r["vu_le"] = a["vu_le"]
        if r["agent"] == "deconnecte":      # version, disque… datent du dernier battement : le dire
            r["releve"], r["releve_vieux"] = a["vu_le"], True
        elif not r["releve"]:
            r["releve"] = a["vu_le"]
        o = get_db().execute("SELECT * FROM ordres WHERE site_id = ? AND etat IN ('attente', 'envoye', 'en_cours') "
                             "AND qui != 'panel' ORDER BY id LIMIT 1", (site_id,)).fetchone()
        if o:
            r["ordre"] = {"id": o["id"], "libelle": LIBELLES.get(o["action"], o["action"]), "etat": o["etat"]}
    if site_id == PASSERELLE and not r["version"]:
        try:
            from ..version import version
            r["version"] = version()      # le hub connaît sa version, même sans agent
        except Exception:  # noqa: BLE001
            pass
    return r


def rang(r: dict) -> int:
    """L'ordre des cartes : 0 en panne, 1 à surveiller, 2 quelque chose à installer ou en cours, 3 tout va bien.
    En maintenance, une panne est voulue : elle ne passe pas devant."""
    if r["en_ligne"] is False and not r["maintenance"]["actif"]:
        return 0
    if (r["agent"] == "deconnecte" and r["genre"] != "logiciel") or (r["lent_depuis"] and r["en_ligne"]) \
            or r["disque_bas"] or r["problemes"]:
        return 1
    return 2 if r["maj"].get("nombre") or r["ordre"] or r["maintenance"]["actif"] else 3


def les_cartes() -> dict:
    """Le panel : les cartes, les problèmes d'abord, et le résumé du haut."""
    cartes = [r for r in (resume(i) for i in ids_sites()) if r]
    for r in cartes:
        r["rang"] = rang(r)
    cartes.sort(key=lambda r: r["rang"])        # tri stable : à rang égal, l'ordre habituel
    releves = [r["releve"] for r in cartes if r["en_ligne"] is not None]
    return {"cartes": cartes, "bilan": {
        "pannes": [r for r in cartes if r["rang"] == 0], "surveiller": [r for r in cartes if r["rang"] == 1],
        "maj": [r for r in cartes if r["maj"].get("nombre")], "maintenance": [r for r in cartes if r["maintenance"]["actif"]],
        # Pas encore relevé : on ne dit pas « tout va bien » sans le savoir.
        "inconnus": [r for r in cartes if r["id"] != PASSERELLE and r["genre"] != "logiciel" and r["en_ligne"] is None],
        "releve": min(releves) if releves else ""}}


def les_majs() -> list[dict]:
    lignes = [r for r in (resume(i) for i in ids_sites()) if r]
    lignes.sort(key=lambda r: (not r["maj"].get("nombre"), r["id"] != 0))   # ce qui attend d'abord
    return lignes


def modules_site(site_id: int) -> dict:
    """Pour site.json : les modules que le site sait faire. Plus d'interrupteur dans le panel (Noë, 17/12/2026) :
    ce que le site annonce est allumé ; le choix se fait à la création du site (questions de l'assistant)."""
    a = agent(site_id)
    sait = (lire_json(a["etat"], {}).get("modules") if a else None) or []
    reglages = {r["module"]: r for r in get_db().execute("SELECT * FROM site_modules WHERE site_id = ?", (site_id,))}
    if "apparence" in reglages and "apparence" not in sait:      # son réglage ne se perd pas si le site oublie de l'annoncer
        sait = [*sait, "apparence"]
    return {m: {"actif": True,
                "options": lire_json(reglages[m]["options"], {}) if m in reglages else {}}
            for m in sait if isinstance(m, str) and re.fullmatch(r"[a-z_]{1,30}", m)}


# Réglés site par site sur la fiche, éteints au départ. Des options du module apparence : elles arrivent dans le contrat du
# site sans rien changer dans les kits (commun/v1/pages.js et horsligne.js). Adresse → (option, nom).
OPTIONS_SITE = {"pages": ("pages_sans_attendre", "changer de page sans attendre"),
                "hors-ligne": ("hors_ligne", "ouvrir sans réseau")}


def option_site(site_id: int, option: str) -> bool:
    r = get_db().execute("SELECT options FROM site_modules WHERE site_id = ? AND module = 'apparence'", (site_id,)).fetchone()
    return bool(lire_json(r["options"], {}).get(option)) if r else False


CONTRAT = Contrat(
    id="panel", titre="Panel", js=True,
    description="Tableau de bord des sites : mises à jour, maintenance, disponibilité.",
    nav=[Nav("Sites", "/panel", "layers", "panel", admin=True, ordre=15, onglet=True, sous="Panel et adresses",
             pastille="maj")],
    sections=[Section("panel", "Panel des sites", "layers", "administration", "panel/section.html",
                      aide='Réglages communs à tous les sites gérés par le panel.',
                      sous=lambda v: f"Branche {branche_suivie()}",
                      ordre=45, admin=True,
                      contexte=lambda: {"branche": branche_suivie()})],
    raccourcis=lambda v: ([{"titre": "Panel", "sous": "Tous les sites", "icone": "layers", "href": "/panel",
                            "mots": "tableau bord mise a jour"},
                           {"titre": "Mises à jour", "sous": "Le hub, les sites et le logiciel", "icone": "download",
                           "href": "/panel/mises-a-jour", "mots": "maj version nouvelle"},
                          {"titre": "Tout mettre à jour", "sous": "Panel", "icone": "download", "href": "/panel#tout"}]
                          if v.admin else []),
    schema=SCHEMA,
    site_json=lambda site_id: {"modules": modules_site(site_id)},
)


# ------------------------------------------------------------------ pages
@bp.get("/panel")
@admin
def tableau():
    from ..agents import chercher_si_ancien
    chercher_si_ancien()
    surveillance.rafraichir(current_app._get_current_object())      # en arrière-plan : la page montre le dernier relevé
    return render_template("panel/tableau.html", **les_cartes(), page="panel", rubrique="panel")


@bp.get("/panel/mises-a-jour")
@admin
def mises_a_jour():
    """Toutes les mises à jour sur une liste : le hub, chaque site et le logiciel PC (lanceur MultiOutils, H9).
    La même page s'ouvre telle quelle dans le logiciel."""
    from ..agents import chercher_si_ancien
    chercher_si_ancien()
    return render_template("panel/mises_a_jour.html", lignes=les_majs(), page="panel", rubrique="panel")


@bp.get("/api/panel/mises-a-jour")
@admin
def api_mises_a_jour():
    return _morceau(render_template("panel/_majs.html", lignes=les_majs()))


def _morceau(html: str):
    """Un morceau de page redemandé toutes les 5 s. La page dit ce qu'elle a déjà (« ?vu= ») : si rien n'a changé, la
    réponse fait quelques octets au lieu de 26 Ko (téléphone, forfait, batterie)."""
    vu = hashlib.sha256(html.encode()).hexdigest()[:16]
    if request.args.get("vu") == vu:
        return jsonify({"ok": True, "pareil": True, "vu": vu})
    return jsonify({"ok": True, "html": html, "vu": vu})


@bp.get("/api/panel/cartes")
@admin
def api_cartes():
    surveillance.rafraichir(current_app._get_current_object())
    return _morceau(render_template("panel/_cartes.html", **les_cartes()))


@bp.get("/panel/sites/<int:site_id>")
@admin
def fiche(site_id):
    r = resume(site_id)
    if r is None:
        abort(404)
    if r["genre"] == "logiciel":
        ordres = get_db().execute("SELECT * FROM ordres WHERE site_id = ? AND qui != 'panel' ORDER BY id DESC LIMIT 30",
                                  (site_id,)).fetchall()
        return render_template("panel/fiche.html", s=r, dispo=None, graphe="", site=None,
                               ordres=ordres, libelles=LIBELLES,
                               rubriques=ONGLETS_LOGICIEL, proxmox=None, verif=None, page="panel")
    from ..disponibilite import stats, svg
    dispo = stats(site_id)
    ligne = get_db().execute("SELECT * FROM sites WHERE id = ?", (site_id,)).fetchone() if site_id else None
    ordres = get_db().execute("SELECT * FROM ordres WHERE site_id = ? AND qui != 'panel' ORDER BY id DESC LIMIT 30",
                              (site_id,)).fetchall()
    proxmox = None
    try:
        from ..proxmox import contexte_fiche
        proxmox = contexte_fiche(site_id)
    except Exception:  # noqa: BLE001 — Proxmox ne doit jamais casser la fiche
        proxmox = {"erreur": "Proxmox injoignable."}
    from ..verification import problemes_du_site
    verif = problemes_du_site(site_id)
    return render_template("panel/fiche.html", s=r, dispo=dispo, graphe=svg(dispo["barres"]), site=ligne,
                           ordres=ordres, libelles=LIBELLES,
                           rubriques=ONGLETS, proxmox=proxmox, verif=verif, page="panel",
                           sans_attendre=option_site(site_id, "pages_sans_attendre"),
                           hors_ligne=option_site(site_id, "hors_ligne"))


@bp.get("/api/panel/sites/<int:site_id>/resume")
@admin
def api_resume(site_id):
    r = resume(site_id)
    if r is None:
        abort(404)
    return _morceau(render_template("panel/_etat.html", s=r))


# ------------------------------------------------------------------ actions groupées
@bp.get("/api/panel/tout")
@admin
def api_tout_lire():
    """Ce que « Tout mettre à jour » installerait, site par site, à lire avant de dire oui."""
    sites = []
    for sid in ids_sites():
        a = agent(sid)
        if a is None or a["revoque"] or not a["connecte"] or deja_a_jour(a) or en_maintenance(sid):
            continue
        d = nouveautes_de(a)
        if int(d.get("nombre") or 0):
            sites.append({"nom": (site_info(sid) or {"nom": "?"})["nom"], "notes": d.get("notes") or [],
                          "nouveautes": [{"titre": c} for c in (d.get("commits") or [])[:30]]})
    return jsonify({"ok": True, "sites": sites})


@bp.post("/api/panel/tout")
@admin
def api_tout():
    action = str((request.get_json(silent=True) or {}).get("action") or "")
    if action != "mettre_a_jour":
        return json_err("Action inconnue.", 422)
    lot = secrets.token_hex(4)
    lances, sautes, ids = [], [], []
    for sid in ids_sites():
        a = agent(sid)
        nom = (site_info(sid) or {"nom": "?"})["nom"]
        if a is None or a["revoque"]:
            continue
        if not a["connecte"]:
            sautes.append(f"{nom} ({'éteint' if est_logiciel(sid) else 'agent déconnecté'})")
            continue
        if deja_a_jour(a):       # ni sauvegarde ni redémarrage pour rien
            continue
        if en_maintenance(sid):
            sautes.append(f"{nom} (en maintenance)")
            continue
        try:
            ordonner(sid, action, par=qui(), lot=lot)
            lances.append(nom)
            ids.append({"id": sid, "nom": nom})
        except ValueError as exc:
            sautes.append(f"{nom} ({exc})")
    journaliser(qui(), "Tout mettre à jour : "
                       f"{len(lances)} site(s)" + (f", sautés : {', '.join(sautes)}" if sautes else ""))
    message = (f"Lancé sur {len(lances)} site{'s' if len(lances) != 1 else ''}." if lances
               else "Tout est déjà à jour." if not sautes else "Rien à lancer.")
    if sautes:
        message += " Sautés : " + ", ".join(sautes) + "."
    return jsonify({"ok": True, "message": message, "lances": lances, "sautes": sautes, "sites": ids})


# ------------------------------------------------------------------ changer de page sans attendre, ouvrir sans réseau
@bp.put("/api/panel/sites/<int:site_id>/<any(pages, 'hors-ligne'):quoi>")
@admin
def api_option_site(site_id, quoi):
    option, nom = OPTIONS_SITE[quoi]
    info = site_info(site_id)
    if info is None or not site_id or info.get("genre") == "logiciel":
        return json_err("Site inconnu.", 404)
    oui = (request.get_json(silent=True) or {}).get("actif") is True
    db = get_db()
    r = db.execute("SELECT options FROM site_modules WHERE site_id = ? AND module = 'apparence'", (site_id,)).fetchone()
    options = lire_json(r["options"], {}) if r else {}
    options[option] = oui
    db.execute("INSERT INTO site_modules (site_id, module, options) VALUES (?, 'apparence', ?) "
               "ON CONFLICT(site_id, module) DO UPDATE SET options = excluded.options", (site_id, json.dumps(options)))
    db.commit()
    journaliser(qui(), f"{info['nom']} : {nom} {'allumé' if oui else 'éteint'}")
    return jsonify({"ok": True, "actif": oui, "message": f"{'Allumé' if oui else 'Éteint'} : {info['nom']} suit dans quelques secondes."})


# ------------------------------------------------------------------ réglages du panel (Paramètres)
@bp.put("/api/panel/reglages")
@admin
def api_reglages():
    d = request.get_json(silent=True) or {}
    branche = str(d.get("branche") or "main").strip()
    if not RE_BRANCHE.match(branche):
        return json_err("Nom de branche invalide.", 422, champ="branche")
    ecrire_reglage("PANEL_BRANCHE", branche)
    journaliser(qui(), f"Panel : branche suivie {branche}")
    return jsonify({"ok": True, "message": "Enregistré."})
