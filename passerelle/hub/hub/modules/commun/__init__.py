"""Interface commune (1.2) : le hub publie sous /commun/v1/ le thème Encre, le dessin de la page
Paramètres, le lanceur et les bandeaux. L'agent de chaque site en garde une copie, et le site la sert
depuis sa propre adresse (ça marche donc aussi quand le hub est en panne). Voir LISEZMOI.md.

Aussi ici : les relais des sites vers le hub (/api/site/v1/ : apparence du compte, liste « mes sites »)
et le passage du hub vers un site pour l'onglet Paramètres de la fiche (2.2). Le hub ne garde aucune
copie des réglages d'un site : il les lit et les écrit dans le site.
"""

from __future__ import annotations

import hashlib
import json
import logging
import mimetypes
import re
import threading
from dataclasses import dataclass, field
from pathlib import Path

import requests
from flask import Response, abort, current_app, jsonify, request

from ...db import get_db, journaliser
from ...identite import Visiteur, admin, connecte, visiteur
from ...outils import cfg, en_parallele, json_err, qui
from ...sites import site_visible
from ... import marque
from .. import Contrat, blueprint

log = logging.getLogger(__name__)
bp = blueprint("commun", __name__)

ICI = Path(__file__).resolve().parent
HUB = ICI.parent.parent                       # passerelle/hub/hub/
ENCRE = HUB / "static" / "encre"
SOURCES = HUB / "commun"                      # les fichiers propres à chaque version (v1/, v2/…)


@dataclass
class Version:
    """Une version de l'interface commune. fichiers : chemin servi → liste de sources mises bout à bout
    (Path, ou fonction qui rend des octets). Un changement qui casserait les sites devient une
    nouvelle version : l'ancienne reste servie telle quelle."""
    nom: str
    fichiers: dict = field(default_factory=dict)


def _marque_json() -> bytes:
    c = cfg()
    m1, m2 = marque.mots(c.NOM_SITE)
    from ..logos import logo_hub, svg_logo
    return json.dumps({"nom": c.NOM_SITE, "lettre": marque.lettre(c.NOM_SITE), "mots": [m1, m2],
                       "logo": svg_logo(logo_hub()), "hub": c.HUB_URL}, ensure_ascii=False).encode()


# commun.js est mis dans une fonction qui garde les vraies minuteries du navigateur : pages.js (« Changer de page sans
# attendre ») remplace celles de la page pour arrêter les scripts du SITE en partant, jamais ceux de l'interface commune.
GARDEES = ("setTimeout, setInterval, requestAnimationFrame, fetch, MutationObserver, IntersectionObserver, ResizeObserver, "
           "EventSource, WebSocket, BroadcastChannel")


def _portee_debut() -> bytes:
    return f"(({GARDEES}) => {{".encode()


def _portee_fin() -> bytes:
    return ("})(" + ", ".join(f"window.{n}" for n in GARDEES.split(", ")) + ");").encode()


def _v1() -> Version:
    d = SOURCES / "v1"
    f = {
        # Les deux lignes d'en-tête d'une page de site : commun.css et commun.js.
        "commun.css": [ENCRE / "polices.css", ENCRE / "encre.css", d / "anim.css", d / "rendu.css"],
        "commun.js": [_portee_debut, d / "tete.js", d / "integre.js", ENCRE / "encre.js", d / "anim.js", d / "gestes.js",
                      d / "rendu.js", d / "naviguer.js", d / "horsligne.js", d / "pages.js",
                      d / "demarrage.js", _portee_fin],
        # Séparés aussi : le hub, qui a déjà Encre, ne charge que le dessin commun.
        "rendu.css": [d / "rendu.css"],
        "rendu.js": [d / "rendu.js"],
        "anim.css": [d / "anim.css"],
        "anim.js": [d / "anim.js"],
        "gestes.js": [d / "gestes.js"],
        "naviguer.js": [d / "naviguer.js"],
        "integre.js": [d / "integre.js"],
        "icones.svg": [ENCRE / "icones.svg"],
        "marque.json": [_marque_json],
        "sw.js": [d / "sw.js"],
    }
    for p in sorted((ENCRE / "polices").glob("*.woff2")):
        f[f"polices/{p.name}"] = [p]
    return Version("v1", f)


