"""Le MCP du hub (panel, MCP façon A) : un connecteur Claude pour le panel lui-même, avec UN seul outil
« sites » (liste, état, erreurs, vérification, mises à jour…). Chaque site a son propre connecteur (kit,
outil « site ») ; celui-ci sert à tout voir d'un coup et à agir sans ouvrir le hub.

Lien à coller dans Claude : https://<domaine>/api/mcp. Même guichet OAuth que les sites
(passerelle_auth, docs/mcp-oauth.md) : la personne connectée au hub dit « Autoriser », rien à régler
dans Authentik. Réservé aux admins. Actions lourdes : confirm="OUI", et elles passent par l'agent comme
un clic dans le panel (sauvegarde avant, retour tout seul si le site ne répond plus).
"""

from __future__ import annotations

import json
import logging
import os
import secrets
import sys
import time
import traceback
from pathlib import Path

from flask import Response, jsonify, request

from ...authentik import AuthentikErreur
from ...db import get_db, journaliser
from ...identite import admin, visiteur
from ...outils import cfg, lire_json
from .. import Contrat, Section, blueprint

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "static" / "kit"))
import passerelle_auth as pa  # noqa: E402

log = logging.getLogger(__name__)
bp = blueprint("mcp", __name__)
VERSIONS = ("2025-06-18", "2025-03-26", "2024-11-05")

ACTIONS = ["liste", "etat", "erreurs", "verifier", "chercher_maj", "redemarrer", "mettre_a_jour",
           "revenir", "maj_agent", "disque", "reparer", "reglages", "creer", "modifier"]
LOURDES = {"redemarrer", "mettre_a_jour", "revenir", "maj_agent"}
OUTIL = {"name": "sites", "description": "Le panel de tous les sites : liste, etat, erreurs, verifier (charte), "
         "chercher_maj, redemarrer, mettre_a_jour, revenir, maj_agent. site = nom ou numéro ; "
         "0 ou « passerelle » = le hub lui-même (les agents se mettent à jour seuls après lui). redemarrer, "
         "mettre_a_jour, revenir, maj_agent : confirm=\"OUI\". disque = place sur le disque du hub et ce qui peut "
         "partir (ne change rien). reparer = faire ce ménage : montre d'abord disque à Noë, puis mesure, choix et "
         "confirm=\"OUI\". reglages = les réglages d'un site (sans site : tous, liens compris). creer, modifier : "
         "champs ; sans confirm, rien ne change et tu reçois un apercu à montrer à Noë ; après son oui, la même demande "
         "avec apercu et confirm=\"OUI\". Beaucoup de sites n'ont pas besoin d'agent (type seul) : ne pas en réclamer.",
         "inputSchema": {"type": "object", "properties": {
             "action": {"type": "string", "enum": ACTIONS}, "site": {"type": "string"},
             "confirm": {"type": "string"},
             "mesure": {"type": "string", "description": "reparer : le numéro donné par disque"},
             "choix": {"type": "array", "items": {"type": "string"}, "description": "reparer : les id à faire"},
             "apercu": {"type": "string", "description": "creer, modifier : le numéro reçu"},
             "champs": {"type": "object", "description": "Seulement ce qui change. type : seul (protégé sans agent, par "
                        "défaut), protege (avec agent), lien. nom, sous_domaine, cible (IP:port), lien (type lien), "
                        "description, categorie, logo, ordre, personnes (noms ou e-mails ; [] = Noë seul), "
                        "chemins_ouverts (liste complète des adresses sans connexion : risqué). creer avec agent : aussi "
                        "langage (python, node), code (neuf, existant), depot, dossier, service, utilisateur, branche"}},
             "required": ["action"]}}


