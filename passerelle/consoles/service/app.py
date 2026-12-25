"""Le service web des consoles (aiohttp). Une seule page, une petite API, et le tuyau vers Proxmox.

Ce qui protège, dans l'ordre : seule la Passerelle peut parler au service (IP) ; Authentik a connecté la personne
(X-Passerelle-Cle propre à ce site) ; la personne est dans la liste ; sa clé d'accès est redemandée à CHAQUE
ouverture et vérifiée ici ; un ticket à usage unique ouvre UNE machine ; coupure après 10 minutes sans rien taper."""

from __future__ import annotations

import asyncio
import hashlib
import hmac
import json
import logging
import re
import time
from pathlib import Path

import aiohttp
from aiohttp import WSMsgType, web

from .cles import Gardien, Refus
from .proxmox import Proxmox, ProxmoxErreur
from .reglages import Etat, Reglages
from .sessions import Session, Sessions

log = logging.getLogger("consoles")
ICI = Path(__file__).resolve().parent
WEB = ICI / "web"
ENCRE = ICI.parent.parent / "hub" / "hub" / "static" / "encre"

R = web.AppKey("reglages", Reglages)
ETAT = web.AppKey("etat", Etat)
GARDIEN = web.AppKey("gardien", Gardien)
PVE = web.AppKey("proxmox", Proxmox)
SESSIONS = web.AppKey("sessions", Sessions)
HTTP = web.AppKey("http", aiohttp.ClientSession)
NAVIGATEURS = web.AppKey("navigateurs", set)
TACHES = web.AppKey("taches", set)
PAGE = web.AppKey("page", str)

# Ouverts sans connexion : la surveillance du hub, et ce que le téléphone lit pour installer l'appli.
PUBLICS = re.compile(r"^/(sante|statut|manifest\.webmanifest|favicon\.ico|apple-touch-icon\.png|icones/[a-z0-9-]+\.png)$")


def version() -> str:
    return json.loads((ICI.parent / "nouveautes.json").read_text(encoding="utf-8"))[0]["version"]


def empreinte_fichiers() -> str:
    h = hashlib.sha256()
    for d in (WEB, ENCRE):
        for f in sorted(p for p in d.rglob("*") if p.is_file()):
            h.update(f.read_bytes())
    return h.hexdigest()[:12]


def _entete(req: web.Request, nom: str) -> str:
    return req.headers.get(nom, "").strip()


def personne(req: web.Request) -> str:
    """L'e-mail vérifié, ou "". Sans la bonne clé, les en-têtes X-Authentik-* ne valent rien."""
    r = req.app[R]
    if not hmac.compare_digest(_entete(req, "X-Passerelle-Cle").encode(), r.cle.encode()):
        return ""
    email = _entete(req, "X-Authentik-Email").lower()
    return email if email in r.personnes else ""


def refus(message: str, code: int = 400) -> web.Response:
    return web.json_response({"ok": False, "message": message}, status=code)


@web.middleware
async def garde(req: web.Request, handler):
    r = req.app[R]
    if r.passerelle_ip and req.remote != r.passerelle_ip:
        return refus("Refusé.", 403)
    if not PUBLICS.match(req.path):
        email = personne(req)
        if not email:
            # Après une réinstallation, une connexion déjà ouverte garde l'ancienne clé (Authentik la fige).
            return refus("Tu n'as pas accès aux consoles. Si tu viens de les réinstaller, déconnecte-toi du hub "
                         "puis reconnecte-toi.", 403)
        req["email"] = email
        # Une autre page web ne peut rien déclencher : en-tête maison pour l'API, origine exacte pour la console.
        if req.method != "GET" and (_entete(req, "X-Site") != "1" or _entete(req, "Origin") not in r.origines):
            return refus("Demande refusée.", 403)
        if req.path == "/api/console" and _entete(req, "Origin") not in r.origines:
            return refus("Demande refusée.", 403)
    try:
        return await handler(req)
    except (Refus, ProxmoxErreur) as exc:
        return refus(str(exc), 502 if isinstance(exc, ProxmoxErreur) else 403)