VERSIONS: dict[str, callable] = {"v1": _v1}
DERNIERE = "v1"
RE_VERSION = re.compile(r"^v[0-9]{1,3}$")
RE_CHEMIN = re.compile(r"^[a-z0-9][a-z0-9._-]*(/[a-z0-9][a-z0-9._-]*)*$")

_verrou = threading.Lock()
_cache: dict[str, tuple] = {}   # version → (clé des sources, manifeste, contenus)


def _cle_sources(v: Version) -> tuple:
    cle = []
    for chemin, sources in v.fichiers.items():
        for s in sources:
            if isinstance(s, Path):
                st = s.stat()
                cle.append((chemin, str(s), st.st_mtime_ns, st.st_size))
            else:
                cle.append((chemin, s.__name__, hashlib.sha256(s()).hexdigest()))
    return tuple(cle)


def _construire(version: Version) -> tuple[dict, dict]:
    contenus: dict[str, bytes] = {}
    for chemin, sources in version.fichiers.items():
        morceaux = [s.read_bytes() if isinstance(s, Path) else s() for s in sources]
        sep = b"\n;\n" if chemin.endswith(".js") and len(morceaux) > 1 else b"\n"
        contenus[chemin] = sep.join(morceaux) if len(morceaux) > 1 else morceaux[0]
    # Chaque police est demandée avec le début de son empreinte : le navigateur la garde tant qu'elle ne change pas.
    for p in [c for c in contenus if c.endswith(".woff2")]:
        v = f"?v={hashlib.sha256(contenus[p]).hexdigest()[:16]}".encode()
        for dans, avant, apres in (("commun.css", b"url(", b")"), ("commun.js", f'"/commun/{version.nom}/'.encode(), b'"')):
            cible = avant + p.encode()
            contenus[dans] = contenus[dans].replace(cible + apres, cible + v + apres)
    fichiers = {c: {"sha256": hashlib.sha256(b).hexdigest(), "taille": len(b)} for c, b in sorted(contenus.items())}
    resume = "\n".join(f"{c}:{f['sha256']}" for c, f in fichiers.items())
    return {"format": 1, "version": version.nom, "empreinte": hashlib.sha256(resume.encode()).hexdigest()[:16],
            "fichiers": fichiers}, contenus


def manifeste(version: str) -> tuple[dict, dict] | None:
    """(manifeste, contenus) d'une version publiée ; None si elle n'existe pas. Recalculé quand
    une source change (une couleur changée dans encre.css → nouvelle empreinte → les agents copient)."""
    fabrique = VERSIONS.get(version)
    if fabrique is None:
        return None
    v = fabrique()
    cle = _cle_sources(v)
    with _verrou:
        deja = _cache.get(version)
        if deja and deja[0] == cle:
            return deja[1], deja[2]
        m, contenus = _construire(v)
        _cache[version] = (cle, m, contenus)
        return m, contenus


def empreintes() -> dict[str, str]:
    """Toutes les versions servies, avec leur empreinte (pour site.json)."""
    out = {}
    for nom in VERSIONS:
        try:
            out[nom] = manifeste(nom)[0]["empreinte"]
        except OSError:
            log.exception("Interface commune %s illisible", nom)
    return out


def _site_json(_site_id: int) -> dict:
    e = empreintes()
    # groupes.admins : le nom du groupe Authentik des admins (module Identité, « Plusieurs personnes »).
    return {"commun": {"version": DERNIERE, "empreinte": e.get(DERNIERE, ""), "versions": e},
            "groupes": {"admins": cfg().GROUPE_ADMINS}}


def _statut() -> list[str]:
    try:
        manifeste(DERNIERE)
        return []
    except OSError:
        return ["Interface commune : un fichier manque"]


CONTRAT = Contrat(
    id="commun", titre="Interface commune",
    description="Thème, Paramètres, lanceur et bandeaux servis à tous les sites (/commun/v1/).",
    site_json=_site_json, statut=_statut,
)

