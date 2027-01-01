"""Sites : ajouter, modifier, supprimer un site, et le tenir à jour dans Authentik
(une application + un fournisseur proxy par site, voir ../../sites.py)."""

from __future__ import annotations

import time

import requests
import urllib3
from flask import abort, jsonify, redirect, render_template, request

from ...authentik import AuthentikErreur
from ...db import get_db, journaliser
from ...identite import admin
from ...outils import ak, cfg, json_err, qui
from ...sites import ICONES, Site, Synchro, est_ip_privee, lire_formulaire, normaliser_cible, site_visible
from .. import Contrat, blueprint
from ..statut import surveillance

bp = blueprint("sites", __name__)
urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

SCHEMA = """
CREATE TABLE IF NOT EXISTS sites (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    nom             TEXT NOT NULL,
    sous_domaine    TEXT NOT NULL UNIQUE,      -- "recettes" -> recettes.DOMAINE ; "" = lien externe
    cible           TEXT NOT NULL DEFAULT '',  -- http://192.168.1.20:8080 (site protégé)
    lien            TEXT NOT NULL DEFAULT '',  -- adresse ouverte au clic
    description     TEXT NOT NULL DEFAULT '',
    icone           TEXT NOT NULL DEFAULT 'compass',
    categorie       TEXT NOT NULL DEFAULT '',
    acces           TEXT NOT NULL DEFAULT 'membres',   -- membres | admins
    groupes         TEXT NOT NULL DEFAULT '',  -- "famille,amis" : réservé à ces groupes (et aux admins)
    chemins_publics TEXT NOT NULL DEFAULT '',  -- un chemin par ligne, ouverts sans connexion
    type            TEXT NOT NULL DEFAULT 'protege',   -- protege (Authentik) | lien (simple lien)
    sans_agent      INTEGER NOT NULL DEFAULT 0,        -- 1 : protégé, jamais d'agent (le panel ne le gère pas)
    logo            TEXT NOT NULL DEFAULT '',          -- logo dessiné par le hub (JSON, module logos)
    ordre           INTEGER NOT NULL DEFAULT 0,
    ak_provider     INTEGER,
    ak_app_slug     TEXT,
    cree_le         TEXT NOT NULL DEFAULT (datetime('now'))
);
"""


def migrer(db) -> None:
    colonnes = {c["name"] for c in db.execute("PRAGMA table_info(sites)")}
    if "groupes" not in colonnes:  # base créée avant l'accès par groupes
        db.execute("ALTER TABLE sites ADD COLUMN groupes TEXT NOT NULL DEFAULT ''")
    if "sans_agent" not in colonnes:   # 17/12/2026 : « Protégé, sans agent » (jamais géré par le panel)
        db.execute("ALTER TABLE sites ADD COLUMN sans_agent INTEGER NOT NULL DEFAULT 0")
    if "logo" not in colonnes:         # 18/12/2026 : logo dessiné par le hub (module logos)
        db.execute("ALTER TABLE sites ADD COLUMN logo TEXT NOT NULL DEFAULT ''")


def _raccourcis(v) -> list[dict]:
    r = []
    if v.admin:
        r += [{"titre": "Ajouter un site", "sous": "Nom, sous-domaine, IP:port", "icone": "plus",
               "mots": "nouveau creer site", "href": "/admin/sites/nouveau"},
              {"titre": "Sites", "sous": "Gérer les sites", "icone": "grid", "href": "/admin/sites"}]
    for s in get_db().execute("SELECT * FROM sites ORDER BY nom"):
        if site_visible(s, v):
            r.append({"groupe": "Sites", "titre": s["nom"], "sous": s["description"] or s["lien"],
                      "icone": s["icone"], "href": s["lien"]})
    return r


CONTRAT = Contrat(
    id="sites", titre="Sites", js=True,
    description="La liste des sites et leur place dans Authentik.",
    raccourcis=_raccourcis, schema=SCHEMA, migrer=migrer,
)


def synchro() -> Synchro:
    c = cfg()
    return Synchro(ak(), c.DOMAINE, c.GROUPE_ADMINS, c.DUREE_SESSION)


def _categories() -> list[str]:
    return [r[0] for r in get_db().execute(
        "SELECT DISTINCT categorie FROM sites WHERE categorie != '' ORDER BY categorie")]


