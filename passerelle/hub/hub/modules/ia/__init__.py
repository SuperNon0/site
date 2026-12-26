"""Intelligence artificielle : les petites demandes de tous les sites (lire une photo, trier un texte…) passent par le hub.

Noë, 26/12/2026 : une seule clé Anthropic, gardée ici ; aucun site ne la voit. Le site appelle son kit (kit.ia), le kit
appelle POST /api/site/v1/ia avec le jeton du site, le hub demande à Claude et rend la réponse. Le hub compte ce que
chaque site dépense et s'arrête au plafond du mois. Il ne garde ni les textes, ni les photos, ni les réponses.
"""

from __future__ import annotations

import base64
import binascii
import collections
import json
import logging
import re
import threading
import time
from datetime import datetime, timezone
from zoneinfo import ZoneInfo
import os

import anthropic
from flask import jsonify, request

from ... import reglages_hub as R
from ...db import get_db, journaliser
from ...identite import admin
from ...outils import cfg, ecrire_reglage, json_err, qui, reglage
from .. import Contrat, Section, blueprint

log = logging.getLogger(__name__)
bp = blueprint("ia", __name__)

MODELE, NOM_MODELE = "claude-haiku-5-5", "Claude Haiku 5.5"
# Dollars par million de jetons (entrée, sortie), selon la longueur de la demande :
# https://platform.claude.com/docs/en/about-claude/pricing (lu le 26/12/2026)
PRIX_COURT, PRIX_LONG, SEUIL_LONG = (0.10, 0.50), (0.50, 2.50), 100_000

PLAFONDS = ("2", "5", "10", "20")        # dollars par mois
PLAFOND_DEFAUT = "5"
PAR_MINUTE = 20                          # demandes par minute et par site
ENSEMBLE = 4                             # demandes en même temps par processus : le reste du hub garde ses fils
MAX_TEXTE, MAX_IMAGES, MAX_IMAGE, MAX_CORPS = 100_000, 5, 5 * 1024 * 1024, 28 * 1024 * 1024
MAX_SORTIE = 8000                        # réflexion comprise
DELAI_S = 45                             # une reprise au plus : le total reste sous les 100 s de Cloudflare
IMAGES = {"image/jpeg": b"\xff\xd8\xff", "image/png": b"\x89PNG\r\n\x1a\n", "image/webp": b"RIFF", "image/gif": b"GIF8"}

SCHEMA = """
-- Une ligne par demande : ce qu'elle a coûté, jamais son contenu.
CREATE TABLE IF NOT EXISTS ia_demandes (
    id      INTEGER PRIMARY KEY AUTOINCREMENT,
    quand   TEXT NOT NULL DEFAULT (datetime('now')),
    mois    TEXT NOT NULL,                   -- « 2026-12 », heure de Paris
    site_id INTEGER NOT NULL,                -- 0 = un essai depuis le hub
    usage   TEXT NOT NULL DEFAULT '',        -- à quoi elle sert, dit par le site (« lire une facture »)
    entree  INTEGER NOT NULL DEFAULT 0,
    sortie  INTEGER NOT NULL DEFAULT 0,
    cout    REAL NOT NULL DEFAULT 0          -- dollars
);
CREATE INDEX IF NOT EXISTS ia_demandes_mois ON ia_demandes (mois, site_id);
"""

_places = threading.BoundedSemaphore(ENSEMBLE)
_verrou = threading.Lock()
_recentes: dict[int, collections.deque] = {}


class Refus(Exception):
    """Une demande qui n'aboutit pas : raison (pour le code du site), message (pour la personne), statut HTTP."""

    def __init__(self, raison: str, message: str, statut: int):
        super().__init__(message)
        self.raison, self.message, self.statut = raison, message, statut


# ------------------------------------------------------------------ dépenses
def mois_actuel() -> str:
    return datetime.now(ZoneInfo(os.environ.get("TZ") or "Europe/Paris")).strftime("%Y-%m")


def plafond() -> float:
    v = reglage("IA_PLAFOND")
    return float(v if v in PLAFONDS else PLAFOND_DEFAUT)


def cout(entree: int, sortie: int) -> float:
    prix = PRIX_LONG if entree > SEUIL_LONG else PRIX_COURT
    return (entree * prix[0] + sortie * prix[1]) / 1_000_000


def depense(mois: str = "") -> float:
    return get_db().execute("SELECT COALESCE(SUM(cout), 0) FROM ia_demandes WHERE mois = ?",
                            (mois or mois_actuel(),)).fetchone()[0]


