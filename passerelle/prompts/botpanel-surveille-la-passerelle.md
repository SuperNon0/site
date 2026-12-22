# BotPanel : prévenir quand la Passerelle tombe

À coller dans le projet **BotPanel** (dépôt SuperNon0/botpanel), **après** « fusionne » de la Passerelle (hub 1.27.0 en
ligne). Le hub ne peut pas le faire à sa place : quand il est en panne, il ne peut rien envoyer.

---

Bonjour Claude. Tu travailles sur **BotPanel**. Travaille sur une nouvelle branche **`surveille-passerelle`** partie de
`main`, ouvre une pull request en brouillon, ne fusionne pas toi-même. Réponds en français simple.

## Pourquoi

Le 21/12/2026, le disque de la Passerelle était plein : plus aucun site ne s'ouvrait (erreur 502) et Noë n'a rien reçu.
Le hub envoie toutes les alertes, sauf celle-là : en panne, il ne peut pas. BotPanel tourne dans un autre LXC et parle
déjà à Discord : c'est lui qui surveille la Passerelle.

## Ce que ça fait

- Toutes les minutes, BotPanel ouvre `https://super-nono.cc/sante`, **par l'adresse publique** (jamais l'IP locale) :
  on vérifie ainsi tout le chemin (Cloudflare, tunnel, Authentik, hub). Réponse attendue : 200 et `{"ok": true}`.
- **5 échecs de suite** (5 minutes) : il envoie la notification `passerelle_en_panne`. Une seule par panne. En dessous de
  5 minutes, ce sont les mises à jour et la sauvegarde du matin.
- Avant de compter un échec, il vérifie que Discord répond. Sinon c'est Internet ou BotPanel qui est coupé, pas la
  Passerelle : l'échec ne compte pas.
- Au retour : notification `passerelle_retablie`, puis il donne le début et la fin de la panne au hub
  (`POST /api/botpanel/passerelle`, signé comme les boutons webhook), qui la range dans Journal → Alertes.
- L'état est gardé en base : un redémarrage de BotPanel pendant la panne n'envoie pas l'alerte deux fois.

**Ne crée pas les deux notifications** : Noë les crée lui-même (il a le modèle dans la Passerelle, Paramètres →
Notifications → « Exemple »). Si l'une manque, écris un avertissement dans le journal et réessaie à la minute suivante.

## 1. Nouveau fichier `app/surveillance_passerelle.py`

Ce code a été essayé avec BotPanel 2.1.0. Reprends-le tel quel, sauf s'il ne va plus avec le code actuel.

