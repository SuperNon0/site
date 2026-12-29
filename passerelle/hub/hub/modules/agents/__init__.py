"""Agents (panel 1.4 et 1.6) : le hub parle à l'agent installé dans chaque LXC.

L'agent appelle le hub (jamais l'inverse) : POST /api/agent/v1/battement, toutes les 5 s quand quelqu'un regarde le
panel ou qu'un ordre attend, toutes les 15 s sinon (c'est le hub qui le dit, « attente »).
Le hub lui répond les ordres en attente ; l'agent renvoie l'avancement au battement suivant.
Chaque site a deux secrets (ARCHITECTURE §3) : le jeton (agent et kit → hub) et la clé d'en-tête
(Authentik → site). Voir LISEZMOI.md.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import logging
import os
import re
import secrets
import shutil
import sqlite3
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

from flask import Blueprint, Response, abort, jsonify, render_template, request, send_file

from ...authentik import AuthentikErreur
from ...db import attente_courte, get_db, journaliser
from ...identite import admin
from ...outils import ak, cfg, duree, json_err, lire_json, maintenant, qui, reglage, tache_unique
from ...sites import assurer_mapping_cle, mappings_proxy, retirer_mapping_cle
from .. import Contrat, tous

bp = Blueprint("agents", __name__, template_folder="gabarits")
log = logging.getLogger(__name__)

PASSERELLE = 0          # le numéro de « site » de la passerelle elle-même (le hub a son agent)
MUET_S = 60             # agent sans nouvelles depuis 1 min → « Déconnecté ». 20 s était trop court : un seul battement
                        # raté (l'agent attend alors 10 s de plus) suffisait à tout mettre « Déconnecté » (17/12/2026).
VU_S = 10               # « vu à » n'est réécrit que toutes les 10 s au plus (un battement arrive toutes les 5 à 15 s)
ATTENTE_VIVE_S = 5      # prochain battement quand un ordre attend, ou que quelqu'un regarde le panel (Noë ou Claude)
ATTENTE_CALME_S = 15    # … et le reste du temps : 3 fois moins d'allers-retours par Internet, pour rien (27/12/2026)
REGARDE_S = 180         # combien de temps le panel compte comme « regardé » après la dernière page ouverte
ALERTE_MUET_MIN = 10    # … mais l'alerte Discord attend 10 min de silence : chaque matin, la sauvegarde Proxmox ralentit tout
                        # et jusqu'à 9 agents se taisaient 1 ou 2 min, donc autant de fausses alertes (22/12/2026).
DEMARRAGE_S = 45        # juste après le démarrage du hub, les agents reviennent : pas de fausse alerte
ORDRE_MAX_MIN = 20      # ordre envoyé sans nouvelles depuis 20 min → échec
ATTENTE_MAX_MIN = 10    # ordre jamais pris (agent absent) → annulé après 10 min
RECHERCHE_MIN = 5       # recherche de mises à jour toutes les 5 min (jamais d'installation automatique)

# La liste fermée (la même que l'agent, actions.go) : nom → lourde (une seule à la fois par site).
ACTIONS = {
    "etat": False, "chercher_maj": False, "mettre_a_jour": True, "revenir": True, "redemarrer": True,
    "sauvegarder": True, "lister_sauvegardes": False, "restaurer": True,
    "supprimer_sauvegarde": False, "journal_service": False,
    "lire_idees": False, "appliquer_config": False, "copier_commun": False, "maj_agent": True,
}
LIBELLES = {
    "etat": "Relevé de l'état", "chercher_maj": "Recherche de mise à jour", "mettre_a_jour": "Mise à jour",
    "revenir": "Retour à la version précédente", "redemarrer": "Redémarrage", "sauvegarder": "Sauvegarde",
    "lister_sauvegardes": "Liste des sauvegardes", "restaurer": "Restauration",
    "supprimer_sauvegarde": "Suppression d'une sauvegarde", "journal_service": "Journal du service",
    "lire_idees": "Lecture des idées", "appliquer_config": "Envoi des réglages", "copier_commun": "Copie de l'interface",
    "maj_agent": "Mise à jour de l'agent",
}
RE_DOSSIER = re.compile(r"^/(?!.*\.\.)[A-Za-z0-9._/-]{1,200}$")
# Logiciel PC : dossier Windows (C:\… ou %LOCALAPPDATA%\…), sans caractère qui casserait la ligne PowerShell.
RE_DOSSIER_WINDOWS = re.compile(r'^(%[A-Z_]{2,30}%|[A-Za-z]:)(\\[^\\/:*?"<>|\r\n' + "'" + r'`$;&]{1,80}){1,12}\\?$')
RE_BRANCHE = re.compile(r"^(?!-)(?!.*\.\.)[A-Za-z0-9/._-]{1,100}$")
RE_INSTANCE = re.compile(r"^[a-z0-9][a-z0-9-]{0,29}$")


def migrer(db) -> None:
    colonnes = {r[1] for r in db.execute("PRAGMA table_info(agents)")}
    if "instance" not in colonnes:     # base créée avant les deux agents dans un LXC (étape 4)
        db.execute("ALTER TABLE agents ADD COLUMN instance TEXT NOT NULL DEFAULT ''")
    if "pour" not in colonnes:         # base créée avant le logiciel PC (lanceur MultiOutils)
        db.execute("ALTER TABLE agents ADD COLUMN pour TEXT NOT NULL DEFAULT ''")
    if "kit_lit" not in colonnes:      # 17/12/2026 : le kit du site a lu site.json (il a appelé le hub avec son jeton)
        db.execute("ALTER TABLE agents ADD COLUMN kit_lit INTEGER NOT NULL DEFAULT 0")
    if "muet_alerte" not in colonnes:  # 22/12/2026 : les silences déjà en cours ont déjà eu leur alerte
        db.execute("ALTER TABLE agents ADD COLUMN muet_alerte TEXT NOT NULL DEFAULT ''")
        db.execute("UPDATE agents SET muet_alerte = vu_le WHERE connecte = 0")
RE_ID_SAUVEGARDE = re.compile(r"^\d{8}-\d{6}-[a-z][a-z-]{0,19}$")

SCHEMA = """
CREATE TABLE IF NOT EXISTS agents (
    site_id         INTEGER PRIMARY KEY,           -- 0 = la passerelle elle-même
    jeton           TEXT NOT NULL DEFAULT '',      -- agent et kit → hub (256 bits)
    jeton_sha       TEXT NOT NULL DEFAULT '',      -- pour le retrouver sans le comparer en clair
    cle             TEXT NOT NULL DEFAULT '',      -- clé d'en-tête X-Passerelle-Cle du site
    ancienne_cle    TEXT NOT NULL DEFAULT '',      -- encore acceptée jusqu'à ancienne_jusqua (régénération)
    ancienne_jusqua TEXT NOT NULL DEFAULT '',
    cle_active      INTEGER NOT NULL DEFAULT 0,    -- 1 : Authentik envoie la clé du site (sinon la commune)
    commune_jusqua  TEXT NOT NULL DEFAULT '',      -- clé commune encore acceptée jusqu'à (après le passage)
    revoque         INTEGER NOT NULL DEFAULT 0,    -- 1 : coupure à remettre à l'agent ; 2 : fait
    dossier         TEXT NOT NULL DEFAULT '',
    branche         TEXT NOT NULL DEFAULT '',      -- '' = la branche suivie du hub
    instance        TEXT NOT NULL DEFAULT '',      -- '' = l'agent seul du LXC ; sinon 2e agent (ex. essai-node)
    pour            TEXT NOT NULL DEFAULT '',      -- logiciel PC : la personne dont il prend l'apparence
    kit_lit         INTEGER NOT NULL DEFAULT 0,    -- 1 : le kit du site a appelé le hub avec le jeton de site.json
    version         TEXT NOT NULL DEFAULT '',      -- version de l'agent
    etat            TEXT NOT NULL DEFAULT '{}',    -- dernier état envoyé par l'agent
    etat_le         TEXT NOT NULL DEFAULT '',
    maj_dispo       TEXT NOT NULL DEFAULT '{}',    -- résultat de la dernière recherche de mise à jour
    maj_cherchee_le TEXT NOT NULL DEFAULT '',
    sauvegardes     TEXT NOT NULL DEFAULT '[]',
    vu_le           TEXT NOT NULL DEFAULT '',      -- dernier battement
    connecte        INTEGER NOT NULL DEFAULT 0,
    muet_alerte     TEXT NOT NULL DEFAULT '',      -- le « vu_le » du silence déjà signalé (une alerte par silence)
    cree_le         TEXT NOT NULL DEFAULT (datetime('now'))
);
CREATE INDEX IF NOT EXISTS agents_jeton ON agents (jeton_sha);
CREATE TABLE IF NOT EXISTS ordres (
    id        INTEGER PRIMARY KEY AUTOINCREMENT,
    site_id   INTEGER NOT NULL,
    action    TEXT NOT NULL,
    params    TEXT NOT NULL DEFAULT '{}',
    etat      TEXT NOT NULL DEFAULT 'attente',     -- attente | envoye | en_cours | fini | echec
    journal   TEXT NOT NULL DEFAULT '',
    resultat  TEXT NOT NULL DEFAULT '',
    message   TEXT NOT NULL DEFAULT '',
    qui       TEXT NOT NULL DEFAULT '',
    lot       TEXT NOT NULL DEFAULT '',            -- « Tout mettre à jour » : le même lot pour tous
    cree_le   TEXT NOT NULL DEFAULT (datetime('now')),
    maj_le    TEXT NOT NULL DEFAULT (datetime('now')),
    fini_le   TEXT
);
CREATE INDEX IF NOT EXISTS ordres_site ON ordres (site_id, etat);
"""


# ------------------------------------------------------------------ outils
def _sha(texte: str) -> str:
    return hashlib.sha256(texte.encode()).hexdigest()


def _iso(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _plus_tard(d: timedelta) -> str:
    return (datetime.now(timezone.utc) + d).strftime("%Y-%m-%d %H:%M:%S")


def _futur(quand: str) -> bool:
    return bool(quand) and quand > maintenant()


def branche_suivie() -> str:
    b = reglage("PANEL_BRANCHE", "main")
    return b if RE_BRANCHE.match(b) else "main"


RE_COMMIT = re.compile(r"^[0-9a-f]{40}$")


def branche_hub() -> str:
    """Où lire SHA256SUMS sur GitHub : le COMMIT exact du code du hub (donc du programme de l'agent qu'il sert),
    sinon sa branche. La branche d'un SITE (son propre dépôt) n'a rien à y voir.
    Le commit compte : si « main » avance sur GitHub avant que le hub soit mis à jour, la branche donnerait
    l'empreinte du NOUVEL agent alors que le hub sert encore l'ancien (« Agent refusé », 17/12/2026).
    Notés par maj/apres-git.sh à chaque mise à jour ; sinon, la branche suivie."""
    d = Path(cfg().DATA_DIR)
    try:
        c = (d / "commit-du-code").read_text(encoding="utf-8").strip()
    except OSError:
        c = ""
    if RE_COMMIT.match(c):
        return c
    try:
        b = (d / "branche-du-code").read_text(encoding="utf-8").strip()
    except OSError:
        b = ""
    return b if RE_BRANCHE.match(b) else branche_suivie()


def sauvegardes_gardees() -> int:
    """Une seule : la copie que l'agent fait juste avant chaque mise à jour, pour revenir tout seul si le site ne
    redémarre pas. Plus de sauvegardes à la main (Noë, 17/12/2026 : Proxmox Backup Server garde tout, GitHub
    garde le code) : elles remplissaient les disques, celui de la Passerelle surtout."""
    return 1


def dossier_agent() -> Path:
    """Où sont les binaires de l'agent : construits dans l'image Docker (/app/agent), ou agent/dist en dév."""
    env = os.environ.get("AGENT_DIR", "").strip()
    if env:
        return Path(env)
    image = Path("/app/agent")
    if image.is_dir():
        return image
    return Path(__file__).resolve().parents[4] / "agent" / "dist"


def version_agent_servie() -> str:
    try:
        return (dossier_agent() / "VERSION").read_text(encoding="utf-8").strip()[:20]
    except OSError:
        return ""


def site_info(site_id: int) -> dict | None:
    """Nom, sous-domaine et adresse d'un site (0 = la passerelle)."""
    from ..logos import logo_hub, logo_site    # le logo dessiné par le hub (cartes et fiches du panel)
    if site_id == PASSERELLE:
        c = cfg()
        return {"id": 0, "nom": c.NOM_SITE, "sous_domaine": "", "cible": "", "lien": c.HUB_URL,
                "icone": "shield", "cle_site": "passerelle", "logo": logo_hub()}
    s = get_db().execute("SELECT * FROM sites WHERE id = ? AND type IN ('protege', 'logiciel')", (site_id,)).fetchone()
    if not s:
        return None
    return {"id": s["id"], "nom": s["nom"], "sous_domaine": s["sous_domaine"], "cible": s["cible"],
            "lien": s["lien"], "icone": s["icone"], "cle_site": s["sous_domaine"], "genre": GENRES.get(s["type"], "site"),
            "sans_agent": bool(s["sans_agent"]), "logo": logo_site(s)}