def _noter(site_id: int, usage: str, entree: int, sortie: int) -> float:
    c = cout(entree, sortie)
    db = get_db()
    db.execute("INSERT INTO ia_demandes (mois, site_id, usage, entree, sortie, cout) VALUES (?, ?, ?, ?, ?, ?)",
               (mois_actuel(), site_id, usage, entree, sortie, c))
    db.execute("DELETE FROM ia_demandes WHERE quand < datetime('now', '-400 days')")
    db.commit()
    return c


def dollars(v: float) -> str:
    """« 0,35 $ » ; « moins de 0,01 $ » pour une toute petite somme."""
    return "moins de 0,01 $" if 0 < v < 0.01 else f"{v:.2f} $".replace(".", ",")


def etat() -> dict:
    """Pour la page Paramètres : la dépense du mois, en tout et par site."""
    from ..agents import site_info
    mois = mois_actuel()
    lignes = get_db().execute("SELECT site_id, COUNT(*) AS n, SUM(cout) AS c FROM ia_demandes WHERE mois = ? "
                              "GROUP BY site_id ORDER BY c DESC", (mois,)).fetchall()
    total, limite = depense(mois), plafond()

    def nom(site_id: int) -> str:
        if site_id == 0:
            return "Essais depuis le hub"
        return (site_info(site_id) or {}).get("nom") or "Site supprimé"
    return {"champs": R.etat(cfg(), ("ia",)), "reglee": bool(cfg().ANTHROPIC_CLE), "modele": NOM_MODELE,
            "total": dollars(total), "plafond": f"{limite:.0f}", "plafonds": PLAFONDS, "atteint": total >= limite,
            "sites": [{"nom": nom(x["site_id"]), "nombre": x["n"], "cout": dollars(x["c"])} for x in lignes]}


# ------------------------------------------------------------------ la demande
def _trop(site_id: int) -> bool:
    with _verrou:
        q, t = _recentes.setdefault(site_id, collections.deque()), time.monotonic()
        while q and t - q[0] > 60:
            q.popleft()
        if len(q) >= PAR_MINUTE:
            return True
        q.append(t)
        return False


def _client(cle: str) -> anthropic.Anthropic:
    return anthropic.Anthropic(api_key=cle, timeout=DELAI_S, max_retries=1)


def _lire(c: dict) -> tuple[str, list, dict | None, str]:
    """Vérifie ce que le site envoie. Rend (consigne, contenu pour Claude, schéma, usage)."""
    def refuse(m):
        raise Refus("demande", m, 422)
    consigne, texte, images, schema = c.get("consigne"), c.get("texte") or "", c.get("images") or [], c.get("schema")
    if not isinstance(consigne, str) or not consigne.strip():
        refuse("Il manque la consigne.")
    if not isinstance(texte, str) or len(consigne) + len(texte) > MAX_TEXTE:
        refuse("Le texte est trop long pour une petite demande.")
    if not isinstance(images, list) or len(images) > MAX_IMAGES:
        refuse(f"{MAX_IMAGES} photos au plus.")
    if schema is not None and not isinstance(schema, dict):
        refuse("Le schéma de la réponse n'est pas lisible.")
    contenu = []
    for i in images:
        i = i if isinstance(i, dict) else {}
        type_, donnees = i.get("type"), i.get("donnees")
        try:
            octets = base64.b64decode(donnees, validate=True)
        except (TypeError, ValueError, binascii.Error):
            refuse("Une photo n'est pas lisible.")
        if type_ not in IMAGES or not octets.startswith(IMAGES[type_]):
            refuse("Une photo doit être en JPEG, PNG, WebP ou GIF.")
        if len(donnees) > MAX_IMAGE:
            refuse("Une photo est trop lourde : réduis-la avant de l'envoyer (3,5 Mo au plus).")
        contenu.append({"type": "image", "source": {"type": "base64", "media_type": type_, "data": donnees}})
    if texte.strip():
        contenu.append({"type": "text", "text": texte})
    if not contenu:
        refuse("Il manque un texte ou une photo.")
    if contenu[-1]["type"] == "image":
        contenu.append({"type": "text", "text": "Applique la consigne à ces images."})
    return consigne, contenu, schema, re.sub(r"\s+", " ", str(c.get("usage") or "")).strip()[:60]


