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


ENVOYEE, REFUSEE, INJOIGNABLE = "envoyee", "refusee", "injoignable"


def envoyer(slug: str, **variables) -> str:
    """Envoie une notification. ENVOYEE ; REFUSEE : BotPanel a répondu non (elle n'existe pas, mauvaise clé…), inutile de
    réessayer ; INJOIGNABLE : BotPanel est arrêté, redémarre ou est surchargé, on peut réessayer plus tard."""
    cfg = current_app.config["HUB"]
    if not cfg.BOTPANEL_URL or not slug:
        log.info("BotPanel non configuré : notification %s ignorée", slug)
        return REFUSEE
    try:
        r = requests.post(
            f"{cfg.BOTPANEL_URL}/api/notify",
            json={"id": slug, "vars": {k: str(v) for k, v in variables.items()}},
            headers=_cle(cfg.BOTPANEL_JETON),
            timeout=8,
        )
    except requests.RequestException as exc:
        log.warning("BotPanel injoignable (%s) : %s", slug, exc)
        return INJOIGNABLE
    if r.status_code < 300:
        return ENVOYEE
    log.warning("BotPanel %s → HTTP %s : %s", slug, r.status_code, r.text[:200])
    return INJOIGNABLE if r.status_code in (429, 502, 503, 504) else REFUSEE


def notifier(slug: str, **variables) -> bool:
    return envoyer(slug, **variables) == ENVOYEE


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