# Ce que Claude peut faire avec l'outil « sites », montré par Commun.claude (même écran que les sites).
CAPACITES = [
    {"titre": "Voir la liste de tes sites", "genre": "lire"},
    {"titre": "Voir l'état d'un site", "genre": "lire"},
    {"titre": "Lire les erreurs d'un site", "genre": "lire"},
    {"titre": "Vérifier un site (charte)", "genre": "lire"},
    {"titre": "Lire les réglages d'un site", "genre": "lire"},
    {"titre": "Chercher les mises à jour", "genre": "lire"},
    {"titre": "Voir ce qui remplit le disque de la Passerelle", "genre": "lire"},
    {"titre": "Ajouter un site, avec ou sans agent, après ton accord", "genre": "modifier"},
    {"titre": "Modifier les réglages d'un site, après ton accord", "genre": "modifier"},
    {"titre": "Réparer : faire le ménage du disque, après ton accord", "genre": "modifier"},
    {"titre": "Redémarrer un site, après ton accord", "genre": "modifier"},
    {"titre": "Mettre à jour un site, après ton accord", "genre": "modifier"},
    {"titre": "Revenir à la version d'avant, après ton accord", "genre": "modifier"},
    {"titre": "Mettre à jour le hub lui-même, après ton accord", "genre": "modifier"},
    {"titre": "Mettre à jour l'agent d'un site, après ton accord", "genre": "modifier"},
]


class ErreurOutil(Exception):
    pass


def _preparer() -> None:
    """Clé du guichet tirée une fois et gardée dans les données du hub ; mêmes réglages que dans un site."""
    c = cfg()
    os.environ.setdefault("PASSERELLE_GROUPE_ADMINS", c.GROUPE_ADMINS)
    os.environ.setdefault("PASSERELLE_MCP_POUR", "admins")
    dossier = Path(c.DATA_DIR)
    os.environ.setdefault("PASSERELLE_MCP_FICHIER", str(dossier / "mcp-oauth.json"))
    if not os.environ.get("PASSERELLE_MCP_SECRET"):
        f = dossier / "mcp-secret"
        try:
            s = f.read_text(encoding="utf-8").strip()
        except OSError:
            s = ""
        if len(s) < 32:
            s = secrets.token_urlsafe(32)
            f.write_text(s, encoding="utf-8")
            os.chmod(f, 0o600)
        os.environ["PASSERELLE_MCP_SECRET"] = s


def _base() -> str:
    return cfg().HUB_URL.rstrip("/")


def _flask(r) -> Response:
    return Response(r.corps, status=r.statut, headers=r.entetes)


def _personne() -> pa.Utilisateur | None:
    v = visiteur()
    return pa.Utilisateur(email=v.email, nom=v.nom, username=v.username, groupes=list(v.groupes)) if v else None


# ------------------------------------------------------------------ l'outil « sites »
def _site(texte: str) -> dict:
    from ..agents import site_info
    t = (texte or "").strip()
    if not t:
        raise ErreurOutil("Dis quel site (nom ou numéro ; action liste pour les voir).")
    if t.isdigit() and site_info(int(t)):
        return site_info(int(t))
    if t.lower() in ("passerelle", "hub", "panel", cfg().NOM_SITE.lower()):
        return site_info(0)                      # le hub lui-même (son agent : site 0)
    for s in get_db().execute("SELECT id FROM sites WHERE type = 'protege'").fetchall():
        info = site_info(s["id"])
        if t.lower() in (info["nom"].lower(), info["sous_domaine"].lower()):
            return info
    raise ErreurOutil(f"Site « {t} » inconnu (action liste pour les voir).")


def _etat(sid: int) -> dict:
    from ..agents import agent, nouveautes_de, recherche_ratee
    a = agent(sid)
    def lire(cle, defaut):
        try:
            return json.loads(a[cle] or "") if a else defaut
        except ValueError:
            return defaut
    if a is None and sid and get_db().execute("SELECT sans_agent FROM sites WHERE id = ?", (sid,)).fetchone()[0]:
        return {"agent": "aucun, ce site n'en a pas besoin"}
    maj, ratee = nouveautes_de(a), recherche_ratee(a)
    sauv = lire("sauvegardes", [])
    err = get_db().execute("SELECT COUNT(*) FROM erreurs WHERE site_id = ? AND vu = 0", (sid,)).fetchone()[0]
    return {"agent": ("connecté" if a["connecte"] else "muet") if a and not a["revoque"] else "pas branché",
            "version_site": (lire("etat", {}) or {}).get("version"), "version_agent": a["version"] if a else None,
            "nouvelle_version": (maj.get("version") or None) if maj.get("nombre") else None,
            "changements": [str(c)[:120] for c in (maj.get("commits") or [])[:10]] if maj.get("nombre") else [],
            **({"recherche_de_maj_ratee": ratee} if ratee else {}),
            "derniere_sauvegarde": (sauv[0] or {}).get("id") if sauv else None, "erreurs_pas_vues": err,
            "derniere_maj": _derniere_maj(sid)}