async def entetes(req: web.Request, rep: web.StreamResponse) -> None:
    r = req.app[R]
    rep.headers["Content-Security-Policy"] = (
        "default-src 'none'; script-src 'self'; style-src 'self' 'unsafe-inline'; font-src 'self'; img-src 'self' data:; "
        f"connect-src 'self' wss://{r.hote}; manifest-src 'self'; worker-src 'self'; base-uri 'none'; form-action 'none'; "
        f"frame-ancestors {r.hub}")          # seul le hub (et son appli « Mes sites ») peut l'afficher dans un cadre
    rep.headers["X-Content-Type-Options"] = "nosniff"
    rep.headers["Referrer-Policy"] = "no-referrer"
    if req.query.get("v") and req.path.startswith(("/web/", "/encre/")):
        rep.headers["Cache-Control"] = "private, max-age=31536000, immutable"
    else:
        rep.headers.setdefault("Cache-Control", "no-store" if req.path.startswith("/api/") else "no-cache")


# ------------------------------------------------------------------ page et fichiers
async def page(req):
    return web.Response(text=req.app[PAGE], content_type="text/html")


async def sante(_req):
    return web.Response(text="ok")


async def statut(_req):
    return web.json_response({"ok": True, "version": version(), "problemes": []})


async def manifeste(_req):
    return web.json_response({
        "name": "Consoles", "short_name": "Consoles", "id": "/", "start_url": "/", "scope": "/", "lang": "fr",
        "display": "standalone", "theme_color": "#0b0f17", "background_color": "#0b0f17",
        "icons": [{"src": "/icones/icone-192.png", "sizes": "192x192", "type": "image/png"},
                  {"src": "/icones/icone-512.png", "sizes": "512x512", "type": "image/png"},
                  {"src": "/icones/icone-maskable-512.png", "sizes": "512x512", "type": "image/png", "purpose": "maskable"}],
    }, content_type="application/manifest+json")


def fichier(chemin: Path):
    async def rendre(_req):
        return web.FileResponse(chemin)
    return rendre


# ------------------------------------------------------------------ API
async def corps(req) -> dict:
    try:
        d = await req.json()
    except ValueError:
        d = None
    if not isinstance(d, dict):
        raise Refus("Demande illisible.")
    return d


def vmid_de(d: dict) -> int:
    v = d.get("vmid")
    if not isinstance(v, int) or isinstance(v, bool) or not 100 <= v <= 999_999_999:
        raise Refus("Machine invalide.")
    return v


def action_de(d: dict) -> str:
    return "cles" if d.get("pour") == "cles" else f"console:{vmid_de(d)}"


async def api_etat(req):
    d = req.app[ETAT].lire()
    return web.json_response({
        "ok": True, "version": version(), "hub": req.app[R].hub, "inactivite": req.app[R].inactivite_s,
        "cles": [{k: c[k] for k in ("id", "nom", "cree", "derniere")} for c in d["cles"]], "secours": len(d["secours"])})


async def api_machines(req):
    ouvertes = req.app[SESSIONS].ouvertes
    return web.json_response({"ok": True, "machines": [{**m, "ouverte": m["vmid"] in ouvertes}
                                                       for m in await req.app[PVE].machines()]})


async def api_defi(req):
    return web.json_response({"ok": True, **req.app[GARDIEN].options(action_de(await corps(req)))})


async def api_verifier(req):
    d = await corps(req)
    ticket, _ = req.app[GARDIEN].verifier(d.get("defi"), d.get("reponse"))
    return web.json_response({"ok": True, "ticket": ticket})


async def api_code(req):
    d = await corps(req)
    ticket, avec = req.app[GARDIEN].avec_code(action_de(d), str(d.get("code") or "")[:80])
    if avec == "code de secours":
        prevenir(req.app, "Un code de secours des Consoles a été utilisé.", req["email"], avec=avec)
    return web.json_response({"ok": True, "ticket": ticket})


async def api_cle_options(req):
    return web.json_response({"ok": True, **req.app[GARDIEN].options_inscription((await corps(req)).get("ticket"), req["email"])})


async def api_cle_inscrire(req):
    d = await corps(req)
    nom = str(d.get("nom") or "")
    codes = req.app[GARDIEN].inscrire(d.get("defi"), d.get("reponse"), nom)
    prevenir(req.app, f"Une clé d'accès a été ajoutée aux Consoles : {nom.strip()[:40] or 'sans nom'}.", req["email"])
    return web.json_response({"ok": True, "secours": codes})