TYPES = {".js": "text/javascript; charset=utf-8", ".css": "text/css; charset=utf-8", ".json": "application/json",
         ".svg": "image/svg+xml", ".woff2": "font/woff2"}


@bp.get("/commun/<version>/manifeste.json")
def servir_manifeste(version):
    r = manifeste(version) if RE_VERSION.match(version) else None
    if r is None:
        abort(404)
    rep = jsonify(r[0])
    rep.headers["Cache-Control"] = "no-cache"
    return rep


@bp.get("/commun/<version>/<path:chemin>")
def servir(version, chemin):
    r = manifeste(version) if RE_VERSION.match(version) and RE_CHEMIN.match(chemin) else None
    if r is None or chemin not in r[1]:
        abort(404)
    m, contenus = r
    etiquette = m["fichiers"][chemin]["sha256"][:32]
    # « W/ » devant l'étiquette : une réponse compressée en route (aiguillage, Cloudflare). C'est le même fichier.
    if request.if_none_match.contains_weak(etiquette):
        return Response(status=304, headers={"ETag": f'"{etiquette}"'})
    ext = Path(chemin).suffix
    rep = Response(contenus[chemin], mimetype=None,
                   content_type=TYPES.get(ext) or mimetypes.guess_type(chemin)[0] or "application/octet-stream")
    rep.headers["ETag"] = f'"{etiquette}"'
    # Les pages du hub demandent « ?v=<empreinte du hub> » (l'empreinte compte commun/) : le fichier ne change
    # jamais pour cette adresse, donc cache long. Sans ça, chaque page revérifiait integre.js, rendu.css et
    # rendu.js à travers Authentik : très lent d'une page à l'autre dans l'appli « Mes sites » (Noë, 19/12/2026).
    # Pareil avec l'empreinte du fichier (les polices). Sans « ?v= » (l'agent) : toujours revérifier.
    demande = request.args.get("v", "")
    if demande == current_app.config.get("VERSION") or (len(demande) >= 12 and etiquette.startswith(demande)):
        rep.headers["Cache-Control"] = "public, max-age=31536000, immutable"
    else:
        rep.headers["Cache-Control"] = "no-cache"
    if ext == ".woff2":
        rep.headers["Access-Control-Allow-Origin"] = "*"
    return rep


# ------------------------------------------------------------------ lanceur (2.6)
def mes_sites(v: Visiteur, actuel: int | None = None) -> list[dict]:
    """Les sites que cette personne peut ouvrir (même filtre que l'accueil), le hub en premier."""
    c = cfg()
    out = [{"id": 0, "nom": c.NOM_SITE, "lien": c.HUB_URL + "/", "icone": "home", "description": "Tous mes sites",
            "actuel": actuel == 0}]
    lignes = get_db().execute("SELECT * FROM sites ORDER BY categorie = '', categorie, ordre, nom").fetchall()
    for s in lignes:
        if site_visible(s, v) and s["lien"]:
            out.append({"id": s["id"], "nom": s["nom"], "lien": s["lien"], "icone": s["icone"] or "compass",
                        "description": s["description"], "categorie": s["categorie"], "actuel": s["id"] == actuel})
    return out


@bp.get("/api/lanceur")
@connecte
def lanceur_hub():
    return jsonify({"ok": True, "sites": mes_sites(visiteur(), actuel=0)})


# ------------------------------------------------------------------ relais des sites (jeton du site)
def _agent_appelant():
    from ..agents import agent_du_jeton
    a = agent_du_jeton()
    if a is None or a["revoque"]:
        abort(401)
    return a


def _personne() -> Visiteur:
    """La personne pour qui le site relaie : le kit l'a lue dans les en-têtes Authentik qu'il a vérifiés
    (sa clé), et la passe ici. Jamais d'adresse e-mail dans l'adresse (journaux)."""
    email = request.headers.get("X-Passerelle-Pour", "").strip()
    if not email or "@" not in email or len(email) > 200:
        abort(422)
    groupes = [g for g in request.headers.get("X-Passerelle-Groupes", "").split("|") if g][:50]
    # Les groupes viennent d'Authentik (la copie du hub), pas de la parole du site : un site piraté ne peut pas se
    # dire administrateur. Sans copie (hub tout neuf, Authentik jamais lu), on garde ce que dit le site.
    from ..comptes import groupes_connus
    connus = groupes_connus(email)
    if connus is not None:
        groupes = connus
    return Visiteur(email=email, nom="", username="", groupes=groupes, admin=cfg().GROUPE_ADMINS in groupes)