# Le genre d'un projet du panel : un site (LXC, adresse web) ou un logiciel (programme sur un PC, lanceur MultiOutils).
GENRES = {"protege": "site", "logiciel": "logiciel"}


def est_logiciel(site_id: int) -> bool:
    if site_id == PASSERELLE:
        return False
    return bool(get_db().execute("SELECT 1 FROM sites WHERE id = ? AND type = 'logiciel'", (site_id,)).fetchone())


def agent(site_id: int):
    return get_db().execute("SELECT * FROM agents WHERE site_id = ?", (site_id,)).fetchone()


def agent_du_jeton():
    """L'agent qui appelle, d'après « Authorization: Bearer <jeton> ». None si inconnu."""
    entete = request.headers.get("Authorization", "")
    if not entete.startswith("Bearer "):
        return None
    jeton = entete[7:].strip()
    if not 20 <= len(jeton) <= 200:
        return None
    a = get_db().execute("SELECT * FROM agents WHERE jeton_sha = ? AND jeton != ''", (_sha(jeton),)).fetchone()
    if not a or not hmac.compare_digest(a["jeton"].encode(), jeton.encode()):
        return None
    if request.path.startswith("/api/site/v1/") and not a["kit_lit"]:
        # Le KIT du site (pas l'agent) parle au hub avec le jeton de site.json : il sait donc lire ce fichier, et
        # peut passer à sa propre clé d'en-tête (la veille s'en charge). Plus de « clé commune » sans raison.
        db = get_db()
        db.execute("UPDATE agents SET kit_lit = 1 WHERE site_id = ?", (a["site_id"],))
        db.commit()
    return a


def en_maintenance(site_id: int) -> bool:
    try:
        from ..maintenance import active
        return active(site_id)
    except Exception:  # noqa: BLE001 — module coupé ou pas encore là
        return False


def _alerter(type_: str, site_id: int, message: str, **variables) -> None:
    try:
        from ..alertes import alerter
        info = site_info(site_id) or {"nom": f"site {site_id}"}
        alerter(type_, site_id, info["nom"], message, **variables)
    except Exception:  # noqa: BLE001
        log.exception("Alerte %s", type_)


