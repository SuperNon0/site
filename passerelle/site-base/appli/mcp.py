"""Le MCP du site, pour Claude : un seul lien, https://<site>.super-nono.cc/api/mcp

Dans Claude : Paramètres → Connecteurs → Ajouter un connecteur personnalisé, coller
ce lien, puis « Se connecter » : le site demande « Autoriser ? » (la personne est
déjà connectée par Authentik) et c'est fait. Le guichet OAuth vient de
passerelle_auth.brancher_mcp (docs/mcp-oauth.md) : rien à régler dans Authentik.

Ajouter un outil propre au site :

    @outil("chercher_recette", "Cherche une recette par son nom.",
           {"texte": {"type": "string", "description": "Ce qu'on cherche"}}, requis=["texte"])
    def chercher_recette(texte):
        return {"resultats": [...]}

Un outil renvoie un dict (ou un texte). Une erreur pour la personne : lever ErreurOutil("…").
Toute action qui supprime ou met à jour demande confirm="OUI" (règle commune à tous les sites).
"""

from __future__ import annotations

import json
import logging
from typing import Callable

from flask import Blueprint, current_app, jsonify, request

from . import reglages as R
from .passerelle_auth import CHEMIN_MCP, brancher_mcp, machine, mcp_requis, utilisateur

log = logging.getLogger(__name__)
bp = Blueprint("mcp", __name__)

VERSIONS = ("2025-06-18", "2025-03-26", "2024-11-05")
OUTILS: dict[str, dict] = {}


class ErreurOutil(Exception):
    """Message montré tel quel à Claude (en français simple)."""


def outil(nom: str, description: str, proprietes: dict | None = None, requis: list[str] | None = None):
    def deco(f: Callable):
        OUTILS[nom] = {"f": f, "schema": {
            "name": nom, "description": description,
            "inputSchema": {"type": "object", "properties": proprietes or {}, "required": requis or []},
        }}
        return f
    return deco


# ------------------------------------------------------------------ outil commun à tous les sites
# UN SEUL outil commun, description courte : chaque outil est redécrit à Claude à chaque
# conversation, donc moins d'outils = moins de crédits. Ne pas le découper en plusieurs outils.
@outil("site", "Gérer le site : etat, journal, verifier (nouvelle version ?), mettre_a_jour (confirm=\"OUI\").",
       {"action": {"type": "string", "enum": ["etat", "journal", "verifier", "mettre_a_jour"]},
        "confirm": {"type": "string"}}, requis=["action"])
def outil_site(action: str, confirm: str = ""):
    from . import maj as M
    c = current_app.config["SITE"]
    if action == "etat":
        e = M.etat(c)
        return {"site": c.NOM_SITE, "version": current_app.config["VERSION_SITE"],
                "fichiers": current_app.config["VERSION"], "botpanel_regle": bool(c.BOTPANEL_URL),
                "nouvelle_version": (e.get("dispo") or {}).get("etat") == "nouveau", "outils": sorted(OUTILS)}
    if action == "journal":
        lignes = R.db().execute("SELECT quand, qui, quoi FROM journal ORDER BY id DESC LIMIT 30").fetchall()
        return {"journal": [dict(l) for l in lignes]}
    if action == "verifier":
        M.demander(c, "verif")
        return "Vérification lancée : relance l'action « etat » dans une minute."
    if action == "mettre_a_jour":
        if confirm != "OUI":
            raise ErreurOutil("Demande d'abord l'accord, puis relance avec confirm=\"OUI\".")
        if not M.etat(c)["service"]:
            raise ErreurOutil("Le service de mise à jour n'est pas installé sur ce site.")
        M.demander(c, "maj")
        return "Mise à jour lancée : le site redémarre dans une minute ou deux."
    raise ErreurOutil("Action inconnue.")


# ------------------------------------------------------------------ serveur JSON-RPC (HTTP « streamable », réponses JSON)
def _resultat(id_, resultat):
    return {"jsonrpc": "2.0", "id": id_, "result": resultat}


def _erreur(id_, code, message):
    return {"jsonrpc": "2.0", "id": id_, "error": {"code": code, "message": message}}


def _traiter(m: dict):
    id_, methode, p = m.get("id"), m.get("method"), m.get("params") or {}
    if id_ is None:                       # notification (ex. notifications/initialized) : pas de réponse
        return None
    if methode == "initialize":
        demandee = p.get("protocolVersion")
        return _resultat(id_, {
            "protocolVersion": demandee if demandee in VERSIONS else VERSIONS[0],
            "capabilities": {"tools": {"listChanged": False}},
            "serverInfo": {"name": current_app.config["SITE"].NOM_SITE, "version": current_app.config["VERSION_SITE"]},
            "instructions": f"Accès à {current_app.config['SITE'].NOM_SITE}. Réponds en français. "
                            "Demande toujours confirmation avant une suppression ou une mise à jour (confirm=\"OUI\").",
        })
    if methode == "ping":
        return _resultat(id_, {})
    if methode == "tools/list":
        return _resultat(id_, {"tools": [o["schema"] for o in OUTILS.values()]})
    if methode == "tools/call":
        o = OUTILS.get(p.get("name"))
        if not o:
            return _erreur(id_, -32602, f"Outil inconnu : {p.get('name')}")
        try:
            r = o["f"](**(p.get("arguments") or {}))
            texte = r if isinstance(r, str) else json.dumps(r, ensure_ascii=False, indent=1, default=str)
            return _resultat(id_, {"content": [{"type": "text", "text": texte}], "isError": False})
        except ErreurOutil as e:
            return _resultat(id_, {"content": [{"type": "text", "text": str(e)}], "isError": True})
        except TypeError as e:
            return _resultat(id_, {"content": [{"type": "text", "text": f"Arguments incorrects : {e}"}], "isError": True})
        except Exception:  # noqa: BLE001
            log.exception("Outil MCP %s", p.get("name"))
            return _resultat(id_, {"content": [{"type": "text", "text": "Erreur interne du site."}], "isError": True})
    return _erreur(id_, -32601, f"Méthode inconnue : {methode}")


@bp.route(CHEMIN_MCP, methods=["GET", "POST", "DELETE", "OPTIONS"])
@mcp_requis
def mcp():
    if request.method != "POST":
        return "", 405, {"Allow": "POST"}
    u = utilisateur()
    log.info("MCP par %s", u.email if u else machine())
    corps = request.get_json(silent=True)
    if isinstance(corps, list):
        reponses = [r for r in (_traiter(m) for m in corps if isinstance(m, dict)) if r]
        return (jsonify(reponses), 200) if reponses else ("", 202)
    if not isinstance(corps, dict):
        return jsonify(_erreur(None, -32700, "JSON illisible")), 400
    r = _traiter(corps)
    return (jsonify(r), 200) if r else ("", 202)


def brancher(app) -> None:
    brancher_mcp(app, nom=app.config["SITE"].NOM_SITE)
    app.register_blueprint(bp)