# ------------------------------------------------------------------ pages
@bp.get("/admin/sites")
@admin
def liste():
    lignes = get_db().execute("SELECT * FROM sites WHERE type != 'logiciel' "
                              "ORDER BY categorie = '', categorie, ordre, nom").fetchall()
    return render_template("sites/liste.html", sites=lignes, page="sites", rubrique="panel",
                           sante=surveillance.etats(get_db()))


@bp.get("/api/sites/etat")
@admin
def api_etat():
    """Les sites en place dans Authentik. Demandé par la page une fois affichée : elle n'attend plus Authentik."""
    try:
        etat = synchro().etat()
    except AuthentikErreur as exc:
        return json_err(str(exc), 502)
    return jsonify({"ok": True, "actifs": [s["id"] for s in get_db().execute(
        "SELECT id, ak_provider FROM sites WHERE type = 'protege'") if etat.get(s["ak_provider"])]})


@bp.get("/admin/sites/nouveau")
@admin
def nouveau():
    """Une seule page pour créer un site, quel que soit son type (Noë, 18/12/2026) : /panel/nouveau."""
    return redirect("/panel/nouveau" + (f"?{request.query_string.decode()}" if request.query_string else ""))


@bp.get("/admin/sites/<int:site_id>")
@admin
def modifier(site_id):
    from ..logos import logo_site
    ligne = get_db().execute("SELECT * FROM sites WHERE id=?", (site_id,)).fetchone()
    if not ligne:
        abort(404)
    return render_template("sites/formulaire.html", site=Site.depuis_ligne(ligne), site_id=site_id, icones=ICONES,
                           sans_agent=bool(ligne["sans_agent"]), categories=_categories(), page="sites", rubrique="panel",
                           logo=logo_site(ligne))


# ------------------------------------------------------------------ API (admins)
@bp.post("/api/sites")
@admin
def api_creer():
    return _enregistrer(None)


@bp.put("/api/sites/<int:site_id>")
@admin
def api_modifier(site_id):
    return _enregistrer(site_id)


def _enregistrer(site_id: int | None):
    d = request.get_json(silent=True) or {}
    corps, code = enregistrer(d, site_id)
    # À la création (page « Nouveau site ») : « Moi et ces personnes » → mêmes droits que la page Personnes.
    if code == 200 and site_id is None and d.get("type") != "lien" and isinstance(d.get("personnes"), list):
        pks = [int(x) for x in d["personnes"][:10] if str(x).isdigit()]
        if pks:
            from ..acces import appliquer
            try:
                appliquer(corps["id"], pks)
            except Exception as exc:  # noqa: BLE001 — le site est créé ; l'accès se règle ensuite dans Personnes
                journaliser(qui(), f"site {corps['id']} : personnes pas ajoutées ({exc})")
    return jsonify(corps), code


# Ce qu'Authentik connaît d'un site (sites.Synchro) : le reste (logo, icône, ordre) ne vit que dans le hub.
CHAMPS_FOURNISSEUR = ("nom", "sous_domaine", "cible", "chemins_publics")
CHAMPS_APPLI = ("description", "categorie")
CHAMPS_ACCES = ("acces", "groupes")