@bp.get("/api/site/v1/mes-sites")
def relais_mes_sites():
    a = _agent_appelant()
    return jsonify({"ok": True, "sites": mes_sites(_personne(), actuel=a["site_id"])})


@bp.get("/api/site/v1/apparence")
def relais_apparence_lire():
    a = _agent_appelant()
    from ..apparence import lire_pour
    from ..barre import lire_pour as barre_de
    email = _personne().email
    return jsonify({"ok": True, "apparence": lire_pour(email), "barre": barre_de(email, a["site_id"])})


@bp.put("/api/site/v1/apparence")
def relais_apparence_ecrire():
    a = _agent_appelant()
    d = request.get_json(silent=True)
    d = d if isinstance(d, dict) else {}
    if "barre" in d:        # « Ma barre du bas » de ce site : même relais du kit, rien à changer dans les sites
        from ..barre import enregistrer_pour as garder_barre
        err = garder_barre(_personne().email, a["site_id"], d["barre"])
        return json_err(err, 422) if err else jsonify({"ok": True})
    from ..apparence import enregistrer_pour
    err = enregistrer_pour(_personne().email, d)
    return json_err(err, 422) if err else jsonify({"ok": True})


# Outil MCP commun « site » (kits) : l'état vu par le hub, et les deux actions lourdes passées à l'agent.
ACTIONS_MCP = {"mettre_a_jour": "Mise à jour", "revenir": "Retour à la version précédente", "chercher_maj": "Recherche"}


@bp.get("/api/site/v1/etat")
def relais_etat():
    a = _agent_appelant()
    def lire(cle, defaut):
        try:
            return json.loads(a[cle] or "")
        except ValueError:
            return defaut
    sauv = lire("sauvegardes", [])
    ordres = get_db().execute("SELECT id, action, etat, message, qui, cree_le FROM ordres WHERE site_id = ? "
                              "AND action IN ('mettre_a_jour', 'revenir', 'restaurer', 'sauvegarder', 'redemarrer') "
                              "ORDER BY id DESC LIMIT 5", (a["site_id"],)).fetchall()
    maj = lire("maj_dispo", {})
    return jsonify({"ok": True, "agent": {"version": a["version"], "connecte": bool(a["connecte"]), "vu_le": a["vu_le"]},
                    "etat": lire("etat", {}),
                    "nouvelle_version": {k: maj.get(k) for k in ("nombre", "version", "commits") if k in maj},
                    "derniere_sauvegarde": sauv[0] if sauv else None,
                    "dernieres_actions": [dict(o) for o in ordres]})


@bp.post("/api/site/v1/ordres")
def relais_ordre():
    """Claude (outil « site » du kit) demande une action lourde : seulement un admin, seulement ces actions."""
    a = _agent_appelant()
    p = _personne()
    if not p.admin:
        return json_err("Réservé aux administrateurs.", 403)
    action = str((request.get_json(silent=True) or {}).get("action") or "")
    if action not in ACTIONS_MCP:
        return json_err("Action refusée.", 422)
    from ..agents import agent, ordonner, site_info
    # « via » : depuis la page Mise à jour du site lui-même, ou par Claude (outil « site »).
    depuis_site = (request.get_json(silent=True) or {}).get("via") == "site"
    par = p.email if depuis_site else f"Claude ({p.email})"
    if depuis_site and action != "chercher_maj":
        from ..maj import _etat_agent
        if not agent(a["site_id"])["connecte"]:
            return json_err("L'agent de ce site ne répond pas : regarde dans le conteneur (systemctl status passerelle-agent).", 409)
        if _etat_agent(agent(a["site_id"]))["maj"]["etat"] in ("en_attente", "en_cours"):
            return json_err("Une mise à jour est déjà en cours.", 409)
    try:
        oid = ordonner(a["site_id"], action, par=par)
    except ValueError as e:
        return json_err(str(e), 409)
    nom = (site_info(a["site_id"]) or {}).get("nom", "?")
    journaliser(par, f"{nom} : {ACTIONS_MCP[action].lower()} demandée " + ("depuis le site" if depuis_site else "par Claude"))
    return jsonify({"ok": True, "ordre": oid, "message": f"{ACTIONS_MCP[action]} demandée : l'agent la fait dans "
                                                         "les secondes qui viennent (sauvegarde avant)."})


