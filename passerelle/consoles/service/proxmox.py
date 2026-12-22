"""Proxmox : la liste des conteneurs et leur console, avec un compte qui n'a QUE ces deux droits
(VM.Audit + VM.Console sur /vms : ni la console de Proxmox lui-même, ni supprimer, ni changer).

Un compte avec mot de passe et pas un jeton d'API : Proxmox refuse les jetons pour les consoles
(« termproxy », https://bugzilla.proxmox.com/show_bug.cgi?id=6079). Le ticket est redemandé à chaque ouverture."""

from __future__ import annotations

import asyncio
import re
from urllib.parse import quote

import aiohttp

from .reglages import Reglages

RE_NOEUD = re.compile(r"^[A-Za-z0-9.-]{1,63}$")
DELAI = aiohttp.ClientTimeout(total=10)


class ProxmoxErreur(Exception):
    """Message montré tel quel."""


class Proxmox:
    def __init__(self, r: Reglages):
        self.r = r
        self.base = r.pve_adresse.rstrip("/") + "/api2/json"
        # Certificat fait maison : accepté seulement s'il a l'empreinte enregistrée à l'installation.
        self.ssl = aiohttp.Fingerprint(bytes.fromhex(r.pve_empreinte.replace(":", "")))
        self.s: aiohttp.ClientSession | None = None

    async def ouvrir(self) -> None:
        self.s = aiohttp.ClientSession(cookie_jar=aiohttp.DummyCookieJar())

    async def fermer(self) -> None:
        if self.s:
            await self.s.close()

    async def _appel(self, methode: str, chemin: str, ticket: dict | None = None, data: dict | None = None):
        entetes = {}
        if ticket:
            entetes = {"Cookie": f"PVEAuthCookie={quote(ticket['ticket'], safe='')}",
                       "CSRFPreventionToken": ticket["CSRFPreventionToken"]}
        try:
            async with self.s.request(methode, self.base + chemin, data=data, headers=entetes, ssl=self.ssl,
                                      timeout=DELAI, allow_redirects=False) as rep:
                if rep.status == 401:
                    raise ProxmoxErreur("Proxmox refuse le compte des consoles : relance l'installation.")
                if rep.status == 403:
                    raise ProxmoxErreur("Le compte des consoles n'a pas ce droit dans Proxmox.")
                if rep.status >= 400:
                    raise ProxmoxErreur(f"Proxmox a répondu {rep.status}.")
                return (await rep.json(content_type=None)).get("data")
        except aiohttp.ServerFingerprintMismatch:
            raise ProxmoxErreur("Le certificat de Proxmox a changé : relance l'installation si c'est normal.") from None
        except (aiohttp.ClientError, asyncio.TimeoutError, ValueError, AttributeError):
            raise ProxmoxErreur("Proxmox est injoignable.") from None

    async def _ticket(self) -> dict:
        t = await self._appel("POST", "/access/ticket",
                              data={"username": self.r.pve_utilisateur, "password": self.r.pve_mot_de_passe})
        if not isinstance(t, dict) or not t.get("ticket") or not t.get("CSRFPreventionToken"):
            raise ProxmoxErreur("Proxmox refuse le compte des consoles : relance l'installation.")
        return t

    async def machines(self) -> list[dict]:
        t = await self._ticket()
        lignes = await self._appel("GET", "/cluster/resources?type=vm", t) or []
        return sorted(({"vmid": int(m["vmid"]), "nom": str(m.get("name") or f"CT {m['vmid']}"), "noeud": m["node"],
                        "allumee": m.get("status") == "running"}
                       for m in lignes if m.get("type") == "lxc" and not m.get("template")
                       and RE_NOEUD.match(str(m.get("node", "")))), key=lambda m: m["vmid"])

    async def machine(self, vmid: int) -> dict:
        m = next((m for m in await self.machines() if m["vmid"] == vmid), None)
        if m is None:
            raise ProxmoxErreur("Cette machine n'existe pas, ou le compte des consoles ne la voit pas.")
        if not m["allumee"]:
            raise ProxmoxErreur(f"« {m['nom']} » est éteinte : allume-la d'abord.")
        return m

    async def console(self, m: dict) -> aiohttp.ClientWebSocketResponse:
        """La console du conteneur, déjà ouverte. Ce qu'on y envoie : voir taper(), taille(), PING."""
        t = await self._ticket()
        chemin = f"/nodes/{m['noeud']}/lxc/{m['vmid']}"
        p = await self._appel("POST", chemin + "/termproxy", t, data={})
        url = (self.base.replace("https://", "wss://", 1) +
               f"{chemin}/vncwebsocket?port={int(p['port'])}&vncticket={quote(p['ticket'], safe='')}")
        try:
            ws = await asyncio.wait_for(self.s.ws_connect(
                url, protocols=("binary",), ssl=self.ssl, max_msg_size=4 * 1024 * 1024,
                headers={"Cookie": f"PVEAuthCookie={quote(t['ticket'], safe='')}"}), 10)
        except (aiohttp.ClientError, asyncio.TimeoutError):
            raise ProxmoxErreur("Proxmox n'a pas ouvert la console.") from None
        try:
            await ws.send_str(f"{p['user']}:{p['ticket']}\n")
            r = await ws.receive(timeout=10)
            recu = r.data.encode() if isinstance(r.data, str) else r.data
            if not isinstance(recu, bytes) or not recu.startswith(b"OK"):
                raise ProxmoxErreur("Proxmox n'a pas ouvert la console.")
        except (asyncio.TimeoutError, ConnectionError, ProxmoxErreur):
            await ws.close()
            raise ProxmoxErreur("Proxmox n'a pas ouvert la console.") from None
        ws.reste = recu[2:]       # ce qui suit « OK » dans le même message est déjà de l'affichage
        return ws


# Le petit langage de « termproxy » (le même que la page de Proxmox).
PING = "2"


def taper(donnees: bytes) -> bytes:
    return b"0:%d:" % len(donnees) + donnees


def taille(colonnes: int, lignes: int) -> str:
    return f"1:{colonnes}:{lignes}:"