def enregistrer(form: dict, site_id: int | None = None, essai: bool = False) -> tuple[dict, int]:
    """Crée ou modifie un site (base du hub + Authentik). Rend (réponse JSON, code HTTP).
    Sert au formulaire « Ajouter un site », à l'assistant « Nouveau site » du panel et à Claude (mcp/gerer.py).
    essai : tout est vérifié, rien n'est écrit (ni dans le hub, ni dans Authentik)."""
    def err(message, code, **extra):
        return {"ok": False, "message": message, **extra}, code

    c = cfg()
    db = get_db()
    ancien = None
    if site_id is not None:
        ancien = db.execute("SELECT * FROM sites WHERE id=?", (site_id,)).fetchone()
        if not ancien:
            return err("Ce site n'existe plus.", 404)
    sans_agent = form.get("type") == "seul"      # « Protégé, sans agent » : protégé comme les autres
    s = lire_formulaire({**form, "type": "protege"} if sans_agent else form, c.DOMAINE)
    if s.type == "protege" and not s.erreurs.get("sous_domaine"):
        double = db.execute("SELECT id FROM sites WHERE sous_domaine=? AND id IS NOT ?",
                            (s.sous_domaine, site_id)).fetchone()
        if double:
            s.erreurs["sous_domaine"] = "Un autre site utilise déjà ce sous-domaine."
    if s.erreurs:
        return err("Il manque quelque chose dans le formulaire.", 422, erreurs=s.erreurs)
    if essai:
        return {"ok": True, "message": "Tout est bon.", "id": site_id, "lien": s.lien}, 200
    if isinstance(form.get("logo"), dict) and form["logo"].get("symbole") not in (None, "", "lettre"):
        from ... import logos
        s.icone = logos.icone_menu(form["logo"])     # l'icône du menu suit le symbole du logo
    if s.type == "lien":
        # Un simple lien n'a pas de sous-domaine propre : on garde une clé unique.
        s.sous_domaine = (ancien["sous_domaine"] if ancien and ancien["type"] == "lien"
                          else f"lien-{int(time.time() * 1000)}")

    prov, slug = (ancien["ak_provider"], ancien["ak_app_slug"]) if ancien else (None, None)
    # Authentik est lent (chaque changement du fournisseur reconfigure l'avant-poste) : on ne lui parle que si ce
    # qu'il connaît change. Logo, icône et ordre restent dans le hub : enregistrés tout de suite (Noë, 19/12/2026).
    pareil = lambda champs: all(str(ancien[k] or "") == str(getattr(s, k) or "") for k in champs)  # noqa: E731
    deja_la = bool(ancien and ancien["type"] == "protege" and s.type == "protege" and prov and slug)
    rien_pour_ak = deja_la and pareil(CHAMPS_FOURNISSEUR + CHAMPS_APPLI + CHAMPS_ACCES)
    seulement_appli = deja_la and not rien_pour_ak and pareil(CHAMPS_FOURNISSEUR + CHAMPS_ACCES)
    from ..agents import agent, oublier, poser_cle_du_nouveau_nom, retirer_cle_de_l_ancien_nom, revoquer
    a = agent(site_id) if ancien else None
    debrancher = a is not None and (sans_agent or s.type == "lien")
    renomme = bool(ancien and s.type == "protege" and ancien["sous_domaine"] != s.sous_domaine)
    try:
        sy = synchro()
        if debrancher and s.type == "protege" and a["cle_active"] and not a["revoque"]:
            # « Sans agent » : la clé commune est remise dans Authentik AVANT tout le reste. L'agent, lui, garde sa
            # ligne « révoqué » jusqu'à ce qu'il soit venu chercher un site.json qui accepte cette clé (agents.config) :
            # l'effacer tout de suite laisserait le site refuser tout le monde.
            revoquer(site_id)
            a = agent(site_id)
        if renomme:
            poser_cle_du_nouveau_nom(site_id, s.sous_domaine)    # l'ancienne reste tant que tout n'a pas réussi
        if rien_pour_ak:
            pass
        elif seulement_appli:
            sy.modifier_appli(prov, slug, s)       # description ou rubrique : l'application seule, pas l'avant-poste
        elif s.type == "protege":
            prov, slug = sy.modifier(prov, slug, s) if (prov or slug) else sy.creer(s)
        elif prov or slug:
            sy.supprimer(prov, slug)
            prov, slug = None, None
        if renomme:
            retirer_cle_de_l_ancien_nom(site_id, ancien["sous_domaine"])
    except AuthentikErreur as exc:
        return err(str(exc), 502)

    # Plus d'agent (« sans agent » ou simple lien) : plus jamais de « Brancher l'agent » ni d'alerte (Noë, 17/12/2026).
    if debrancher:
        if a["revoque"] != 1 or s.type == "lien":
            oublier(site_id)
        journaliser(qui(), f"{s.nom} : agent débranché (site sans agent)")

    valeurs = (s.nom, s.sous_domaine, s.cible, s.lien, s.description, s.icone, s.categorie, s.acces,
               s.groupes, s.chemins_publics, s.type, s.ordre, prov, slug, int(sans_agent))
    if ancien:
        db.execute("UPDATE sites SET nom=?, sous_domaine=?, cible=?, lien=?, description=?, icone=?, categorie=?, "
                   "acces=?, groupes=?, chemins_publics=?, type=?, ordre=?, ak_provider=?, ak_app_slug=?, sans_agent=? "
                   "WHERE id=?", (*valeurs, site_id))
        journaliser(qui(), f"a modifié le site {s.nom}")
    else:
        cur = db.execute("INSERT INTO sites (nom, sous_domaine, cible, lien, description, icone, categorie, acces, "
                         "groupes, chemins_publics, type, ordre, ak_provider, ak_app_slug, sans_agent) "
                         "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)", valeurs)
        site_id = cur.lastrowid
        journaliser(qui(), f"a ajouté le site {s.nom}")
    if "logo" in form or not ancien:                  # logo dessiné par le hub (module logos)
        from ..logos import enregistrer_site
        enregistrer_site(site_id, form.get("logo"), s.nom)
    db.commit()
    message = f"« {s.nom} » est enregistré."
    if s.type == "protege":
        message += f" Il répond sur {s.lien} (compte une minute le temps qu'Authentik le prenne en compte)."
    return {"ok": True, "message": message, "id": site_id, "lien": s.lien}, 200


