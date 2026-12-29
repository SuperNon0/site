"""Mise à jour de la Passerelle depuis GitHub, lancée depuis Paramètres → Mise à jour : le SEUL endroit
pour la Passerelle (le panel sert aux autres sites).

Quand l'agent du panel est branché sur la Passerelle (site 0), c'est lui qui fait le travail, comme pour
les sites : sauvegarde, nouveau code, retour tout seul à la version d'avant si le hub ne revient pas.
Sinon (installation sans agent), l'ancien service systemd de mise à jour prend le relais (service.py)."""

from __future__ import annotations

from flask import jsonify

from ...db import journaliser
from ...identite import admin
from ...outils import cfg, json_err, qui
from .. import Contrat, Section, blueprint
from . import service as M
from .. import agents as A

ETATS_ORDRE = {"attente": "en_attente", "envoye": "en_attente", "en_cours": "en_cours", "fini": "fini", "echec": "echec"}


def _agent():
    """L'agent de la Passerelle (site 0), s'il est branché (pas révoqué)."""
    a = A.agent(0)
    return a if a is not None and not a["revoque"] else None


def _utc(t: str) -> str:
    return t.replace(" ", "T") + "Z" if t else ""


def _etat_agent(a) -> dict:
    """Le même format que service.etat(), mais lu dans le panel (agent du site : la Passerelle ou un autre).
    C'est ce que lit la fenêtre de mise à jour commune (Commun.maj), partout : hub, panel, chaque site."""
    from ...db import get_db
    db = get_db()
    e, dispo = A.lire_json(a["etat"], {}), A.lire_json(a["maj_dispo"], {})
    commit = str(e.get("commit") or "")[:7]
    version = {"id": e.get("version") or commit, "date": e.get("commit_date") or "", "titre": commit if e.get("version") else ""}
    d = {}
    if a["maj_cherchee_le"]:
        n = int(dispo.get("nombre") or 0)
        d = {"etat": "nouveau" if n else "a_jour", "nombre": n, "verifie_le": _utc(a["maj_cherchee_le"]),
             "nouveautes": [{"titre": c} for c in (dispo.get("commits") or [])[:30]],
             # Le vrai « Quoi de neuf » des versions qui arrivent (agent 1.6.0) ; vide avant : les titres suffisent.
             "notes": dispo.get("notes") or []}
        ratee = A.recherche_ratee(a)
        if ratee and not n:                  # « À jour » serait faux : on ne sait pas
            d = {"etat": "erreur", "message": ratee["message"] or "Pas de détail",
                 "verifie_le": _utc(ratee["depuis"])}
    sid = a["site_id"]
    o = db.execute("SELECT * FROM ordres WHERE site_id = ? AND action IN ('mettre_a_jour', 'revenir') "
                   "ORDER BY id DESC LIMIT 1", (sid,)).fetchone()
    maj = {"etat": ""}
    if o:
        maj = {"etat": ETATS_ORDRE.get(o["etat"], ""), "debut": _utc(o["cree_le"]), "fin": _utc(o["fini_le"] or ""),
               "message": o["message"], "action": o["action"], "ordre": o["id"]}
    cherche = db.execute("SELECT 1 FROM ordres WHERE site_id = ? AND action = 'chercher_maj' AND etat IN "
                         "('attente', 'envoye', 'en_cours')", (sid,)).fetchone()
    nom = "Passerelle" if sid == 0 else (A.site_info(sid) or {}).get("nom", "")
    return {"mode": "agent", "nom": nom, "service": bool(a["connecte"]), "version": version, "dispo": d, "maj": maj,
            "journal": o["journal"] if o and maj["etat"] in ("en_cours", "echec") else "",
            "verification_demandee": bool(cherche), "precedente": bool(e.get("precedente"))}


def etat() -> dict:
    a = _agent()
    return _etat_agent(a) if a is not None else {"mode": "service", "nom": "Passerelle", **M.etat(cfg())}


def _sous(_v) -> str:
    e = etat()
    if e["dispo"].get("etat") == "nouveau":
        n = e["dispo"].get("nombre", 0)
        return f"{n} nouveauté{'s' if n != 1 else ''} disponible{'s' if n != 1 else ''}"
    return f"Version {e['version']['id']}" if e["version"].get("id") else "Version du hub"


def _badge() -> str:
    return "Nouveau" if etat()["dispo"].get("etat") == "nouveau" else ""


def _statut() -> list[str]:
    return ["La dernière mise à jour du hub a échoué."] if etat()["maj"]["etat"] == "echec" else []