# ------------------------------------------------------------------ site.json (ARCHITECTURE §6)
def cles_acceptees(a) -> list[dict]:
    """Les clés d'en-tête que le site doit accepter en ce moment. Agent coupé : la clé commune seule, comme un
    site pas branché (un site s'affiche toujours, même sans agent : Noë, 16/12/2026)."""
    if a is None or a["site_id"] == PASSERELLE or est_logiciel(a["site_id"]):
        return []     # un logiciel n'est pas derrière Authentik : aucune clé d'en-tête
    if a["revoque"]:
        return [{"valeur": cfg().PASSERELLE_CLE}] if cfg().PASSERELLE_CLE else []
    cles = [{"valeur": a["cle"]}]
    if a["ancienne_cle"] and _futur(a["ancienne_jusqua"]):
        cles.append({"valeur": a["ancienne_cle"], "jusqua": _iso(datetime.fromisoformat(a["ancienne_jusqua"] + "+00:00"))})
    commune = cfg().PASSERELLE_CLE
    if commune:
        if not a["cle_active"]:
            cles.append({"valeur": commune})          # Authentik envoie encore la clé commune
        elif _futur(a["commune_jusqua"]):
            # Les connexions ouvertes avant le passage gardent l'ancien en-tête jusqu'à leur fin.
            cles.append({"valeur": commune, "jusqua": _iso(datetime.fromisoformat(a["commune_jusqua"] + "+00:00"))})
    return cles


def config_site(site_id: int) -> dict:
    a = agent(site_id)
    info = site_info(site_id) or {"cle_site": str(site_id)}
    corps: dict = {"format": 1, "site": info["cle_site"], "hub": cfg().HUB_URL, "lien": info.get("lien") or "",
                   "jeton": a["jeton"] if a else "", "cles": cles_acceptees(a),
                   "modules": {}, "maintenance": {"actif": False, "message": "", "fin": None},
                   "commun": {"version": "v1", "empreinte": ""}}
    if a is None or not a["revoque"]:
        for c in tous():
            if c.site_json:
                try:
                    corps.update(c.site_json(site_id) or {})
                except Exception:  # noqa: BLE001
                    log.exception("site.json : module %s", c.id)
    if info.get("genre") == "logiciel":
        # Le logiciel prend l'apparence de Noë (couleur, thème, taille du texte, confort) : quand il la change
        # sur le hub, le logiciel suit au battement suivant (l'empreinte change).
        corps["genre"] = "logiciel"
        corps["apparence"] = _apparence_de(a["pour"] if a else "")
    corps["empreinte"] = _sha(json.dumps(corps, sort_keys=True, ensure_ascii=False))[:16]
    return corps


def _apparence_de(email: str) -> dict | None:
    if not email:
        return None
    try:
        from ..apparence import lire_pour
        return lire_pour(email)
    except Exception:  # noqa: BLE001
        log.exception("Apparence pour le logiciel")
        return None


# ------------------------------------------------------------------ brancher, régénérer, révoquer
def commande_installation_windows(jeton: str, dossier: str) -> str:
    """Logiciel PC : une ligne PowerShell (sans droits administrateur)."""
    return (f"& ([scriptblock]::Create((irm {cfg().HUB_URL}/agent/installer.ps1))) "
            f"-Jeton {jeton} -Dossier '{dossier}'")


def commande_installation(jeton: str, dossier: str, branche: str = "", instance: str = "") -> str:
    c = f"curl -fsSL {cfg().HUB_URL}/agent/installer.sh | bash -s -- --jeton {jeton} --dossier {dossier}"
    if branche and branche != "main":
        c += f" --branche {branche}"
    if instance:
        c += f" --instance {instance}"
    return c


def brancher(site_id: int, dossier: str, branche: str = "", instance: str = "", pour: str = "") -> str:
    """Crée (ou recrée après une révocation) l'agent d'un site. Rend le jeton (montré une fois).
    pour : logiciel PC, la personne dont il prend l'apparence (celle qui l'a branché)."""
    jeton, cle = secrets.token_urlsafe(32), secrets.token_urlsafe(32)
    db = get_db()
    db.execute("DELETE FROM agents WHERE site_id = ?", (site_id,))
    db.execute("INSERT INTO agents (site_id, jeton, jeton_sha, cle, dossier, branche, instance, pour) "
               "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
               (site_id, jeton, _sha(jeton), cle, dossier, branche, instance, pour.lower()))
    db.commit()
    return jeton


def _poser_cle_authentik(info: dict, cle: str) -> None:
    """Authentik envoie désormais cette clé au site (mapping « Passerelle : clé <site> »)."""
    a_k = ak()
    assurer_mapping_cle(a_k, info["sous_domaine"], cle)
    s = get_db().execute("SELECT ak_provider FROM sites WHERE id = ?", (info["id"],)).fetchone()
    if s and s["ak_provider"]:
        a_k.patch(f"/providers/proxy/{s['ak_provider']}/",
                  {"property_mappings": mappings_proxy(a_k, info["sous_domaine"])})


def activer_cle(site_id: int) -> None:
    """Passage de la clé commune à la clé du site (quand le site sait lire site.json)."""
    a, info = agent(site_id), site_info(site_id)
    if not a or not info or a["cle_active"] or a["revoque"] or site_id == PASSERELLE:
        return
    _poser_cle_authentik(info, a["cle"])
    db = get_db()
    db.execute("UPDATE agents SET cle_active = 1, commune_jusqua = ? WHERE site_id = ?",
               (_plus_tard(duree(cfg().DUREE_SESSION)), site_id))
    db.commit()
    journaliser("panel", f"{info['nom']} : clé d'en-tête propre au site posée dans Authentik")


def poser_cle_du_nouveau_nom(site_id: int, nouveau: str) -> None:
    """Le sous-domaine change : la clé du site est d'abord posée sous son nouveau nom. L'ancienne ne part qu'une
    fois le site modifié dans Authentik : une panne en route ne laisse jamais le site sans clé."""
    a = agent(site_id)
    if a is not None and a["cle_active"] and not a["revoque"]:
        assurer_mapping_cle(ak(), nouveau, a["cle"])


def retirer_cle_de_l_ancien_nom(site_id: int, ancien: str) -> None:
    a = agent(site_id)
    if a is None or not a["cle_active"] or a["revoque"]:
        return
    try:
        retirer_mapping_cle(ak(), ancien)
    except AuthentikErreur as exc:      # le site marche déjà sous son nouveau nom : un reste sans effet
        log.warning("Ancienne clé « %s » pas retirée : %s", ancien, exc)


def regenerer(site_id: int) -> str:
    """Nouveau jeton (l'ancien est refusé tout de suite) et nouvelle clé d'en-tête. Les connexions
    déjà ouvertes gardent l'ancien en-tête (Authentik le fige à la connexion) : l'ancienne clé reste
    donc acceptée le temps d'une connexion (DUREE_SESSION), puis disparaît d'elle-même."""
    a, info = agent(site_id), site_info(site_id)
    jeton, cle = secrets.token_urlsafe(32), secrets.token_urlsafe(32)
    if a["cle_active"] and info and site_id != PASSERELLE:
        _poser_cle_authentik(info, cle)     # d'abord Authentik : en cas d'erreur, rien ne change
    db = get_db()
    db.execute("""UPDATE agents SET jeton = ?, jeton_sha = ?, cle = ?, ancienne_cle = ?, ancienne_jusqua = ?,
                  revoque = 0, connecte = 0 WHERE site_id = ?""",
               (jeton, _sha(jeton), cle, a["cle"] if a["cle_active"] else "",
                _plus_tard(duree(cfg().DUREE_SESSION)) if a["cle_active"] else "", site_id))
    _annuler_ordres(site_id, "Clé régénérée : ordre annulé.")
    db.commit()
    return jeton


def _remettre_cle_commune(info: dict) -> None:
    """Authentik renvoie la clé commune à ce site (comme avant le panel) ; la clé propre au site disparaît."""
    a_k = ak()
    s = get_db().execute("SELECT ak_provider FROM sites WHERE id = ?", (info["id"],)).fetchone()
    if s and s["ak_provider"]:
        a_k.patch(f"/providers/proxy/{s['ak_provider']}/", {"property_mappings": mappings_proxy(a_k)})
    retirer_mapping_cle(a_k, info["sous_domaine"])