```python
"""Surveille la Passerelle de l'extérieur et prévient sur Discord quand elle tombe.

En panne, la Passerelle ne peut pas prévenir elle-même (21/12/2026 : disque plein, erreur 502, aucune alerte).
Notifications : passerelle_en_panne et passerelle_retablie, créées par Noë.
"""

from __future__ import annotations

import asyncio
import json
import logging
import os
import time
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

import httpx

from app.bot.notifications import send_notification
from app.bot.webhooks import SIGNATURE_HEADER, TIMESTAMP_HEADER, get_webhook_secret, sign
from app.db.repositories import NotificationRepository, SettingsRepository

logger = logging.getLogger(__name__)

INTERVALLE_S = 60
ECHECS_AVANT_ALERTE = 5
REGLAGE = "surveillance_passerelle"          # {"debut", "alerte", "echecs", "fin", "retour", "range"} pendant une panne, sinon {}
TEMOIN = "https://discord.com/api/v10/gateway"
ENTETES = {"User-Agent": "BotPanel-Surveillance", "Accept": "application/json"}


def adresse() -> str:
    return (os.environ.get("PASSERELLE_HUB_URL", "").strip() or "https://super-nono.cc").rstrip("/")


def _heure(iso: str) -> str:
    d = datetime.fromisoformat(iso).astimezone(ZoneInfo("Europe/Paris"))
    return f"{d:%d/%m} à {d.hour} h {d.minute:02d}"


def _duree(debut: str, fin: str) -> str:
    m = max(1, int((datetime.fromisoformat(fin) - datetime.fromisoformat(debut)).total_seconds() // 60))
    h, m = divmod(m, 60)
    if not h:
        return f"{m} min"
    return f"{h} h {m:02d}" if m else f"{h} h"


async def relever(client: httpx.AsyncClient) -> str:
    """Ce qui ne va pas, en français simple ; vide si la Passerelle répond."""
    try:
        r = await client.get(f"{adresse()}/sante")
    except httpx.TimeoutException:
        return "Elle ne répond pas (délai dépassé)."
    except httpx.HTTPError:
        return "Elle est injoignable."
    try:
        ok = r.status_code == 200 and r.json().get("ok") is True
    except (ValueError, AttributeError):
        ok = False
    return "" if ok else f"Elle répond avec une erreur ({r.status_code})."


async def internet_ok(client: httpx.AsyncClient) -> bool:
    try:
        return (await client.get(TEMOIN)).status_code < 500
    except httpx.HTTPError:
        return False


async def _envoyer(slug: str, variables: dict) -> bool:
    if await NotificationRepository().get_by_slug(slug) is None:
        logger.warning("Surveillance de la Passerelle : la notification %s est à créer dans BotPanel.", slug)
        return False
    return await send_notification(slug, variables, source="surveillance") is not None


async def _dire_au_hub(client: httpx.AsyncClient, debut: str, fin: str) -> bool:
    corps = json.dumps({"debut": debut, "fin": fin}).encode()
    ts = str(int(time.time()))
    try:
        r = await client.post(f"{adresse()}/api/botpanel/passerelle", content=corps, headers={
            **ENTETES, "Content-Type": "application/json", TIMESTAMP_HEADER: ts,
            SIGNATURE_HEADER: sign(await get_webhook_secret(), ts, corps)})
    except httpx.HTTPError:
        return False
    if r.status_code >= 400:
        logger.warning("Surveillance de la Passerelle : le hub a refusé le récit de la panne (%s).", r.status_code)
    return r.status_code < 500      # refusé (4xx) : inutile d'insister


async def passage(client: httpx.AsyncClient) -> None:
    """Un relevé. L'état est relu et gardé en base à chaque fois."""
    reglages = SettingsRepository()
    avant = await reglages.get(REGLAGE, {}) or {}
    e = dict(avant)
    maintenant = datetime.now(timezone.utc).isoformat(timespec="seconds")
    base = {"site": "Passerelle", "lien": adresse()}
    probleme = await relever(client)
    if probleme:
        if not await internet_ok(client):
            return                              # c'est Internet (ou BotPanel) qui est coupé
        if e.get("fin"):
            e = {}                              # retombée avant la fin du récit : une nouvelle panne
        e.setdefault("debut", maintenant)
        e["echecs"] = e.get("echecs", 0) + 1
        if e["echecs"] >= ECHECS_AVANT_ALERTE and not e.get("alerte"):
            e["alerte"] = await _envoyer("passerelle_en_panne", {
                **base, "probleme": probleme, "depuis": _heure(e["debut"]),
                "message": "La Passerelle ne répond plus : aucun site ne s'ouvre."})
    elif e:
        if e.get("echecs", 0) < ECHECS_AVANT_ALERTE:
            e = {}                              # petite coupure : rien à dire
        else:
            e.setdefault("fin", maintenant)
            if e.get("alerte") and not e.get("retour"):
                e["retour"] = await _envoyer("passerelle_retablie", {
                    **base, "depuis": _heure(e["debut"]), "duree": _duree(e["debut"], e["fin"]),
                    "message": "La Passerelle répond de nouveau."})
            if not e.get("range"):
                e["range"] = await _dire_au_hub(client, e["debut"], e["fin"])
            if e["range"] and (e.get("retour") or not e.get("alerte")):
                e = {}
    if e != avant:
        await reglages.set(REGLAGE, e)


async def surveiller() -> None:
    while True:
        await asyncio.sleep(INTERVALLE_S)
        try:
            async with httpx.AsyncClient(timeout=15, follow_redirects=False, headers=ENTETES) as client:
                await passage(client)
        except Exception:  # noqa: BLE001 : la surveillance ne s'arrête jamais
            logger.exception("Surveillance de la Passerelle")
```

## 2. La lancer (`app/main.py`)

Dans `_main()`, à côté de `bot_task`, et arrêtée avec les autres :

```python
from app.surveillance_passerelle import surveiller
...
    garde_task = asyncio.create_task(surveiller(), name="surveillance-passerelle") if settings.is_configured else None
...
        if garde_task is not None:
            tasks.append(garde_task)
```

## 3. Tests (`tests/test_surveillance_passerelle.py`)

Avec un `httpx.MockTransport` et `send_notification` remplacé :

- 4 échecs puis un retour : rien n'est envoyé ;
- 5 échecs : une alerte, et une seule même après 10 échecs ;
- retour : `passerelle_retablie` et un `POST /api/botpanel/passerelle` dont la signature est juste ;
- Discord ne répond pas non plus : rien ne compte ;
- la page d'erreur de Cloudflare (502) et une page HTML en 200 comptent comme un échec ;
- notification pas encore créée : elle part dès qu'elle existe, si la panne dure.

## 4. Le reste

- `README.md` (règle du projet) : une phrase sur cette surveillance.
- `nouveautes.json` : nouvelle version **2.2.0**, « BotPanel prévient quand la Passerelle tombe ».
- Aucun réglage à ajouter dans `.env`.

À la fin, dis à Noë en deux phrases ce qui a changé et rappelle-lui de créer `passerelle_en_panne` et
`passerelle_retablie` si elles n'existent pas encore.
