"""Panel (1.8) : le tableau de bord de tous les sites et la fiche de chaque site.

Le hub gère les sites par leur agent (module agents) : mettre à jour, revenir, redémarrer,
sauvegarder, restaurer, maintenance. La page se met à jour toute seule (toutes les 5 s)."""

from __future__ import annotations

import json
import re
import secrets

from flask import abort, jsonify, render_template, request

from ...db import get_db, journaliser
from ...identite import admin
from ...outils import ecrire_reglage, json_err, qui
from .. import Contrat, Nav, Section, blueprint
from ..agents import (LIBELLES, PASSERELLE, RE_BRANCHE, agent, branche_suivie, en_maintenance, est_logiciel, ordonner,
                      sauvegardes_gardees, site_info)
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
# Les seuls modules qu'on allume ou coupe site par site (onglet Modules). Tous les autres sont la base :
# toujours là, sur chaque site, sans interrupteur (Noë, 9/12/2026). « Plusieurs comptes » est l'option
# du module Identité (Moi seul / Plusieurs personnes), montrée à part.
A_LA_CARTE = ("mcp", "botpanel")
BASE = tuple(m for m in MODULES_SITE if m not in A_LA_CARTE)
# Un logiciel PC n'a ni adresse web, ni Authentik, ni LXC, ni sauvegarde : seulement ces onglets (H2).
ONGLETS_LOGICIEL = [("resume", "Résumé"), ("journal", "Journal"), ("cle", "Clé")]
ONGLETS = [("resume", "Résumé"), ("parametres", "Paramètres"), ("modules", "Modules"), ("sauvegardes", "Sauvegardes"),
           ("journal", "Journal"), ("acces", "Accès"), ("verification", "Vérification"), ("proxmox", "Proxmox"),
           ("cle", "Clé")]


def _json(texte, defaut):
    try:
        return json.loads(texte or "")
    except ValueError:
        return defaut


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
    sa = surveillance.etats(get_db()).get(site_id) if site_id != PASSERELLE else None
    from ..maintenance import etat as etat_maintenance
    m = etat_maintenance(site_id)
    r = {**info, "maintenance": m, "agent": "absent", "etat_agent": {}, "maj": {}, "sauvegardes": [],
         "en_ligne": None, "detail": "", "ms": None, "depuis": "", "ordre": None, "version": "", "date": "",
         "disque": None, "derniere": None, "commande": "", "genre": info.get("genre", "site")}
    if sa:
        r["en_ligne"] = {"ok": True, "panne": False}.get(sa["etat"])
        r["detail"], r["ms"], r["depuis"] = sa["detail"], sa["ms"], sa["depuis"]
    if a is not None:
        e = _json(a["etat"], {})
        r["agent"] = ("revoque" if a["revoque"] else "connecte" if a["connecte"]
                      else "deconnecte" if a["vu_le"] else "attente")
        r["etat_agent"] = e
        r["version_agent"] = a["version"]
        r["version"] = e.get("version") or (e.get("commit") or "")[:7]
        r["date"] = e.get("commit_date") or ""
        r["disque"] = e.get("disque_libre_pct")
        r["maj"] = _json(a["maj_dispo"], {})
        r["sauvegardes"] = _json(a["sauvegardes"], [])
        r["derniere"] = r["sauvegardes"][0] if r["sauvegardes"] else e.get("derniere_sauvegarde")
        r["precedente"] = bool(e.get("precedente"))
        r["dossier"] = a["dossier"]
        r["cle_active"] = bool(a["cle_active"])
        r["vu_le"] = a["vu_le"]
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


def modules_site(site_id: int) -> dict:
    """Pour site.json : les modules que le site sait faire, allumés ou non (onglet Modules)."""
    a = agent(site_id)
    sait = (_json(a["etat"], {}).get("modules") if a else None) or []
    reglages = {r["module"]: r for r in get_db().execute("SELECT * FROM site_modules WHERE site_id = ?", (site_id,))}
    return {m: {"actif": bool(reglages[m]["actif"]) if m in reglages and m in A_LA_CARTE else True,
                "options": _json(reglages[m]["options"], {}) if m in reglages else {}}
            for m in sait if isinstance(m, str) and re.fullmatch(r"[a-z_]{1,30}", m)}