def revoquer(site_id: int) -> None:
    """Coupe l'agent : son jeton est refusé, mais le site reste ouvert. Authentik renvoie la clé commune et
    l'agent reçoit une dernière fois un site.json qui ne contient qu'elle (comme un site pas branché)."""
    a, info = agent(site_id), site_info(site_id)
    if a["cle_active"] and info and site_id != PASSERELLE:
        _remettre_cle_commune(info)
    db = get_db()
    db.execute("UPDATE agents SET revoque = 1, cle_active = 0, ancienne_cle = '', ancienne_jusqua = '', "
               "commune_jusqua = '', connecte = 0 WHERE site_id = ?", (site_id,))
    _annuler_ordres(site_id, "Agent révoqué : ordre annulé.")
    db.commit()


def oublier(site_id: int) -> None:
    """Le site a été supprimé du hub : son agent et son mapping disparaissent aussi."""
    db = get_db()
    a = agent(site_id)
    if a is None:
        return
    info = site_info(site_id)
    if a["cle_active"] and info:
        try:
            retirer_mapping_cle(ak(), info["sous_domaine"])
        except AuthentikErreur as exc:
            log.warning("Mapping du site %s : %s", site_id, exc)
    db.execute("DELETE FROM agents WHERE site_id = ?", (site_id,))
    db.execute("DELETE FROM ordres WHERE site_id = ?", (site_id,))
    db.commit()


def _annuler_ordres(site_id: int, message: str) -> None:
    get_db().execute("UPDATE ordres SET etat = 'echec', message = ?, fini_le = datetime('now'), "
                     "maj_le = datetime('now') WHERE site_id = ? AND etat IN ('attente', 'envoye', 'en_cours')",
                     (message, site_id))


# ------------------------------------------------------------------ ordres
def ordonner(site_id: int, action: str, params: dict | None = None, par: str = "", lot: str = "") -> int:
    """Ajoute un ordre pour l'agent du site. Lève ValueError si l'ordre est refusé."""
    if action not in ACTIONS:
        raise ValueError(f"Action « {action} » inconnue.")
    a = agent(site_id)
    if a is None or a["revoque"]:
        raise ValueError("Ce site n'a pas d'agent branché.")
    params = dict(params or {})
    if action in ("sauvegarder", "restaurer") and par != "agent":
        raise ValueError("Les sauvegardes du panel sont retirées : Proxmox Backup Server s'en charge.")
    if action in ("restaurer", "supprimer_sauvegarde") and not RE_ID_SAUVEGARDE.match(str(params.get("id", ""))):
        raise ValueError("Sauvegarde inconnue.")
    if action == "sauvegarder":
        params.setdefault("raison", "manuelle")
        if not re.fullmatch(r"[a-z][a-z-]{0,19}", str(params["raison"])):
            raise ValueError("Raison invalide.")
    if action == "journal_service":
        params["lignes"] = max(1, min(500, int(params.get("lignes") or 100)))
    if ACTIONS[action]:
        params["garder"] = sauvegardes_gardees()
        deja = get_db().execute("SELECT id FROM ordres WHERE site_id = ? AND action = ? AND etat IN "
                                "('attente', 'envoye', 'en_cours')", (site_id, action)).fetchone()
        if deja:
            return deja["id"]       # déjà demandé : pas de double
    cur = get_db().execute("INSERT INTO ordres (site_id, action, params, qui, lot) VALUES (?, ?, ?, ?, ?)",
                           (site_id, action, json.dumps(params), par, lot))
    get_db().commit()
    return cur.lastrowid


def _a_envoyer(site_id: int) -> list[dict]:
    """Les ordres à remettre à l'agent maintenant (une seule action lourde à la fois)."""
    db = get_db()
    lourde_en_cours = db.execute(
        "SELECT 1 FROM ordres WHERE site_id = ? AND etat IN ('envoye', 'en_cours') AND action IN (%s)"
        % ",".join("?" * sum(ACTIONS.values())), (site_id, *[k for k, v in ACTIONS.items() if v])).fetchone()
    sortie = []
    for o in db.execute("SELECT * FROM ordres WHERE site_id = ? AND etat = 'attente' ORDER BY id", (site_id,)):
        if ACTIONS.get(o["action"]):
            if lourde_en_cours:
                continue
            lourde_en_cours = True
        sortie.append({"id": o["id"], "action": o["action"], "params": lire_json(o["params"], {})})
        db.execute("UPDATE ordres SET etat = 'envoye', maj_le = datetime('now') WHERE id = ?", (o["id"],))
    return sortie


def _resultat(a, r: dict) -> None:
    """L'avancement d'un ordre envoyé par l'agent (journal en direct, puis fini ou échec)."""
    try:
        oid = int(r.get("ordre"))
    except (TypeError, ValueError):
        return
    if oid <= 0:
        return      # ordre lancé par l'agent lui-même (sa propre mise à jour) : rien à ranger
    db = get_db()
    o = db.execute("SELECT * FROM ordres WHERE id = ? AND site_id = ?", (oid, a["site_id"])).fetchone()
    if not o or o["etat"] in ("fini", "echec"):
        return
    etat = r.get("etat") if r.get("etat") in ("en_cours", "fini", "echec") else "en_cours"
    journal = (o["journal"] + ("\n" if o["journal"] and r.get("journal") else "") + str(r.get("journal") or ""))[-100_000:]
    resultat = r.get("resultat")
    texte_resultat = json.dumps(resultat, ensure_ascii=False)[:300_000] if resultat is not None else o["resultat"]
    if o["action"] == "chercher_maj":
        texte_resultat = ""     # gardé dans agents.maj_dispo : inutile de l'écrire encore à chaque recherche (5 min)
    message = str(r.get("message") or "")[:500]
    db.execute("UPDATE ordres SET etat = ?, journal = ?, resultat = ?, message = ?, maj_le = datetime('now'), "
               "fini_le = CASE WHEN ? IN ('fini', 'echec') THEN datetime('now') END WHERE id = ?",
               (etat, journal, texte_resultat, message, etat, oid))
    if etat in ("fini", "echec"):
        _apres(a, o, etat, resultat if isinstance(resultat, (dict, list)) else {}, message)


def _dispo(r: dict) -> dict:
    """Ce qu'on garde d'une recherche : des listes et des textes bornés (un JSON coupé au milieu ne se relit plus)."""
    from ..nouveautes import normaliser
    commits = r.get("commits") if isinstance(r.get("commits"), list) else []
    notes = r.get("notes") if isinstance(r.get("notes"), list) else []
    try:
        nombre = int(r.get("nombre") or 0)
    except (TypeError, ValueError):
        nombre = 0
    notes = [n for n in map(normaliser, notes[:8]) if n and (n["version"] or n["titre"])]
    return {"nombre": nombre, "version": str(r.get("version") or "")[:40],
            "commits": [str(c)[:300] for c in commits[:31]], "notes": notes}