# ------------------------------------------------------------------ les kits à télécharger (1.9)
KIT_AUTH = Path(__file__).resolve().parents[2] / "static" / "kit"
FICHIERS_KIT = {
    "python": {"passerelle_kit.py": "python/passerelle_kit.py", "LISEZMOI.md": "python/LISEZMOI.md",
               "passerelle_auth.py": None, "cas.json": "cas.json", "tester.py": "tester.py"},
    "node": {"passerelle-kit.ts": "node/passerelle-kit.ts", "LISEZMOI.md": "node/LISEZMOI.md",
             "passerelle-auth.ts": None, "cas.json": "cas.json", "tester.py": "tester.py"},
}


def dossier_kits() -> Path:
    import os
    env = os.environ.get("KITS_DIR")
    if env:
        return Path(env)
    image = Path("/app/kits")
    return image if image.is_dir() else Path(__file__).resolve().parents[4] / "kits"


# Ce que l'agent de chaque site recopie dans le code du site à chaque mise à jour (agent kit.go, 16/12/2026).
KIT_SUIVI = {"python": ("passerelle_kit.py", "passerelle_auth.py"), "node": ("passerelle-kit.ts", "passerelle-auth.ts")}


def _chemin_kit(langage: str, fichier: str) -> Path:
    rel = FICHIERS_KIT[langage][fichier]
    return (KIT_AUTH / fichier) if rel is None else dossier_kits() / rel


def manifeste_kit() -> dict:
    import hashlib
    import re
    fichiers = {}
    for lg, noms in KIT_SUIVI.items():
        for f in noms:
            fichiers[f"{lg}/{f}"] = hashlib.sha256(_chemin_kit(lg, f).read_bytes()).hexdigest()
    m = re.search(r'^VERSION_KIT = "([0-9.]+)"', _chemin_kit("python", "passerelle_kit.py").read_text(encoding="utf-8"), re.M)
    return {"format": 1, "version": m.group(1) if m else "0.0.0", "fichiers": fichiers}


@bp.get("/kit/<langage>/manifeste.json")
def kit_manifeste(langage):
    """Les empreintes du kit (les deux langages), lues par les agents. Sous /kit/<langage>/ : déjà ouvert."""
    if langage not in FICHIERS_KIT:
        abort(404)
    try:
        return jsonify(manifeste_kit()), 200, {"Cache-Control": "no-cache"}
    except OSError:
        abort(404)


@bp.get("/kit/<langage>/<fichier>")
def kit_fichier(langage, fichier):
    """Le kit d'un langage, fichier par fichier (l'ancien kit reste sur /static/kit/)."""
    rel = FICHIERS_KIT.get(langage, {})
    if fichier not in rel:
        abort(404)
    chemin = (KIT_AUTH / fichier) if rel[fichier] is None else dossier_kits() / rel[fichier]
    try:
        contenu = chemin.read_bytes()
    except OSError:
        abort(404)
    return Response(contenu, mimetype="text/plain; charset=utf-8",
                    headers={"Cache-Control": "no-cache", "Content-Disposition": f'inline; filename="{fichier}"'})