@bp.delete("/api/sites/<int:site_id>")
@admin
def api_supprimer(site_id):
    db = get_db()
    ligne = db.execute("SELECT * FROM sites WHERE id=?", (site_id,)).fetchone()
    if not ligne:
        return json_err("Ce site n'existe plus.", 404)
    try:
        synchro().supprimer(ligne["ak_provider"], ligne["ak_app_slug"])
    except AuthentikErreur as exc:
        return json_err(str(exc), 502)
    from ..agents import oublier
    oublier(site_id)
    nettoyer(db, site_id)
    db.execute("DELETE FROM sites WHERE id=?", (site_id,))
    db.commit()
    journaliser(qui(), f"a supprimé le site {ligne['nom']}")
    return jsonify({"ok": True, "message": f"« {ligne['nom']} » est supprimé (de la page et d'Authentik)."})


def nettoyer(db, site_id: int) -> None:
    """Le site est supprimé : tout ce que les modules gardaient sur lui part aussi (toute table qui a
    une colonne site_id : modules allumés, maintenance, erreurs, nouveautés, idées, vérification…)."""
    for (table,) in db.execute("SELECT name FROM sqlite_master WHERE type = 'table'").fetchall():
        if table.startswith("sqlite_"):
            continue
        colonnes = {c["name"] for c in db.execute(f'PRAGMA table_info("{table}")')}
        if "site_id" in colonnes:
            db.execute(f'DELETE FROM "{table}" WHERE site_id = ?', (site_id,))


@bp.post("/api/sites/<int:site_id>/reparer")
@admin
def api_reparer(site_id):
    db = get_db()
    ligne = db.execute("SELECT * FROM sites WHERE id=?", (site_id,)).fetchone()
    if not ligne or ligne["type"] != "protege":
        return json_err("Rien à réparer pour ce site.", 404)
    try:
        prov, slug = synchro().modifier(ligne["ak_provider"], ligne["ak_app_slug"], Site.depuis_ligne(ligne))
    except AuthentikErreur as exc:
        return json_err(str(exc), 502)
    db.execute("UPDATE sites SET ak_provider=?, ak_app_slug=? WHERE id=?", (prov, slug, site_id))
    db.commit()
    journaliser(qui(), f"a réparé le site {ligne['nom']}")
    return jsonify({"ok": True, "message": f"« {ligne['nom']} » est de nouveau en place dans Authentik."})


@bp.post("/api/sites/tester")
@admin
def api_tester():
    cible = normaliser_cible((request.get_json(silent=True) or {}).get("cible", ""))
    if not cible:
        return json_err("Écris d'abord l'IP et le port, par exemple 192.168.1.20:8080.")
    try:
        r = requests.get(cible, timeout=4, allow_redirects=False, verify=False)
        conseil = "" if est_ip_privee(cible) else " Attention : ce n'est pas une adresse du réseau local."
        return jsonify({"ok": True, "message": f"Le site répond (code {r.status_code}).{conseil}"})
    except requests.RequestException as exc:
        return json_err(f"La passerelle n'arrive pas à joindre {cible} ({exc.__class__.__name__}). "
                        "Vérifie l'IP, le port, et le pare-feu du LXC du site.")