def demander(site_id: int, corps: dict) -> dict:
    """Pose la question à Claude pour un site. Rend {texte, donnees} ou lève Refus."""
    cle = cfg().ANTHROPIC_CLE
    if not cle:
        raise Refus("non_reglee", "L'IA n'est pas encore réglée dans la Passerelle.", 409)
    consigne, contenu, schema, usage = _lire(corps)
    if depense() >= plafond():
        raise Refus("plafond", "Le plafond de dépense de l'IA est atteint pour ce mois.", 402)
    if _trop(site_id):
        raise Refus("occupee", "Trop de demandes d'un coup : réessaie dans une minute.", 429)
    reglages: dict = {"effort": "low"}
    if schema is not None:
        reglages["format"] = {"type": "json_schema", "schema": schema}
    if not _places.acquire(timeout=5):
        raise Refus("occupee", "L'IA est occupée : réessaie dans un instant.", 429)
    try:
        r = _client(cle).messages.create(model=MODELE, max_tokens=MAX_SORTIE, system=consigne, output_config=reglages,
                                         messages=[{"role": "user", "content": contenu}])
    except (anthropic.AuthenticationError, anthropic.PermissionDeniedError):
        raise Refus("cle", "Anthropic refuse la clé de la Passerelle.", 502) from None
    except anthropic.RateLimitError:
        raise Refus("occupee", "Anthropic demande d'attendre un peu : réessaie dans une minute.", 429) from None
    except anthropic.APIStatusError as e:
        log.warning("IA, site %s : Anthropic a répondu %s : %s", site_id, e.status_code, str(e.message)[:300])
        if "credit balance" in str(e.message).lower() or e.status_code == 402:
            raise Refus("credit", "Il n'y a plus de crédit chez Anthropic.", 502) from None
        raise Refus("erreur", f"Anthropic n'a pas pu répondre (erreur {e.status_code}).", 502) from None
    except anthropic.APIConnectionError:          # délai dépassé compris
        raise Refus("erreur", "Anthropic ne répond pas : réessaie dans un instant.", 502) from None
    finally:
        _places.release()
    u = r.usage
    entree = u.input_tokens + (u.cache_creation_input_tokens or 0) + (u.cache_read_input_tokens or 0)
    _noter(site_id, usage, entree, u.output_tokens)      # payé même si la réponse ne sert pas
    if r.stop_reason == "refusal":
        raise Refus("refus", "Claude n'a pas voulu répondre à cette demande.", 422)
    if r.stop_reason != "end_turn":
        raise Refus("incomplete", "La réponse est restée incomplète : essaie avec moins de choses à la fois.", 502)
    texte = "".join(b.text for b in r.content if b.type == "text")
    donnees = None
    if schema is not None:
        try:
            donnees = json.loads(texte)
        except ValueError:
            raise Refus("incomplete", "La réponse n'est pas lisible : réessaie.", 502) from None
    return {"texte": texte, "donnees": donnees}


# ------------------------------------------------------------------ adresses
@bp.post("/api/site/v1/ia")
def relais_ia():
    from ..commun import _agent_appelant
    a = _agent_appelant()                         # le jeton d'abord : un inconnu ne peut pas envoyer 28 Mo
    request.max_content_length = MAX_CORPS
    corps = request.get_json(silent=True)
    try:
        return jsonify({"ok": True, **demander(a["site_id"], corps if isinstance(corps, dict) else {})})
    except Refus as e:
        return json_err(e.message, e.statut, raison=e.raison)


@bp.put("/api/ia/plafond")
@admin
def api_plafond():
    v = str((request.get_json(silent=True) or {}).get("plafond") or "")
    if v not in PLAFONDS:
        return json_err("Plafond inconnu.", 422)
    ecrire_reglage("IA_PLAFOND", v)
    journaliser(qui(), f"Plafond de l'IA : {v} $ par mois")
    return jsonify({"ok": True})


@bp.post("/api/ia/essai")
@admin
def api_essai():
    try:
        r = demander(0, {"consigne": "Réponds en français, en une phrase courte.", "usage": "essai",
                         "texte": "Dis bonjour et confirme que tu fonctionnes."})
    except Refus as e:
        return json_err(e.message, e.statut, raison=e.raison)
    return jsonify({"ok": True, "message": r["texte"][:300]})


def _sous(_v=None) -> str:
    return f"{dollars(depense())} ce mois-ci" if cfg().ANTHROPIC_CLE else "Une clé pour tous les sites"


CONTRAT = Contrat(
    id="ia", titre="Intelligence artificielle", js=True, schema=SCHEMA,
    description="Les petites demandes d'IA de tous les sites : une clé, un plafond, la dépense de chacun.",
    sections=[Section("ia", "Intelligence artificielle", "sparkle", "administration", "ia/section.html",
                      sous=_sous, ordre=12, admin=True, contexte=etat,
                      aide="Les sites envoient leurs petites demandes (lire une photo, trier un texte) au hub, qui les pose à "
                           "Claude avec une seule clé. Aucun site ne voit la clé. Le hub garde le nombre de demandes et leur "
                           "coût, jamais les textes ni les photos.")],
    raccourcis=lambda v: [{"titre": "Intelligence artificielle", "sous": "Clé, plafond et dépense", "icone": "sparkle",
                           "mots": "ia claude anthropic haiku cle plafond depense photo", "href": "/parametres#ia"}]
    if v.admin else [],
)