def _derniere_maj(sid: int) -> dict | None:
    """La dernière mise à jour (ou retour) demandée : où elle en est, et pourquoi elle a échoué (fin du journal).
    Claude lit ça au lieu de demander une capture à Noë."""
    o = get_db().execute("SELECT id, action, etat, message, journal, maj_le FROM ordres WHERE site_id = ? "
                         "AND action IN ('mettre_a_jour', 'revenir') ORDER BY id DESC LIMIT 1", (sid,)).fetchone()
    if not o:
        return None
    lignes = [x for x in (o["journal"] or "").splitlines() if x.strip()]
    return {"ordre": o["id"], "action": o["action"], "etat": o["etat"], "quand": o["maj_le"],
            "message": o["message"], "fin_du_journal": "\n".join(lignes[-25:])[-3000:]}


ATTENTE_MESURE_S = 12      # la mesure prend 1 à 5 s ; au-delà, Claude redemande


def _go(octets) -> str:
    return f"{octets / 1024 ** 3:.1f} Go".replace(".", ",") if octets >= 1024 ** 3 else f"{octets / 1024 ** 2:.0f} Mo"


def _disque() -> dict:
    """Ce que montre Paramètres → Réparer : mesure fraîche, ce qui peut partir, et le dernier ménage. Ne change rien."""
    from .. import reparer as R
    e = R.etat()
    if not e["service"]:
        raise ErreurOutil(R.SANS_SERVICE)
    if e["message"]:
        raise ErreurOutil(e["message"])
    if not e["phase"] and not (e["apercu"] and e["apercu"]["recent"]):
        try:
            R.regarder()
        except R.Refuse:
            pass                       # quelqu'un vient de le demander
        e = R.etat()
    fin = time.monotonic() + ATTENTE_MESURE_S
    while e["phase"] == "mesure" and time.monotonic() < fin:
        time.sleep(0.5)
        e = R.etat()
    sortie: dict = {}
    if m := e["menage"]:
        sortie["menage"] = {"etat": m["etat"], "message": m["message"] or "", "problemes": m["problemes"] or [],
                            "etapes": [{"titre": x["titre"], "etat": x["etat"], "message": x.get("message", "")}
                                       for x in m["etapes"]]}
        if m["avant"] and m["apres"]:
            sortie["menage"]["place_rendue"] = _go(max(0, m["apres"]["libre"] - m["avant"]["libre"]))
    if e["phase"]:
        sortie["en_cours"] = ("Ménage en cours" if e["phase"] == "menage" else "Mesure en cours") + " : redemande dans un moment."
        return sortie
    a = e["apercu"]
    if not a or not a["disque"]:
        raise ErreurOutil("La mesure n'a pas répondu : réessaie, ou regarde Paramètres → Réparer.")
    if a["pas_mesure"]:
        sortie["pas_pu_regarder"] = a["pas_mesure"]
    return {**sortie, "mesure": a["id"], "libre": _go(a["disque"]["libre"]), "total": _go(a["disque"]["total"]),
            "ce_qui_prend_de_la_place": {p["titre"]: _go(p["taille"]) for p in a["postes"]},
            "peut_partir": [{"id": x["id"], "titre": x["titre"], "explication": x["aide"],
                             "gain": ("jusqu'à " if x["au_plus"] else "environ ") + _go(x["gain"]),
                             **({"pas_encore": "pas assez de place : faire les autres d'abord"} if x["bloque"] else {})}
                            for x in a["actions"]]}