def _apres(a, o, etat: str, resultat, message: str) -> None:
    """Ce que le hub retient d'un ordre fini (tableau de bord, alertes, journal)."""
    db, sid, action = get_db(), a["site_id"], o["action"]
    nom = (site_info(sid) or {"nom": f"site {sid}"})["nom"]
    if action == "etat" and etat == "fini" and isinstance(resultat, dict):
        db.execute("UPDATE agents SET etat = ?, etat_le = datetime('now') WHERE site_id = ?",
                   (json.dumps(resultat, ensure_ascii=False)[:64_000], sid))
    elif action == "chercher_maj" and etat == "fini" and isinstance(resultat, dict):
        db.execute("UPDATE agents SET maj_dispo = ?, maj_cherchee_le = datetime('now') WHERE site_id = ?",
                   (json.dumps(_dispo(resultat), ensure_ascii=False), sid))
    elif action == "chercher_maj" and etat == "echec":
        dispo = lire_json(a["maj_dispo"], {})       # ce qu'on savait reste ; la prochaine recherche réussie efface le raté
        dispo["ratee"] = {"depuis": (dispo.get("ratee") or {}).get("depuis") or time.time(), "message": message[:200]}
        db.execute("UPDATE agents SET maj_dispo = ? WHERE site_id = ?", (json.dumps(dispo, ensure_ascii=False), sid))
    elif action == "lister_sauvegardes" and etat == "fini" and isinstance(resultat, list):
        db.execute("UPDATE agents SET sauvegardes = ? WHERE site_id = ?", (json.dumps(resultat)[:64_000], sid))
    elif action == "supprimer_sauvegarde" and etat == "fini":
        if isinstance(resultat, dict) and isinstance(resultat.get("sauvegardes"), list):
            db.execute("UPDATE agents SET sauvegardes = ? WHERE site_id = ?",
                       (json.dumps(resultat["sauvegardes"])[:64_000], sid))
        if o["qui"] != "panel":      # le ménage automatique ne remplit pas le Journal
            journaliser(o["qui"] or "panel", f"{nom} : sauvegarde {resultat.get('supprimee', '') if isinstance(resultat, dict) else ''} supprimée")
    elif action == "sauvegarder":
        if isinstance(resultat, dict) and isinstance(resultat.get("sauvegardes"), list):
            db.execute("UPDATE agents SET sauvegardes = ? WHERE site_id = ?",
                       (json.dumps(resultat["sauvegardes"])[:64_000], sid))
    elif action == "mettre_a_jour":
        if etat == "fini":
            # « Déjà à jour » aussi : la mise à jour annoncée n'en était pas une, on ne la propose plus.
            db.execute("UPDATE agents SET maj_dispo = '{\"nombre\": 0}' WHERE site_id = ?", (sid,))
        if etat == "fini" and isinstance(resultat, dict) and resultat.get("demande"):
            # Logiciel PC : l'agent a passé la demande ; le logiciel se met à jour lui-même puis redémarre.
            journaliser(o["qui"] or "panel", f"{nom} : mise à jour demandée au logiciel")
        elif etat == "fini" and isinstance(resultat, dict) and not resultat.get("deja_a_jour"):
            _alerter("site_maj_reussie", sid, f"Mise à jour faite (version {resultat.get('version') or '?'}).",
                     version=resultat.get("version") or "")
            journaliser(o["qui"] or "panel", f"{nom} : mis à jour (version {resultat.get('version') or '?'})")
        elif etat == "echec":
            _alerter("site_maj_annulee", sid, message or "La mise à jour n'a pas marché : retour à la version d'avant.")
            journaliser(o["qui"] or "panel", f"{nom} : mise à jour annulée ({message[:120]})")
    elif action == "lire_idees" and etat == "fini" and isinstance(resultat, dict):
        from ..idees import garder
        garder(sid, str(resultat.get("idees") or ""))
    elif action in ("revenir", "restaurer", "redemarrer") and etat == "fini":
        journaliser(o["qui"] or "panel", f"{nom} : {LIBELLES[action].lower()} faite")
    if ACTIONS.get(action):
        # Après une action lourde : on relève l'état et la liste des sauvegardes.
        suites = ("etat", "lister_sauvegardes") + (("chercher_maj",) if action in ("mettre_a_jour", "revenir", "restaurer") else ())
        for suite in suites:
            db.execute("INSERT INTO ordres (site_id, action, qui) VALUES (?, ?, 'panel')", (sid, suite))


# ------------------------------------------------------------------ veille (tâche de fond)
_DEMARRE = time.monotonic()
_DERNIER_PASSAGE = [0.0]     # monotonic du dernier passage de la veille (le hub bloqué = les agents ne sont pas en cause)


def veiller(_app=None) -> None:
    """Toutes les 5 s : agents muets, ordres bloqués, passage aux clés par site, recherche de MAJ."""
    global _DEMARRE
    db = get_db()
    maintenant_m = time.monotonic()
    if _DERNIER_PASSAGE[0] and maintenant_m - _DERNIER_PASSAGE[0] > MUET_S / 2:
        # La veille elle-même n'a pas tourné pendant plus de 30 s : c'est le hub qui était bloqué (base occupée,
        # machine surchargée). On laisse aux agents le temps de revenir, comme après un démarrage (17/12/2026).
        _DEMARRE = maintenant_m
    _DERNIER_PASSAGE[0] = maintenant_m
    if maintenant_m - _DEMARRE < DEMARRAGE_S:
        return
    limite = (datetime.now(timezone.utc) - timedelta(seconds=MUET_S)).strftime("%Y-%m-%d %H:%M:%S")
    muets = db.execute("SELECT * FROM agents WHERE connecte = 1 AND vu_le < ?", (limite,)).fetchall()
    sites_muets = [a for a in muets if not est_logiciel(a["site_id"])]
    connectes = db.execute("SELECT COUNT(*) FROM agents WHERE connecte = 1 AND revoque = 0").fetchone()[0]
    # Tous les agents (au moins 3) se taisent au même moment : ce n'est pas chaque site qui tombe, c'est le hub
    # (ou son réseau) qui ne les entend plus. Une ligne au Journal, pas une rafale d'alertes (17/12/2026).
    tous_ensemble = len(sites_muets) >= 3 and len(muets) >= connectes
    if tous_ensemble:
        journaliser("panel", f"{len(sites_muets)} agents se sont tus en même temps : le hub ne les entendait plus "
                             "(pas d'alerte, ils reviennent seuls)")
    for a in muets:
        db.execute("UPDATE agents SET connecte = 0 WHERE site_id = ?", (a["site_id"],))
        db.commit()
        nom = (site_info(a["site_id"]) or {"nom": "?"})["nom"]
        if est_logiciel(a["site_id"]):
            # Un PC s'éteint tous les jours : éteint n'est pas en panne, aucune alerte.
            journaliser("panel", f"{nom} : éteint")
            continue
        if tous_ensemble:
            continue
        journaliser("panel", f"{nom} : agent déconnecté")
        db.commit()
    _alerter_muets(maintenant_m)
    db.execute("UPDATE ordres SET etat = 'echec', message = 'L''agent n''a plus donné de nouvelles : ordre abandonné.', "
               "fini_le = datetime('now') WHERE etat IN ('envoye', 'en_cours') AND maj_le < datetime('now', ?)",
               (f"-{ORDRE_MAX_MIN} minutes",))
    db.execute("UPDATE ordres SET etat = 'echec', message = 'Agent injoignable : ordre annulé.', "
               "fini_le = datetime('now') WHERE etat = 'attente' AND cree_le < datetime('now', ?)",
               (f"-{ATTENTE_MAX_MIN} minutes",))
    db.execute("DELETE FROM ordres WHERE cree_le < datetime('now', '-30 days')")
    # Les recherches toutes les 5 min ne s'entassent pas : celles du panel finies partent au bout d'un jour.
    db.execute("DELETE FROM ordres WHERE qui = 'panel' AND action IN ('chercher_maj', 'etat') AND etat IN ('fini', 'echec') "
               "AND cree_le < datetime('now', '-1 day')")
    db.execute("DELETE FROM agents WHERE site_id != 0 AND site_id NOT IN (SELECT id FROM sites)")
    db.commit()
    for a in db.execute("SELECT * FROM agents WHERE connecte = 1 AND revoque = 0").fetchall():
        etat = lire_json(a["etat"], {})
        if not a["cle_active"] and a["site_id"] != PASSERELLE and etat.get("genre") != "logiciel" \
                and ("identite" in (etat.get("modules") or []) or a["kit_lit"]):
            try:
                activer_cle(a["site_id"])
            except (AuthentikErreur, ValueError) as exc:
                log.warning("Clé du site %s : %s", a["site_id"], exc)
        if not a["maj_cherchee_le"] or a["maj_cherchee_le"] < (
                datetime.now(timezone.utc) - timedelta(minutes=RECHERCHE_MIN)).strftime("%Y-%m-%d %H:%M:%S"):
            db.execute("UPDATE agents SET maj_cherchee_le = datetime('now') WHERE site_id = ?", (a["site_id"],))
            db.commit()
            ordonner(a["site_id"], "chercher_maj", par="panel")
        _surveiller_disque(a)
        _menage_sauvegardes(a, etat)
    _surveiller_disque_du_hub()