CONTRAT = Contrat(
    id="maj", titre="Mise à jour", commun=True, js=True,
    description="Mettre à jour la passerelle depuis GitHub, sans ligne de commande.",
    sections=[Section("maj", "Mise à jour", "download", "administration", "maj/section.html",
                      aide="La Passerelle (hub et Authentik) se met à jour depuis GitHub, ici seulement (le panel sert "
                           "aux autres sites). Le hub regarde tout seul s'il y a du nouveau toutes les 5 minutes. Une sauvegarde est faite d'abord ; si le hub ne revient pas, la version "
                           "d'avant revient toute seule. Le hub redémarre pendant une minute : la page attend toute seule.",
                      sous=_sous, ordre=40, admin=True, contexte=lambda: {"maj": etat()}, badge=_badge)],
    raccourcis=lambda v: [{"titre": "Mise à jour", "sous": "Mettre le hub à jour", "icone": "download",
                           "mots": "version github nouveautes", "href": "/parametres#maj"}] if v.admin else [],
    statut=_statut,
)

bp = blueprint("maj", __name__)
SANS_SERVICE = "Le service de mise à jour n'est pas installé : lance une fois ./mettre-a-jour.sh dans le conteneur."
SANS_AGENT = "L'agent de la Passerelle ne répond pas : regarde dans le conteneur (systemctl status passerelle-agent)."


def _par_agent(action: str, message: str):
    a = _agent()
    if not a["connecte"]:
        return json_err(SANS_AGENT, 409)
    try:
        A.ordonner(0, action, par=qui())
    except ValueError as exc:
        return json_err(str(exc), 422)
    if A.ACTIONS[action]:
        journaliser(qui(), f"Passerelle : {A.LIBELLES[action].lower()} demandée")
    return jsonify({"ok": True, "message": message})


@bp.get("/api/maj")
@admin
def api_maj():
    A.chercher_si_ancien([0])
    return jsonify({"ok": True, **etat()})


@bp.post("/api/maj/verifier")
@admin
def api_verifier():
    if _agent() is not None:
        return _par_agent("chercher_maj", "Recherche lancée.")
    if not M.etat(cfg())["service"]:
        return json_err(SANS_SERVICE, 409)
    M.demander(cfg(), "verif")
    return jsonify({"ok": True, "message": "Vérification lancée."})


@bp.post("/api/maj/lancer")
@admin
def api_lancer():
    from ..reparer import en_cours
    if en_cours():
        return json_err("Un ménage est en cours (Paramètres → Réparer) : attends qu'il soit fini.", 409)
    if _agent() is not None:
        if etat()["maj"]["etat"] in ("en_attente", "en_cours"):
            return json_err("Une mise à jour est déjà en cours.", 409)
        return _par_agent("mettre_a_jour", "Mise à jour lancée. Le hub va redémarrer pendant quelques instants.")
    e = M.etat(cfg())
    if not e["service"]:
        return json_err(SANS_SERVICE, 409)
    if e["maj"]["etat"] in ("en_attente", "en_cours"):
        return json_err("Une mise à jour est déjà en cours.", 409)
    M.demander(cfg(), "maj")
    journaliser(qui(), "Mise à jour lancée depuis le hub")
    return jsonify({"ok": True, "message": "Mise à jour lancée. Le hub va redémarrer pendant quelques instants."})


@bp.post("/api/maj/revenir")
@admin
def api_revenir():
    """Revenir à la version d'avant (seulement avec l'agent, qui garde la précédente)."""
    if _agent() is None:
        return json_err("Il faut l'agent du panel sur la Passerelle pour revenir en arrière.", 409)
    return _par_agent("revenir", "Retour à la version d'avant lancé. Le hub va redémarrer pendant quelques instants.")


# ------------------------------------------------------------------ les autres sites : même fenêtre, même état
@bp.get("/api/panel/sites/<int:site_id>/maj")
@admin
def api_maj_site(site_id):
    """L'état de mise à jour d'un site, pour la fenêtre commune lancée depuis le panel."""
    if site_id == 0:
        return api_maj()
    a = A.agent(site_id)
    if a is None or a["revoque"]:
        return json_err("Ce site n'a pas d'agent branché.", 409)
    A.chercher_si_ancien([site_id])
    return jsonify({"ok": True, **_etat_agent(a)})


@bp.get("/api/site/v1/maj")
def relais_maj():
    """Le site lit son propre état de mise à jour (Paramètres → Mise à jour, sur le site). Jeton du site."""
    from ..commun import _agent_appelant, _personne
    a = _agent_appelant()
    if not _personne().admin:
        return json_err("Réservé aux administrateurs.", 403)
    return jsonify({"ok": True, **_etat_agent(a)})