def _reparer(mesure: str, choix, confirm: str) -> str:
    from .. import reparer as R
    if not mesure or not choix:
        raise ErreurOutil("Montre d'abord à Noë ce qui peut partir (action disque), puis relance avec mesure, choix "
                          "et confirm=\"OUI\".")
    if confirm != "OUI":
        raise ErreurOutil("Demande d'abord l'accord de Noë sur ces lignes, puis relance avec confirm=\"OUI\".")
    email = visiteur().email if visiteur() else "?"
    try:
        faits = R.lancer(mesure, choix, f"Claude ({email})")
    except R.Refuse as e:
        raise ErreurOutil(f"{e} Rien n'a été touché.") from None
    return ("Ménage lancé : " + ", ".join(R.ACTIONS[c][0][0].lower() + R.ACTIONS[c][0][1:] for c in faits)
            + ". Redemande l'action disque dans une minute pour le résultat.")


def outil_sites(action: str = "", site: str = "", confirm: str = "", mesure: str = "", choix=None,
                champs=None, apercu: str = "") -> object:
    from ..agents import LIBELLES, agent, ordonner
    if action in ("disque", "reparer"):
        if site and _site(site)["id"] != 0:
            raise ErreurOutil("Réparer ne marche que pour la Passerelle (le hub), pas pour les autres sites.")
        return _disque() if action == "disque" else _reparer(mesure, choix, confirm)
    if action in ("reglages", "creer", "modifier"):
        from . import gerer
        try:
            return gerer.reglages(site) if action == "reglages" else gerer.agir(action, site, champs, apercu, confirm)
        except (gerer.Refus, AuthentikErreur) as e:
            raise ErreurOutil(str(e)) from None
    if action == "liste":
        out = []
        if agent(0) is not None:
            out.append({"numero": 0, "nom": f"{cfg().NOM_SITE} (le hub)", "lien": cfg().HUB_URL, **_etat(0)})
        for s in get_db().execute("SELECT id, nom, lien FROM sites WHERE type = 'protege' ORDER BY ordre, nom"):
            out.append({"numero": s["id"], "nom": s["nom"], "lien": s["lien"], **_etat(s["id"])})
        return {"sites": out}
    if action == "erreurs":
        sql, args = "SELECT site_id, message, chemin, nombre, derniere FROM erreurs WHERE vu = 0", []
        if site:
            sql += " AND site_id = ?"
            args.append(_site(site)["id"])
        lignes = get_db().execute(sql + " ORDER BY derniere DESC LIMIT 30", args).fetchall()
        return {"erreurs": [dict(l) for l in lignes]}
    info = _site(site)
    if action == "etat":
        return {"site": info["nom"], "lien": info["lien"], **_etat(info["id"])}
    if action == "verifier":
        if info["id"] == 0:
            raise ErreurOutil("La vérification de la charte sert aux sites, pas au hub.")
        from ..verification import resume, verifier
        res = verifier(info["id"])
        return {"site": info["nom"], **resume(res),
                "a_corriger": [f"{r['ref']} {r['titre']} : {r['phrase']}" for r in res if r["ok"] is False]}
    if action in LOURDES and confirm != "OUI":
        raise ErreurOutil("Demande d'abord l'accord de Noë, puis relance avec confirm=\"OUI\".")
    if action in ("chercher_maj", *LOURDES):
        email = visiteur().email if visiteur() else "?"
        try:
            oid = ordonner(info["id"], action, par=f"Claude ({email})")
        except ValueError as e:
            raise ErreurOutil(str(e)) from None
        journaliser(f"Claude ({email})", f"{info['nom']} : {LIBELLES.get(action, action).lower()} demandée par Claude")
        return f"{LIBELLES.get(action, action)} demandée pour {info['nom']} (ordre {oid}) : l'agent s'en occupe."
    raise ErreurOutil("Action inconnue.")


