"""BotPanel : notification Discord d'une demande d'accès, et webhook des boutons.

Le hub est le SEUL branché à BotPanel (une clé, BOTPANEL_JETON) : les sites lui passent leurs notifications.
1. Le hub appelle  POST {BOTPANEL_URL}/api/notify  {"id": slug, "vars": {...}}, avec sa clé
   (Authorization: Bearer, et X-API-Key pour les BotPanel d'avant les clés par appareil).
2. Dans BotPanel, la notification a deux boutons « Webhook » (Accepter /
   Refuser) qui appellent  POST https://DOMAINE/api/botpanel/decision.
3. Le hub vérifie la signature HMAC (secret webhook de BotPanel) avant d'agir.
"""

from __future__ import annotations

import hashlib
import hmac
import logging
import time

import requests
from flask import current_app

log = logging.getLogger(__name__)

TOLERANCE_S = 300  # une signature de plus de 5 minutes est refusée


def notifier(slug: str, **variables) -> bool:
    cfg = current_app.config["HUB"]
    if not cfg.BOTPANEL_URL or not slug:
        log.info("BotPanel non configuré : notification %s ignorée", slug)
        return False
    try:
        r = requests.post(
            f"{cfg.BOTPANEL_URL}/api/notify",
            json={"id": slug, "vars": {k: str(v) for k, v in variables.items()}},
            headers=_cle(cfg.BOTPANEL_JETON),
            timeout=8,
        )
        if r.status_code >= 300:
            log.warning("BotPanel %s → HTTP %s : %s", slug, r.status_code, r.text[:200])
            return False
        return True
    except requests.RequestException as exc:
        log.warning("BotPanel injoignable (%s) : %s", slug, exc)
        return False


def _cle(cle: str) -> dict:
    """La clé du hub, sous les deux formes que BotPanel accepte (jamais dans l'adresse ni dans un journal)."""
    h = {"Accept": "application/json", "User-Agent": "passerelle-hub"}
    if cle:
        h.update({"Authorization": f"Bearer {cle}", "X-API-Key": cle})
    return h


def _machine() -> tuple[str, dict]:
    cfg = current_app.config["HUB"]
    return cfg.BOTPANEL_URL, {"X-API-Key": "", **_cle(cfg.BOTPANEL_JETON)}


_CACHE: dict = {"t": 0.0, "slugs": None}
CACHE_S = 60


def slugs_existants(frais: bool = False) -> tuple[list[str] | None, str]:
    """Les slugs des notifications qui existent dans BotPanel (GET /api/integration/notifications, clé API).
    Rend (liste, "") ou (None, message lisible). Gardé 60 s."""
    url, entetes = _machine()
    if not url:
        return None, "BotPanel n'est pas encore réglé : touche « Régler » juste au-dessus."
    if not entetes["X-API-Key"]:
        return None, "Ajoute la clé de BotPanel (Paramètres → Notifications → Régler) pour voir ce qui existe."
    if not frais and _CACHE["slugs"] is not None and time.time() - _CACHE["t"] < CACHE_S:
        return list(_CACHE["slugs"]), ""
    try:
        r = requests.get(f"{url}/api/integration/notifications", headers=entetes, timeout=6)
    except requests.RequestException:
        return None, "BotPanel ne répond pas."
    if r.status_code == 401:
        return None, "BotPanel refuse la clé (Paramètres → Notifications → Régler)."
    try:
        liste = r.json()
        slugs = sorted({str(n.get("slug")) for n in liste if isinstance(n, dict) and n.get("slug")})
    except (ValueError, TypeError, AttributeError):
        return None, f"Réponse illisible de BotPanel ({r.status_code})."
    _CACHE.update(t=time.time(), slugs=slugs)
    return list(slugs), ""


def creer(fiche: dict) -> tuple[bool, str]:
    """Crée (ou met à jour) une notification dans BotPanel : POST /api/integration/notifications, par slug.
    fiche : slug, titre, message, boutons [{libelle, url, donnees}] (boutons webhook)."""
    url, entetes = _machine()
    if not url or not entetes["X-API-Key"]:
        return False, "Règle d'abord l'adresse et la clé de BotPanel (Paramètres → Notifications → Régler)."
    import json as _json
    corps = {"slug": fiche["slug"], "title": fiche["titre"][:256], "message": fiche["message"][:4000],
             "buttons": [{"label": b["libelle"][:80], "style": "primary", "action": "webhook", "url": b["url"],
                          "ha_data_json": _json.dumps(b.get("donnees") or {}, ensure_ascii=False)}
                         for b in fiche.get("boutons") or []][:5]}
    try:
        r = requests.post(f"{url}/api/integration/notifications", json=corps, headers=entetes, timeout=8)
    except requests.RequestException:
        return False, "BotPanel ne répond pas."
    if r.status_code in (404, 405):
        return False, ("Ce BotPanel ne sait pas encore créer une notification tout seul : lance le prompt "
                       "« botpanel-rejoint-le-panel » dans le projet BotPanel, ou copie la fiche à la main.")
    if r.status_code == 401:
        return False, "BotPanel refuse la clé (Paramètres → Notifications → Régler)."
    if r.status_code >= 300:
        try:
            detail = str(r.json().get("detail") or "")[:200]
        except (ValueError, AttributeError):
            detail = ""
        return False, f"BotPanel a refusé ({r.status_code}){' : ' + detail if detail else ''}."
    _CACHE["slugs"] = None
    return True, f"« {fiche['slug']} » est créée dans BotPanel."


def signature_valide(corps: bytes, horodatage: str, signature: str, secret: str,
                     maintenant: float | None = None) -> bool:
    if not (secret and horodatage and signature):
        return False
    try:
        ts = int(horodatage)
    except ValueError:
        return False
    if abs((maintenant or time.time()) - ts) > TOLERANCE_S:
        return False
    attendu = "sha256=" + hmac.new(secret.encode(), horodatage.encode() + b"." + corps,
                                   hashlib.sha256).hexdigest()
    return hmac.compare_digest(attendu, signature.strip())
