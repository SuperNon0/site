"""Notifications : toujours par BotPanel, jamais Discord en direct.

    notifier("commande_prete", client="Jean", total="12 €")

Le site ne sait rien de Discord : il déclenche une notification par son nom
(créée une fois dans BotPanel, avec sa mise en forme), et remplit ses {var:…}.
BotPanel est appelé sur son adresse locale (Paramètres → Réglages du site).
Une notification qui échoue ne casse jamais la page : la fonction ne lève pas.
"""

from __future__ import annotations

import json
import logging
import urllib.error
import urllib.request

from flask import current_app

log = logging.getLogger(__name__)


def notifier(slug: str, **variables: object) -> tuple[bool, str]:
    """Renvoie (réussi, message en français simple)."""
    base = (current_app.config["SITE"].BOTPANEL_URL or "").rstrip("/")
    if not base:
        return False, "BotPanel n'est pas encore réglé (Paramètres → Réglages du site)."
    if not slug:
        return False, "Il manque le nom de la notification."
    corps = json.dumps({"id": slug, "vars": {k: str(v) for k, v in variables.items()}}).encode()
    req = urllib.request.Request(f"{base}/api/notify", data=corps, method="POST",
                                 headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=8) as r:
            if r.status < 300:
                return True, "Notification envoyée."
            return False, f"BotPanel a répondu {r.status}."
    except urllib.error.HTTPError as e:
        log.warning("BotPanel %s → HTTP %s", slug, e.code)
        if e.code == 404:
            return False, f"BotPanel ne connaît pas la notification « {slug} » : crée-la d'abord dans BotPanel."
        return False, f"BotPanel a répondu {e.code}."
    except (urllib.error.URLError, OSError) as e:
        log.warning("BotPanel injoignable (%s) : %s", slug, e)
        return False, "BotPanel ne répond pas : vérifie son adresse et le pare-feu."