def _traiter(m: dict) -> dict | None:
    id_, methode, p = m.get("id"), m.get("method"), m.get("params") or {}
    if id_ is None:
        return None
    ok = lambda r: {"jsonrpc": "2.0", "id": id_, "result": r}  # noqa: E731
    if methode == "initialize":
        v = p.get("protocolVersion")
        return ok({"protocolVersion": v if v in VERSIONS else VERSIONS[0], "capabilities": {"tools": {"listChanged": False}},
                   "serverInfo": {"name": cfg().NOM_SITE, "version": "panel"},
                   "instructions": "Le panel de tous les sites de Noë. Réponds en français. Commence par sites "
                                   "action liste. Demande toujours confirmation avant une action lourde (confirm=\"OUI\")."})
    if methode == "ping":
        return ok({})
    if methode == "tools/list":
        return ok({"tools": [OUTIL]})
    if methode == "tools/call":
        if p.get("name") != "sites":
            return {"jsonrpc": "2.0", "id": id_, "error": {"code": -32602, "message": f"Outil inconnu : {p.get('name')}"}}
        try:
            r = outil_sites(**(p.get("arguments") or {}))
            texte = r if isinstance(r, str) else json.dumps(r, ensure_ascii=False, indent=1, default=str)
            return ok({"content": [{"type": "text", "text": texte}], "isError": False})
        except ErreurOutil as e:
            return ok({"content": [{"type": "text", "text": str(e)}], "isError": True})
        except TypeError as e:
            return ok({"content": [{"type": "text", "text": f"Arguments incorrects : {e}"}], "isError": True})
        except Exception as e:  # noqa: BLE001
            from ..erreurs import noter
            noter(0, f"Outil MCP sites : {type(e).__name__} : {e}", traceback.format_exc(), "/api/mcp")
            return ok({"content": [{"type": "text", "text": "Erreur du hub : elle est notée dans Erreurs."}], "isError": True})
    return {"jsonrpc": "2.0", "id": id_, "error": {"code": -32601, "message": f"Méthode inconnue : {methode}"}}


# ------------------------------------------------------------------ connecté ou pas ?
# La dernière visite de Claude : { generation, quand }. Une autre génération que l'actuelle : déconnecté depuis.
VU_MIN = 60      # secondes entre deux écritures


def _fichier_vu() -> Path:
    return Path(cfg().DATA_DIR) / "mcp-vu.json"


def _noter_vu() -> None:
    f, g = _fichier_vu(), pa.generation()
    try:
        d = _lire_vu()
        if d.get("generation") == g and time.time() - float(d.get("quand") or 0) < VU_MIN:
            return
        f.write_text(json.dumps({"generation": g, "quand": int(time.time())}), encoding="utf-8")
    except OSError as exc:          # disque plein : Claude marche quand même
        log.warning("Visite de Claude pas notée : %s", exc)


def _lire_vu() -> dict:
    try:
        return lire_json(_fichier_vu().read_text(encoding="utf-8"), {})
    except OSError:
        return {}


def etat() -> dict:
    """{connecte: True, False ou None (jamais vu depuis que le hub le note), vu: la dernière visite, lisible}."""
    from datetime import datetime, timezone

    from ... import date_fr
    d = _lire_vu()
    if not d.get("generation"):
        return {"connecte": None, "vu": ""}
    quand = d.get("quand")
    return {"connecte": d["generation"] == pa.generation(),
            "vu": date_fr(datetime.fromtimestamp(quand, timezone.utc).isoformat(), heure=True) if quand else ""}