CONTRAT = Contrat(
    id="panel", titre="Panel", js=True,
    description="Tableau de bord des sites : mises à jour, sauvegardes, maintenance, disponibilité.",
    nav=[Nav("Sites", "/panel", "layers", "panel", admin=True, ordre=15, onglet=True, sous="Panel et adresses",
             pastille="maj")],
    sections=[Section("panel", "Panel des sites", "layers", "administration", "panel/section.html",
                      aide='Réglages communs à tous les sites gérés par le panel.',
                      sous=lambda v: f"Branche {branche_suivie()} · {sauvegardes_gardees()} sauvegardes gardées",
                      ordre=45, admin=True,
                      contexte=lambda: {"branche": branche_suivie(), "garder": sauvegardes_gardees()})],
    raccourcis=lambda v: ([{"titre": "Panel", "sous": "Tous les sites", "icone": "layers", "href": "/panel",
                            "mots": "tableau bord mise a jour sauvegarde"},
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
    cartes = [r for r in (resume(i) for i in ids_sites()) if r]
    return render_template("panel/tableau.html", cartes=cartes, page="panel", rubrique="panel")


@bp.get("/panel/mises-a-jour")
@admin
def mises_a_jour():
    """Toutes les mises à jour sur une liste : le hub, chaque site et le logiciel PC (lanceur MultiOutils, H9).
    La même page s'ouvre telle quelle dans le logiciel."""
    from ..agents import chercher_si_ancien
    chercher_si_ancien()
    lignes = [r for r in (resume(i) for i in ids_sites()) if r]
    lignes.sort(key=lambda r: (not r["maj"].get("nombre"), r["id"] != 0))   # ce qui attend d'abord
    return render_template("panel/mises_a_jour.html", lignes=lignes, page="panel", rubrique="panel")


@bp.get("/api/panel/cartes")
@admin
def api_cartes():
    cartes = [r for r in (resume(i) for i in ids_sites()) if r]
    return jsonify({"ok": True, "html": render_template("panel/_cartes.html", cartes=cartes)})


def _mode_identite(site_id: int, modules: dict) -> str | None:
    """« Qui utilise ce site » tel que le site le vit vraiment. Sans choix fait sur le hub, c'est le choix du site
    lui-même (Kit(identite=…)) : on le lui demande, au lieu d'afficher « Plusieurs personnes » par défaut."""
    if "identite" not in modules:
        return None
    mode = (modules["identite"].get("options") or {}).get("mode")
    if mode in ("seul", "plusieurs"):
        return mode
    try:
        from ..commun import appeler_site
        code, d = appeler_site(site_id, "GET", "/api/commun/contrat", delai=2)
        mode = (d.get("identite") or {}).get("mode") if code == 200 and isinstance(d, dict) else None
    except Exception:  # noqa: BLE001 — site injoignable : aucun bouton allumé plutôt qu'un faux choix
        mode = None
    return mode if mode in ("seul", "plusieurs") else None


@bp.get("/panel/sites/<int:site_id>")
@admin
def fiche(site_id):
    r = resume(site_id)
    if r is None:
        abort(404)
    if r["genre"] == "logiciel":
        ordres = get_db().execute("SELECT * FROM ordres WHERE site_id = ? AND qui != 'panel' ORDER BY id DESC LIMIT 30",
                                  (site_id,)).fetchall()
        return render_template("panel/fiche.html", s=r, dispo=None, graphe="", site=None, modules={},
                               catalogue=MODULES_SITE, a_la_carte=A_LA_CARTE, ordres=ordres, libelles=LIBELLES,
                               rubriques=ONGLETS_LOGICIEL, proxmox=None, verif=None, page="panel")
    from ..disponibilite import stats, svg
    dispo = stats(site_id)
    ligne = get_db().execute("SELECT * FROM sites WHERE id = ?", (site_id,)).fetchone() if site_id else None
    modules = modules_site(site_id)
    ordres = get_db().execute("SELECT * FROM ordres WHERE site_id = ? AND qui != 'panel' ORDER BY id DESC LIMIT 30",
                              (site_id,)).fetchall()
    mode_identite = _mode_identite(site_id, modules)
    proxmox = None
    try:
        from ..proxmox import contexte_fiche
        proxmox = contexte_fiche(site_id)
    except Exception:  # noqa: BLE001 — Proxmox ne doit jamais casser la fiche
        proxmox = {"erreur": "Proxmox injoignable."}
    verif = None
    g_ = get_db().execute("SELECT * FROM verifications WHERE site_id = ?", (site_id,)).fetchone()
    if g_:
        from ..verification import resume as bilan
        res = json.loads(g_["resultats"])
        verif = {"le": g_["le"], "res": res, **bilan(res)}
    return render_template("panel/fiche.html", s=r, dispo=dispo, graphe=svg(dispo["barres"]), site=ligne,
                           modules=modules, catalogue=MODULES_SITE, a_la_carte=A_LA_CARTE, ordres=ordres, libelles=LIBELLES,
                           rubriques=ONGLETS, proxmox=proxmox, verif=verif, page="panel", mode_identite=mode_identite)


@bp.get("/api/panel/sites/<int:site_id>/resume")
@admin
def api_resume(site_id):
    r = resume(site_id)
    if r is None:
        abort(404)
    return jsonify({"ok": True, "html": render_template("panel/_etat.html", s=r)})


@bp.get("/api/panel/sites/<int:site_id>/sauvegardes")
@admin
def api_sauvegardes(site_id):
    r = resume(site_id)
    if r is None:
        abort(404)
    return jsonify({"ok": True, "html": render_template("panel/_sauvegardes.html", s=r)})


# ------------------------------------------------------------------ actions groupées
@bp.post("/api/panel/tout")
@admin
def api_tout():
    action = str((request.get_json(silent=True) or {}).get("action") or "")
    if action not in ("mettre_a_jour", "sauvegarder"):
        return json_err("Action inconnue.", 422)
    lot = secrets.token_hex(4)
    lances, sautes, ids = [], [], []
    for sid in ids_sites():
        a = agent(sid)
        nom = (site_info(sid) or {"nom": "?"})["nom"]
        if a is None or a["revoque"]:
            continue
        if action == "sauvegarder" and est_logiciel(sid):
            continue      # un logiciel PC n'a pas de sauvegarde
        if not a["connecte"]:
            sautes.append(f"{nom} ({'éteint' if est_logiciel(sid) else 'agent déconnecté'})")
            continue
        if action == "mettre_a_jour" and en_maintenance(sid):
            sautes.append(f"{nom} (en maintenance)")
            continue
        try:
            ordonner(sid, action, par=qui(), lot=lot)
            lances.append(nom)
            ids.append({"id": sid, "nom": nom})
        except ValueError as exc:
            sautes.append(f"{nom} ({exc})")
    journaliser(qui(), f"{'Tout mettre à jour' if action == 'mettre_a_jour' else 'Tout sauvegarder'} : "
                       f"{len(lances)} site(s)" + (f", sautés : {', '.join(sautes)}" if sautes else ""))
    message = f"Lancé sur {len(lances)} site{'s' if len(lances) != 1 else ''}."
    if sautes:
        message += " Sautés : " + ", ".join(sautes) + "."
    return jsonify({"ok": True, "message": message, "lances": lances, "sautes": sautes, "sites": ids})


# ------------------------------------------------------------------ modules d'un site
@bp.put("/api/panel/sites/<int:site_id>/modules/<module>")
@admin
def api_module(site_id, module):
    if site_info(site_id) is None or module not in modules_site(site_id):
        return json_err("Ce site n'a pas ce module.", 404)
    d = request.get_json(silent=True) or {}
    if module not in A_LA_CARTE:
        if module != "identite" or not isinstance(d.get("options"), dict):
            return json_err("Ce module fait partie de la base : il est toujours là.", 422)
        d["actif"] = True     # Identité : seul son choix « Moi seul / Plusieurs personnes » change
    avant = get_db().execute("SELECT options FROM site_modules WHERE site_id = ? AND module = ?",
                             (site_id, module)).fetchone()
    # Sans « options » : on garde celles d'avant (allumer ou couper ne perd pas « Qui utilise ce site »).
    options = d["options"] if isinstance(d.get("options"), dict) else _json(avant["options"] if avant else "", {})
    if module == "identite" and options.get("mode", "plusieurs") not in ("seul", "plusieurs"):
        return json_err("Choix inconnu.", 422)
    get_db().execute("INSERT INTO site_modules (site_id, module, actif, options) VALUES (?, ?, ?, ?) "
                     "ON CONFLICT(site_id, module) DO UPDATE SET actif = excluded.actif, options = excluded.options",
                     (site_id, module, int(bool(d.get("actif"))), json.dumps(options)[:4000]))
    get_db().commit()
    quoi = f"module {module} {'allumé' if d.get('actif') else 'coupé'}"
    if module == "identite" and "mode" in options:
        quoi = "qui utilise ce site : " + ("moi seul" if options["mode"] == "seul" else "plusieurs personnes")
    journaliser(qui(), f"{site_info(site_id)['nom']} : {quoi}")
    return jsonify({"ok": True})


# ------------------------------------------------------------------ réglages du panel (Paramètres)
@bp.put("/api/panel/reglages")
@admin
def api_reglages():
    d = request.get_json(silent=True) or {}
    branche = str(d.get("branche") or "main").strip()
    if not RE_BRANCHE.match(branche):
        return json_err("Nom de branche invalide.", 422, champ="branche")
    try:
        garder = int(d.get("garder") if d.get("garder") is not None else 10)
    except (TypeError, ValueError):
        garder = 0
    if not 1 <= garder <= 100:
        return json_err("Entre 1 et 100 sauvegardes.", 422, champ="garder")
    ecrire_reglage("PANEL_BRANCHE", branche)
    ecrire_reglage("PANEL_SAUVEGARDES_GARDEES", str(garder))
    journaliser(qui(), f"Panel : branche suivie {branche}, {garder} sauvegardes gardées")
    return jsonify({"ok": True, "message": "Enregistré."})