def _alerter_muets(maintenant_m: float) -> None:
    """« Agent sans nouvelles » : une alerte par silence de plus de 10 min. Pas d'alerte en maintenance, ni si le
    site est lui-même en panne (« Un site ne répond plus » est déjà partie), ni quand plus aucun agent ne parle
    (c'est le hub qui n'entend plus). Dès que la raison disparaît et que l'agent se tait toujours, elle part."""
    if maintenant_m - _DEMARRE < ALERTE_MUET_MIN * 60:
        return      # le hub vient de démarrer (ou était bloqué) : le silence peut venir de lui
    db = get_db()
    suivis = [a for a in db.execute("SELECT * FROM agents WHERE revoque = 0 AND vu_le != ''").fetchall()
              if not est_logiciel(a["site_id"])]
    if len(suivis) >= 3 and not any(a["connecte"] for a in suivis):
        return
    limite = (datetime.now(timezone.utc) - timedelta(minutes=ALERTE_MUET_MIN)).strftime("%Y-%m-%d %H:%M:%S")
    for a in suivis:
        if a["connecte"] or a["vu_le"] >= limite or a["muet_alerte"] == a["vu_le"] or en_maintenance(a["site_id"]):
            continue
        if db.execute("SELECT 1 FROM surveillance WHERE site_id = ? AND etat = 'panne'", (a["site_id"],)).fetchone():
            continue
        db.execute("UPDATE agents SET muet_alerte = vu_le WHERE site_id = ?", (a["site_id"],))
        db.commit()
        _alerter("agent_deconnecte", a["site_id"],
                 f"L'agent ne donne plus de nouvelles depuis plus de {ALERTE_MUET_MIN} minutes.", depuis=a["vu_le"])


def _menage_sauvegardes(a, etat: dict) -> None:
    """Les anciennes sauvegardes (avant le 17/12/2026, jusqu'à 10 par site) sont effacées : on ne garde que la plus
    récente, celle d'avant la dernière mise à jour. Une suppression à la fois, sans jamais déranger une action."""
    if etat.get("genre") == "logiciel":
        return
    db = get_db()
    if db.execute("SELECT 1 FROM ordres WHERE site_id = ? AND etat IN ('attente', 'envoye', 'en_cours') "
                  "AND action IN ('lister_sauvegardes', 'supprimer_sauvegarde', 'sauvegarder', 'restaurer', "
                  "'mettre_a_jour', 'revenir')", (a["site_id"],)).fetchone():
        return
    liste = lire_json(a["sauvegardes"], [])
    try:
        annoncees = int(etat.get("sauvegardes") or 0)
    except (TypeError, ValueError):
        annoncees = 0
    if len(liste) > 1:
        sid = str((liste[-1] or {}).get("id") or "")
        if RE_ID_SAUVEGARDE.match(sid):
            ordonner(a["site_id"], "supprimer_sauvegarde", {"id": sid}, par="panel")
    elif annoncees > max(1, len(liste)):
        ordonner(a["site_id"], "lister_sauvegardes", par="panel")


def _surveiller_disque(a) -> None:
    """Disque presque plein : une alerte BotPanel, au plus une par jour et par site. Un disque plein casse tout
    sans bruit (base du hub, sauvegardes) : on prévient avant (17/12/2026, la Passerelle était à 6 %)."""
    etat = lire_json(a["etat"], {})
    if etat.get("genre") == "logiciel":
        return
    try:
        libre = float(etat.get("disque_libre_pct"))
    except (TypeError, ValueError):
        return
    _alerte_disque(a["site_id"], libre)


def _surveiller_disque_du_hub() -> None:
    """Le disque de la Passerelle, lu par le hub lui-même (son dossier de données est sur le disque du LXC) :
    l'alerte part même si l'agent de la Passerelle n'est pas branché (21/12/2026, disque plein → erreur 502)."""
    try:
        u = shutil.disk_usage(cfg().DATA_DIR)
    except OSError:
        return
    if u.total:
        _alerte_disque(PASSERELLE, 100 * u.free / u.total)


DISQUE_URGENT = 10      # % de place libre


def _alerte_disque(site_id: int, libre: float) -> None:
    from ..alertes import seuils
    if libre >= int(seuils.lire()["disque"]):      # 20 % sans choix de Noë (Paramètres → Mes alertes)
        return
    db = get_db()
    # Sous 10 %, le site peut s'arrêter : c'est une urgence, même si « presque plein » est déjà parti aujourd'hui.
    type_ = "disque_urgence" if libre < DISQUE_URGENT else "disque_presque_plein"
    if db.execute("SELECT 1 FROM alertes WHERE type IN (?, 'disque_urgence') AND site_id = ? "
                  "AND quand > datetime('now', '-1 day')", (type_, site_id)).fetchone():
        return
    _alerter(type_, site_id, f"Il ne reste que {libre:.0f} % de place sur le disque.",
             libre=f"{libre:.0f} %")


def chercher_si_ancien(site_ids: list[int] | None = None, secondes: int = 60) -> None:
    """Quelqu'un regarde les mises à jour (panel, Paramètres → Mise à jour) : relance la recherche sur GitHub
    si la dernière date de plus d'une minute, sans attendre la tâche des 5 minutes. Au plus une par minute."""
    db = get_db()
    limite = (datetime.now(timezone.utc) - timedelta(seconds=secondes)).strftime("%Y-%m-%d %H:%M:%S")
    sql = "SELECT site_id FROM agents WHERE connecte = 1 AND revoque = 0 AND (maj_cherchee_le IS NULL OR maj_cherchee_le < ?)"
    args: list = [limite]
    if site_ids is not None:
        sql += f" AND site_id IN ({','.join('?' * len(site_ids))})" if site_ids else " AND 0"
        args += list(site_ids)
    a_chercher = [a["site_id"] for a in db.execute(sql, args).fetchall()]
    if not a_chercher:
        return
    # Une page qui s'ouvre ne doit jamais attendre la base (clic sur « Sites » qui traînait, 17/12/2026) : si une
    # écriture est en cours, on attend à peine, puis on laisse faire la tâche des 5 minutes.
    # (0,2 s depuis le 22/12/2026 : attendre plus se voyait.)
    with attente_courte(0.2):
        try:
            for sid in a_chercher:
                db.execute("UPDATE agents SET maj_cherchee_le = datetime('now') WHERE site_id = ?", (sid,))
                db.execute("INSERT INTO ordres (site_id, action, params, qui) VALUES (?, 'chercher_maj', '{}', 'panel')", (sid,))
            db.commit()
        except sqlite3.OperationalError:
            db.rollback()


RATEE_MIN = 30     # une recherche ratée se dit après ce temps : GitHub absent cinq minutes n'est pas un problème


def recherche_ratee(a) -> dict | None:
    """{depuis, message} quand plus aucune recherche de mise à jour n'aboutit, sinon None. « À jour » serait faux : on ne
    sait pas (FuelLog, 29/12/2026 : trois jours « à jour » alors que chaque recherche échouait)."""
    x = lire_json(a["maj_dispo"], {}).get("ratee") if a else None
    if not x or time.time() - float(x.get("depuis") or 0) < RATEE_MIN * 60:
        return None
    return {"depuis": datetime.fromtimestamp(x["depuis"], timezone.utc).strftime("%Y-%m-%d %H:%M:%S"),
            "message": str(x.get("message") or "")}


def nouveautes_de(a) -> dict:
    """Ce qui attend sur GitHub pour un site : {nombre, version, commits}. La version est vide quand c'est déjà celle en
    place (un changement sans nouvelle version, ou le kit commun venu du hub) : « version 31.1.0 prête » sur un site en
    31.1.0 ne voulait rien dire (24/12/2026)."""
    maj = lire_json(a["maj_dispo"], {}) if a else {}
    if maj.get("version") and maj["version"] == lire_json(a["etat"], {}).get("version"):
        maj["version"] = ""
    return maj