# ------------------------------------------------------------------ adresses
@bp.route("/api/mcp", methods=["GET", "POST", "DELETE", "OPTIONS"])
def mcp():
    if request.method == "OPTIONS":
        return Response(status=204, headers=pa.CORS)
    _preparer()
    u = pa.verifier_jeton_mcp(_base(), request.headers.get("Authorization", ""))
    if u is None or not u.admin:
        return _flask(pa.refus_mcp(_base(), bool(request.headers.get("Authorization"))))
    _noter_vu()
    from flask import g
    from ...identite import Visiteur
    g.visiteur = Visiteur(email=u.email, nom=u.nom, username=u.email, groupes=u.groupes, admin=True)
    g.par_claude = True                          # le journal dit « Claude (…) »
    if request.method != "POST":
        return Response("", 405, {"Allow": "POST", **pa.CORS})
    corps = request.get_json(silent=True)
    if isinstance(corps, list):
        rep = [r for r in (_traiter(m) for m in corps[:20] if isinstance(m, dict)) if r]
        return (jsonify(rep), 200, pa.CORS) if rep else Response("", 202, pa.CORS)
    if not isinstance(corps, dict):
        return jsonify({"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": "JSON illisible"}}), 400
    r = _traiter(corps)
    return (jsonify(r), 200, pa.CORS) if r else Response("", 202, pa.CORS)


@bp.route("/.well-known/oauth-protected-resource", methods=["GET", "OPTIONS"])
@bp.route("/.well-known/oauth-protected-resource/<path:_suite>", methods=["GET", "OPTIONS"])
def ressource(_suite=None):
    _preparer()
    return Response(status=204, headers=pa.CORS) if request.method == "OPTIONS" else \
        _flask(pa.fiche_ressource(_base(), f"{cfg().NOM_SITE} (panel)"))


@bp.route("/.well-known/oauth-authorization-server", methods=["GET", "OPTIONS"])
def serveur():
    _preparer()
    return Response(status=204, headers=pa.CORS) if request.method == "OPTIONS" else _flask(pa.fiche_serveur(_base()))


@bp.route("/api/mcp/oauth/inscription", methods=["POST", "OPTIONS"])
def inscription():
    _preparer()
    return Response(status=204, headers=pa.CORS) if request.method == "OPTIONS" else \
        _flask(pa.inscrire(_base(), request.get_json(silent=True)))


@bp.route("/api/mcp/oauth/autoriser", methods=["GET", "POST"])
def autoriser():
    """Derrière Authentik : la personne connectée au hub dit « Autoriser ». Admins seulement."""
    _preparer()
    if request.method == "POST":
        return _flask(pa.autoriser_post(_base(), request.form, _personne()))
    return _flask(pa.autoriser_get(_base(), request.args, _personne()))


@bp.route("/api/mcp/oauth/jeton", methods=["POST", "OPTIONS"])
def jeton():
    _preparer()
    if request.method == "OPTIONS":
        return Response(status=204, headers=pa.CORS)
    form = request.form if request.form else (request.get_json(silent=True) or {})
    return _flask(pa.jeton(_base(), form, request.headers.get("Authorization", "")))


@bp.post("/api/panel/mcp/deconnecter")
@admin
def deconnecter():
    _preparer()
    d = _lire_vu()
    if not d:                       # jamais vu : la page doit quand même dire « pas connecté »
        _fichier_vu().write_text(json.dumps({"generation": pa.generation(), "quand": 0}), encoding="utf-8")
    n = pa.tout_deconnecter()
    journaliser(visiteur().email, "a déconnecté Claude du hub")
    return jsonify({"ok": True, "generation": n, "message": "Claude est déconnecté du hub."})


def _contexte() -> dict:
    _preparer()
    return {"lien": _base() + "/api/mcp", "capacites": CAPACITES, "etat": etat()}


CONTRAT = Contrat(
    id="mcp", titre="Claude (MCP)", commun=True, js=True,
    description="Un connecteur Claude pour le panel : un seul outil « sites ».",
    sections=[Section("mcp", "Claude (MCP)", "chat", "administration", "mcp/section.html",
                      sous="Un lien à coller dans Claude", ordre=20, admin=True, contexte=_contexte,
                      aide="Branche Claude sur le panel : il voit tous tes sites d'un coup et peut agir dessus, toujours "
                           "après ton accord pour ce qui change quelque chose. Chaque site a aussi son propre lien, "
                           "dans ses Paramètres → Claude (MCP).")],
    raccourcis=lambda v: [{"titre": "Claude (MCP)", "sous": "Connecteur du panel", "icone": "chat",
                           "mots": "claude mcp connecteur", "href": "/parametres#mcp"}] if v.admin else [],
)