async def api_cle_retirer(req):
    d = await corps(req)
    nom = req.app[GARDIEN].retirer(d.get("ticket"), str(d.get("id") or ""))
    prevenir(req.app, f"Une clé d'accès a été retirée des Consoles : {nom}.", req["email"])
    return web.json_response({"ok": True})


async def api_secours(req):
    req.app[GARDIEN].passer((await corps(req)).get("ticket"), "cles")
    codes = req.app[ETAT].nouveaux_secours()
    prevenir(req.app, "De nouveaux codes de secours ont été créés pour les Consoles.", req["email"])
    return web.json_response({"ok": True, "secours": codes})


# ------------------------------------------------------------------ alerte (par le hub, jamais BotPanel en direct)
def prevenir(app: web.Application, message: str, qui: str, machine: str = "", avec: str = "") -> None:
    log.info("%s (%s%s)", message, qui, f", {avec}" if avec else "")

    async def envoyer():
        r = app[R]
        for attente in (0, 5, 30):
            await asyncio.sleep(attente)
            try:
                async with app[HTTP].post(f"{r.hub}/api/consoles/evenement", timeout=aiohttp.ClientTimeout(total=10),
                                          headers={"Authorization": f"Bearer {r.jeton}"}, allow_redirects=False,
                                          json={"message": message, "machine": machine, "avec": avec, "qui": qui}) as rep:
                    if rep.status < 300:
                        return
                    log.warning("Le hub a répondu %s à l'alerte.", rep.status)
            except (aiohttp.ClientError, asyncio.TimeoutError) as exc:
                log.warning("Alerte pas envoyée au hub : %s", exc.__class__.__name__)
    t = asyncio.get_running_loop().create_task(envoyer())
    app[TACHES].add(t)
    t.add_done_callback(app[TACHES].discard)


# ------------------------------------------------------------------ la console
def _taille(d) -> tuple[int, int] | None:
    c, l = (d.get("colonnes"), d.get("lignes")) if isinstance(d, dict) else (None, None)
    if type(c) is int and type(l) is int and 2 <= c <= 1000 and 2 <= l <= 1000:
        return c, l
    return None


async def console(req):
    """1er message : {ticket, colonnes, lignes}. Ensuite : octets = ce qui est tapé, texte = {colonnes, lignes}
    ou {fermer: true}. Une coupure sans « fermer » laisse la machine ouverte, à reprendre (sessions.py)."""
    app, r = req.app, req.app[R]
    nav = web.WebSocketResponse(heartbeat=25, max_msg_size=1024 * 1024)
    await nav.prepare(req)

    async def fin(message: str, code: str = "erreur"):
        try:
            await nav.send_json({"fin": code, "message": message})
        except (ConnectionError, RuntimeError):
            pass                        # déjà parti
        await nav.close()
        return nav

    try:
        d = json.loads(await nav.receive_str(timeout=10))
        action, avec = app[GARDIEN].passer(d.get("ticket"), "console:")
    except Refus as exc:
        return await fin(str(exc))
    except (TypeError, ValueError, AttributeError, asyncio.TimeoutError):
        return await fin("Demande refusée.")

    app[NAVIGATEURS].add(nav)
    s = None
    try:
        taille = _taille(d) or (80, 24)
        s, reprise = await app[SESSIONS].ouvrir(int(action.split(":", 1)[1]), *taille)
        prevenir(app, f"La console de {s.nom} a été {'reprise' if reprise else 'ouverte'}.", req["email"], s.nom, avec)
        await nav.send_json({"ouverte": s.nom, "reprise": reprise})
        ancien = s.nav
        await s.brancher(nav)
        if ancien is not None:
            await _dire(ancien, "Reprise sur un autre appareil.", "reprise")
        if reprise:
            s.terminal.taille(*taille)
        raison = await _relayer(nav, s, r.inactivite_s)
        if raison == "fermee":
            await app[SESSIONS].fermer(s)
        log.info("Console de %s : %s", s.nom, raison)
        if raison == "inactivite":
            s.debrancher(nav)
            return await fin(f"Coupée après {r.inactivite_s // 60} minutes sans rien taper.", raison)
        if raison == "terminee":
            return await fin("La machine t'a déconnecté.", raison)
        return nav
    except ProxmoxErreur as exc:
        return await fin(str(exc))
    except ConnectionError:
        return nav
    finally:
        app[NAVIGATEURS].discard(nav)
        if s is not None:
            s.debrancher(nav)