def deja_a_jour(a) -> bool:
    """La dernière recherche a répondu « rien de nouveau ». Pas encore cherché : on ne sait pas, donc non."""
    maj = lire_json(a["maj_dispo"], {})
    return "nombre" in maj and not int(maj["nombre"] or 0)


def a_mettre_a_jour() -> list[str]:
    """Les noms des sites (Passerelle comprise) qui ont du nouveau sur GitHub : menu, accueil."""
    out = []
    for a in get_db().execute("SELECT site_id, maj_dispo FROM agents WHERE revoque = 0 ORDER BY site_id"):
        if int(lire_json(a["maj_dispo"], {}).get("nombre") or 0) > 0:
            out.append((site_info(a["site_id"]) or {"nom": f"site {a['site_id']}"})["nom"])
    return out


_VERIF: dict = {}


def binaires_conformes() -> bool | None:
    """Les binaires servis ont-ils les empreintes de SHA256SUMS ? None : pas de binaire (développement)."""
    d = dossier_agent()
    try:
        sums = (d / "SHA256SUMS").read_text(encoding="utf-8")
    except OSError:
        return None
    cle = (str(d), sums)
    if cle not in _VERIF:
        ok = True
        for ligne in sums.splitlines():
            morceaux = ligne.split()
            if len(morceaux) != 2:
                continue
            try:
                ok &= hashlib.sha256((d / morceaux[1].lstrip("*")).read_bytes()).hexdigest() == morceaux[0]
            except OSError:
                ok = False
        _VERIF.clear()
        _VERIF[cle] = ok
    return _VERIF[cle]


def _statut() -> list[str]:
    if binaires_conformes() is False:
        return ["Les binaires de l'agent servis par le hub ne correspondent pas à SHA256SUMS : "
                "les agents les refuseront (relancer agent/construire.sh et committer SHA256SUMS)."]
    return []


CONTRAT = Contrat(
    id="agents", titre="Agents", statut=_statut,
    description="L'agent de chaque LXC : branchement, clés, ordres (mises à jour, sauvegardes…).",
    schema=SCHEMA, migrer=migrer,
    demarrer=lambda app: tache_unique(app, "agents", 5, veiller),
)


# ------------------------------------------------------------------ quand les agents doivent-ils répondre vite ?
PAGES_REGARDEES = ("/panel", "/api/panel", "/api/mcp", "/nouveau", "/telephone")      # et l'accueil
_REGARDE_NOTE = [0.0]


def _marque_regard() -> Path:
    return Path(cfg().DATA_DIR) / "panel-regarde"


def noter_regard() -> None:
    """Quelqu'un est sur le panel : les agents répondent toutes les 5 s pendant 3 min. Un fichier vide, dont seule la
    date compte (les deux processus de gunicorn la voient) : rien n'est écrit dans la base."""
    if time.monotonic() - _REGARDE_NOTE[0] < 20:
        return
    _REGARDE_NOTE[0] = time.monotonic()
    try:
        _marque_regard().touch()
    except OSError:
        log.warning("« panel-regarde » impossible à écrire : les agents répondent toutes les %s s", ATTENTE_CALME_S)


def attente(site_id: int) -> int:
    """Dans combien de secondes l'agent doit revenir."""
    try:
        if time.time() - _marque_regard().stat().st_mtime < REGARDE_S:
            return ATTENTE_VIVE_S
    except OSError:
        pass
    if get_db().execute("SELECT 1 FROM ordres WHERE site_id = ? AND etat IN ('attente', 'envoye', 'en_cours')",
                        (site_id,)).fetchone():
        return ATTENTE_VIVE_S
    return ATTENTE_CALME_S


@bp.after_app_request
def _regard(rep):
    if (request.path == "/" or request.path.startswith(PAGES_REGARDEES)) and rep.status_code < 300:
        noter_regard()
    return rep


# ------------------------------------------------------------------ API de l'agent (jeton)
@bp.before_request
def _taille():
    if request.path.startswith("/api/agent/"):
        request.max_content_length = 2 * 1024 * 1024    # journaux et résultats (idées, journal du service)


@bp.post("/api/agent/v1/battement")
def battement():
    a = agent_du_jeton()
    if a is None or a["revoque"] == 2:
        return json_err("Jeton refusé.", 401)
    sid = a["site_id"]
    db = get_db()
    if a["revoque"] == 1:
        # Révoqué : on ne remet plus que la coupure (site.json sans clé), puis plus rien.
        return jsonify({"ordres": [], "config": config_site(sid)["empreinte"]})
    corps = request.get_json(silent=True) or {}
    try:
        with attente_courte(3):
            ordres = _recevoir_battement(a, corps)
    except sqlite3.OperationalError as exc:
        # Base occupée : l'agent garde ses résultats et revient dans quelques secondes. On ne retient pas un fil du hub 15 s.
        db.rollback()
        log.warning("Battement du site %s remis au suivant : %s", sid, exc)
        return json_err("Le hub est occupé, réessaie.", 503)
    return jsonify({"ordres": ordres, "config": config_site(sid)["empreinte"],
                    "agent_voulu": version_agent_servie(), "branche": a["branche"] or branche_suivie(),
                    "branche_hub": branche_hub(),
                    "garder": sauvegardes_gardees(), "attente": attente(sid)})


def _recevoir_battement(a, corps: dict) -> list[dict]:
    """Range ce que dit l'agent et rend ses ordres. Rien de neuf = rien d'écrit : un battement toutes les 5 s par
    agent, c'était plus de 100 000 écritures par jour, qui se gênaient entre elles (22/12/2026)."""
    db, sid = get_db(), a["site_id"]
    version = str(corps.get("agent") or "")[:20]
    recent = (datetime.now(timezone.utc) - timedelta(seconds=VU_S)).strftime("%Y-%m-%d %H:%M:%S")
    if not a["connecte"] or a["version"] != version or a["vu_le"] < recent:
        db.execute("UPDATE agents SET vu_le = datetime('now'), connecte = 1, version = ? WHERE site_id = ?", (version, sid))
    if isinstance(corps.get("etat"), dict):
        etat = json.dumps(corps["etat"], ensure_ascii=False)[:64_000]
        if etat != a["etat"]:
            db.execute("UPDATE agents SET etat = ?, etat_le = datetime('now') WHERE site_id = ?", (etat, sid))
    if not a["connecte"] and a["vu_le"]:
        journaliser("panel", f"{(site_info(sid) or {'nom': '?'})['nom']} : "
                             f"{'allumé' if est_logiciel(sid) else 'agent reconnecté'}")
    for r in (corps.get("resultats") or [])[:50]:
        if isinstance(r, dict):
            _resultat(a, r)
    if est_logiciel(sid):
        _recevoir_du_logiciel(sid, corps)
    ordres = _a_envoyer(sid)
    db.commit()
    return ordres


def _recevoir_du_logiciel(sid: int, corps: dict) -> None:
    """Le hub ne peut pas appeler un PC : ce qu'il va chercher chez un site (nouveautés, erreurs) arrive ici,
    avec le battement de l'agent du logiciel."""
    if isinstance(corps.get("nouveautes"), list):
        try:
            from ..nouveautes import ranger
            ranger(sid, corps["nouveautes"][:50])
        except Exception:  # noqa: BLE001 — le battement passe toujours
            log.exception("Nouveautés du logiciel %s", sid)
    if isinstance(corps.get("erreurs"), list):
        try:
            from ..erreurs import recevoir
            recevoir(sid, corps["erreurs"][:200])
        except Exception:  # noqa: BLE001
            log.exception("Erreurs du logiciel %s", sid)