# ------------------------------------------------------------------ fiche → site (2.2)
def appeler_site(site_id: int, methode: str, chemin: str, corps=None, delai: float = 6):
    """Appelle le kit d'un site par son adresse locale, avec le jeton du site (ARCHITECTURE §7).
    Rend (code, json). Lève RuntimeError avec un message lisible si le site ne répond pas."""
    from ..agents import agent, site_info
    info, a = site_info(site_id), agent(site_id)
    if not info or not info.get("cible"):
        raise RuntimeError("Ce site n'a pas d'adresse locale.")
    if not a or a["revoque"] or not a["jeton"]:
        raise RuntimeError("Branche d'abord l'agent de ce site (onglet Clé).")
    try:
        r = requests.request(methode, info["cible"].rstrip("/") + chemin, json=corps, timeout=delai,
                             headers={"Authorization": f"Bearer {a['jeton']}", "Accept": "application/json"},
                             allow_redirects=False)
    except requests.RequestException:
        raise RuntimeError("Le site ne répond pas.") from None
    try:
        d = r.json()
    except ValueError:
        if r.status_code == 404:
            raise RuntimeError("Ce site n'a pas encore le kit de l'étape 3 (pas de Paramètres communs).") from None
        raise RuntimeError(f"Réponse illisible du site ({r.status_code}).") from None
    return r.status_code, d


def demander_a_tous(site_ids: list[int], chemin, delai: float = 5):
    """GET chemin (texte, ou fonction(site_id)) chez plusieurs sites en même temps : rend (site_id, json) à mesure des
    réponses. Un site qui ne répond pas (ou mal) est sauté et ne retarde pas les autres."""
    def un(site_id):
        try:
            return appeler_site(site_id, "GET", chemin(site_id) if callable(chemin) else chemin, delai=delai)
        except RuntimeError:
            return 0, {}
    for site_id, (code, d) in en_parallele(site_ids, un, delai * 2, (0, {})):
        if code == 200 and isinstance(d, dict):
            yield site_id, d


# Ce que le hub lit dans une section déclarée par un site. « html » et « charger » (réservés aux sections
# communes) n'y sont pas : un site piraté ne doit rien pouvoir exécuter dans le hub.
CLES_SECTION = {"id", "titre", "icone", "sous", "intro", "aide", "ordre", "groupe", "libre", "admin", "reglages", "module"}
RE_NOM = re.compile(r"[^\w-]")


def nettoyer_contrat(d):
    """Les noms d'icône et les identifiants d'un contrat : lettres, chiffres, tirets (ils vont dans la page)."""
    if not isinstance(d, dict) or not isinstance(d.get("sections"), list):
        return d
    sections = []
    for s in d["sections"]:
        if not isinstance(s, dict):
            continue
        s = {k: v for k, v in s.items() if k in CLES_SECTION}
        for k in ("id", "icone"):
            if k in s:
                s[k] = RE_NOM.sub("", str(s[k] or ""))
        if "reglages" in s:
            s["reglages"] = [r for r in s["reglages"] or [] if isinstance(r, dict)] if isinstance(s["reglages"], list) else []
        sections.append(s)
    return {**d, "sections": sections}


@bp.get("/api/panel/sites/<int:site_id>/commun/contrat")
@admin
def fiche_contrat(site_id):
    try:
        code, d = appeler_site(site_id, "GET", "/api/commun/contrat")
    except RuntimeError as e:
        return json_err(str(e), 502)
    return jsonify(nettoyer_contrat(d)), code


@bp.put("/api/panel/sites/<int:site_id>/commun/reglages")
@admin
def fiche_reglages(site_id):
    corps = request.get_json(silent=True)
    if not isinstance(corps, dict):
        return json_err("Réglages illisibles.", 422)
    try:
        code, d = appeler_site(site_id, "PUT", "/api/commun/reglages", corps)
    except RuntimeError as e:
        return json_err(str(e), 502)
    if code == 200:
        from ..agents import site_info
        nom = (site_info(site_id) or {"nom": f"site {site_id}"})["nom"]
        journaliser(qui(), f"{nom} : réglages changés ({', '.join(sorted(corps.get('valeurs') or {}))})")
    return jsonify(d), code


@bp.get("/api/panel/sites/<int:site_id>/commun/<any(erreurs, nouveautes, evenements):quoi>")
@admin
def fiche_lire(site_id, quoi):
    try:
        code, d = appeler_site(site_id, "GET", f"/api/commun/{quoi}")
    except RuntimeError as e:
        return json_err(str(e), 502)
    return jsonify(d), code