async def _dire(nav: web.WebSocketResponse, message: str, code: str) -> None:
    """Ferme l'ancien appareil sans attendre sa réponse : il dort peut-être."""
    try:
        await asyncio.wait_for(nav.send_json({"fin": code, "message": message}), 2)
        await asyncio.wait_for(nav.close(), 2)
    except (ConnectionError, RuntimeError, asyncio.TimeoutError):
        pass


async def _relayer(nav: web.WebSocketResponse, s: Session, inactivite_s: int) -> str:
    """« coupee » (le navigateur est parti), « fermee » (bouton), « terminee » (exit) ou « inactivite »."""
    derniere = time.monotonic()

    async def ecouter():
        nonlocal derniere
        async for msg in nav:
            if msg.type == WSMsgType.BINARY and msg.data:
                derniere = time.monotonic()
                await s.terminal.taper(msg.data)
            elif msg.type == WSMsgType.TEXT:
                try:
                    d = json.loads(msg.data)
                except ValueError:
                    continue
                if isinstance(d, dict) and d.get("fermer") is True:
                    return "fermee"
                if t := _taille(d):
                    s.terminal.taille(*t)
        return "coupee"

    async def finir():
        await s.finie.wait()
        return "terminee"

    async def veiller():
        while (reste := derniere + inactivite_s - time.monotonic()) > 0:
            await asyncio.sleep(reste)
        return "inactivite"

    taches = [asyncio.create_task(f()) for f in (ecouter, finir, veiller)]
    try:
        finies, _ = await asyncio.wait(taches, return_when=asyncio.FIRST_COMPLETED)
        return next((t.result() for t in taches if t in finies and not t.exception()), "coupee")
    finally:
        for t in taches:
            t.cancel()
        await asyncio.gather(*taches, return_exceptions=True)


# ------------------------------------------------------------------ l'application
def creer(r: Reglages, etat: Etat | None = None) -> web.Application:
    app = web.Application(middlewares=[garde], client_max_size=64 * 1024)
    app[R], app[ETAT] = r, etat or Etat()
    app[GARDIEN], app[PVE] = Gardien(r, app[ETAT]), Proxmox(r)
    app[SESSIONS] = Sessions(app[PVE], r.inactivite_s)
    app[TACHES], app[NAVIGATEURS] = set(), set()
    app[PAGE] = ((WEB / "page.html").read_text(encoding="utf-8")
                 .replace("{{icones}}", (ENCRE / "icones.svg").read_text(encoding="utf-8"))
                 .replace("{{v}}", empreinte_fichiers()).replace("{{domaine}}", r.hub.split("://", 1)[1]))
    app.on_response_prepare.append(entetes)

    async def demarrer(a):
        a[HTTP] = aiohttp.ClientSession(cookie_jar=aiohttp.DummyCookieJar())
        a[TACHES].add(asyncio.get_running_loop().create_task(a[SESSIONS].menage()))

    async def arreter(a):
        await a[SESSIONS].tout_fermer()
        for ws in list(a[NAVIGATEURS]):
            await ws.close()

    async def ranger(a):
        for t in list(a[TACHES]):
            t.cancel()
        await asyncio.gather(*a[TACHES], return_exceptions=True)
        await a[HTTP].close()
    app.on_startup.append(demarrer)
    app.on_shutdown.append(arreter)
    app.on_cleanup.append(ranger)

    app.add_routes([
        web.get("/", page), web.get("/sante", sante), web.get("/statut", statut),
        web.get("/manifest.webmanifest", manifeste), web.get("/sw.js", fichier(WEB / "sw.js")),
        web.get("/apple-touch-icon.png", fichier(WEB / "icones" / "icone-180.png")),
        web.get("/favicon.ico", fichier(WEB / "icones" / "icone-192.png")),
        web.get("/api/etat", api_etat), web.get("/api/machines", api_machines), web.get("/api/console", console),
        web.post("/api/defi", api_defi), web.post("/api/verifier", api_verifier), web.post("/api/code", api_code),
        web.post("/api/cles/options", api_cle_options), web.post("/api/cles", api_cle_inscrire),
        web.post("/api/cles/retirer", api_cle_retirer), web.post("/api/secours", api_secours),
        web.static("/icones", WEB / "icones"), web.static("/web", WEB), web.static("/encre", ENCRE),
    ])
    return app