@bp.get("/api/agent/v1/config")
def config():
    a = agent_du_jeton()
    if a is None or a["revoque"] == 2:
        return json_err("Jeton refusé.", 401)
    corps = config_site(a["site_id"])
    if a["revoque"] == 1:
        db = get_db()     # la coupure est remise : le jeton ne vaut plus rien
        if (site_info(a["site_id"]) or {}).get("sans_agent"):
            db.execute("DELETE FROM agents WHERE site_id = ?", (a["site_id"],))   # passé « sans agent » : plus rien à garder
            db.commit()
            return jsonify(corps)
        db.execute("UPDATE agents SET revoque = 2, jeton = '', jeton_sha = '' WHERE site_id = ?", (a["site_id"],))
        db.commit()
    return jsonify(corps)


# ------------------------------------------------------------------ fichiers publics de l'agent
@bp.get("/agent/installer.sh")
def installer():
    texte = render_template("agents/installer.sh", hub=cfg().HUB_URL, branche=branche_suivie(),
                            branche_hub=branche_hub(),
                            depot=os.environ.get("AGENT_DEPOT", "https://raw.githubusercontent.com/SuperNon0/site"))
    return Response(texte, mimetype="text/x-shellscript", headers={"Cache-Control": "no-store"})


@bp.get("/agent/installer.ps1")
def installer_windows():
    texte = render_template("agents/installer.ps1", hub=cfg().HUB_URL, branche_hub=branche_hub(),
                            depot=os.environ.get("AGENT_DEPOT", "https://raw.githubusercontent.com/SuperNon0/site"))
    return Response(texte, mimetype="text/plain", headers={"Cache-Control": "no-store"})


@bp.get("/agent/passerelle-agent-windows-amd64.exe")
def binaire_windows():
    """L'agent du logiciel PC (genre « logiciel »). Vérifié par SHA256SUMS comme les autres."""
    chemin = dossier_agent() / "passerelle-agent-windows-amd64.exe"
    if not chemin.is_file():
        abort(404)
    return send_file(chemin, mimetype="application/octet-stream", max_age=0)


@bp.get("/agent/passerelle-agent-linux-<arch>")
def binaire(arch):
    if arch not in ("amd64", "arm64"):
        abort(404)
    chemin = dossier_agent() / f"passerelle-agent-linux-{arch}"
    if not chemin.is_file():
        abort(404)
    return send_file(chemin, mimetype="application/octet-stream", max_age=0)


# ------------------------------------------------------------------ API des admins (panel)
def _site_ou_404(site_id: int) -> dict:
    info = site_info(site_id)
    if info is None:
        abort(404)
    return info


@bp.post("/api/panel/sites/<int:site_id>/agent")
@admin
def api_brancher(site_id):
    info = _site_ou_404(site_id)
    d = request.get_json(silent=True) or {}
    dossier = str(d.get("dossier") or "").strip().rstrip("/")
    branche = str(d.get("branche") or "").strip()
    instance = str(d.get("instance") or "").strip().lower()
    if info.get("genre") == "logiciel":
        return _brancher_logiciel(site_id, info, str(d.get("dossier") or "").strip())
    if instance and not RE_INSTANCE.match(instance):
        return json_err("Nom d'instance : lettres minuscules, chiffres et tirets (ex. essai-node).", 422, champ="instance")
    if not RE_DOSSIER.match(dossier):
        return json_err("Écris le dossier du site dans son LXC, par exemple /opt/cine.", 422, champ="dossier")
    if branche and not RE_BRANCHE.match(branche):
        return json_err("Nom de branche invalide.", 422, champ="branche")
    a = agent(site_id)
    if a is not None and not a["revoque"]:
        return json_err("Ce site a déjà un agent : utilise « Régénérer la clé » pour en changer.", 409)
    jeton = brancher(site_id, dossier, branche, instance)
    journaliser(qui(), f"{info['nom']} : agent branché ({dossier})")
    return jsonify({"ok": True, "commande": commande_installation(jeton, dossier, branche, instance)})


def _brancher_logiciel(site_id: int, info: dict, dossier: str):
    if not RE_DOSSIER_WINDOWS.match(dossier):
        return json_err(r"Écris le dossier du logiciel sur le PC, par exemple %LOCALAPPDATA%\Programs\MultiOutils\resources.",
                        422, champ="dossier")
    a = agent(site_id)
    if a is not None and not a["revoque"]:
        return json_err("Ce logiciel a déjà un agent : utilise « Régénérer la clé » pour en changer.", 409)
    from ...identite import visiteur
    jeton = brancher(site_id, dossier, pour=getattr(visiteur(), "email", ""))
    journaliser(qui(), f"{info['nom']} : agent branché ({dossier})")
    return jsonify({"ok": True, "commande": commande_installation_windows(jeton, dossier), "genre": "logiciel"})


def commande_pour(site_id: int, jeton: str, a) -> str:
    """La commande à coller : PowerShell pour un logiciel PC, bash pour un LXC."""
    if est_logiciel(site_id):
        return commande_installation_windows(jeton, a["dossier"])
    return commande_installation(jeton, a["dossier"], a["branche"], a["instance"])


@bp.post("/api/panel/sites/<int:site_id>/agent/regenerer")
@admin
def api_regenerer(site_id):
    info = _site_ou_404(site_id)
    a = agent(site_id)
    if a is None:
        return json_err("Ce site n'a pas d'agent.", 404)
    try:
        jeton = regenerer(site_id)
    except (AuthentikErreur, ValueError) as exc:
        return json_err(f"Authentik n'a pas pris la nouvelle clé, rien n'a changé : {exc}", 502)
    journaliser(qui(), f"{info['nom']} : clé de l'agent régénérée")
    return jsonify({"ok": True, "commande": commande_pour(site_id, jeton, a), "genre": info.get("genre", "site"),
                    "message": "Nouvelle clé prête. L'ancien jeton est refusé : colle la nouvelle commande."})


@bp.post("/api/panel/sites/<int:site_id>/agent/revoquer")
@admin
def api_revoquer(site_id):
    info = _site_ou_404(site_id)
    if agent(site_id) is None:
        return json_err("Ce site n'a pas d'agent.", 404)
    try:
        revoquer(site_id)
    except (AuthentikErreur, ValueError) as exc:
        return json_err(f"Authentik refuse le changement, rien n'a été coupé : {exc}", 502)
    journaliser(qui(), f"{info['nom']} : agent révoqué")
    return jsonify({"ok": True, "message": "Agent révoqué. Le site reste ouvert (clé commune) jusqu'à un nouveau branchement."})


@bp.post("/api/panel/sites/<int:site_id>/ordres")
@admin
def api_ordonner(site_id):
    info = _site_ou_404(site_id)
    d = request.get_json(silent=True) or {}
    action = str(d.get("action") or "")
    params = d.get("params") if isinstance(d.get("params"), dict) else {}
    try:
        oid = ordonner(site_id, action, params, par=qui())
    except ValueError as exc:
        return json_err(str(exc), 422)
    if ACTIONS[action]:
        journaliser(qui(), f"{info['nom']} : {LIBELLES[action].lower()} demandée")
    return jsonify({"ok": True, "ordre": oid})


def ordre_dict(o) -> dict:
    return {"id": o["id"], "site": o["site_id"], "action": o["action"], "libelle": LIBELLES.get(o["action"], o["action"]),
            "etat": o["etat"], "journal": o["journal"], "message": o["message"], "resultat": lire_json(o["resultat"], None),
            "qui": o["qui"], "cree_le": o["cree_le"], "fini_le": o["fini_le"]}


@bp.get("/api/panel/ordres/<int:oid>")
@admin
def api_ordre(oid):
    o = get_db().execute("SELECT * FROM ordres WHERE id = ?", (oid,)).fetchone()
    if not o:
        abort(404)
    return jsonify({"ok": True, "ordre": ordre_dict(o)})


@bp.get("/api/panel/sites/<int:site_id>/ordres")
@admin
def api_ordres(site_id):
    _site_ou_404(site_id)
    lignes = get_db().execute("SELECT * FROM ordres WHERE site_id = ? AND qui != 'panel' ORDER BY id DESC LIMIT 30",
                              (site_id,)).fetchall()
    return jsonify({"ok": True, "ordres": [ordre_dict(o) for o in lignes]})
