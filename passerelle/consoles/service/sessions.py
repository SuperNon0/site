"""Les machines ouvertes. Une session survit à une coupure (iPhone verrouillé, autre appli, réseau perdu) : on la
reprend où elle en était, avec une nouvelle clé d'accès. « Fermer » la termine vraiment."""

from __future__ import annotations

import asyncio
import time

from aiohttp import web

from .proxmox import Proxmox, ProxmoxErreur, Terminal

MAX_SESSIONS = 6
TAMPON = 128 * 1024             # ce qui est réaffiché à la reprise
ABANDON_S = 3600                # jamais plus d'une heure sans personne devant


class Session:
    def __init__(self, m: dict, terminal: Terminal):
        self.vmid, self.nom, self.terminal = m["vmid"], m["nom"], terminal
        self.nav: web.WebSocketResponse | None = None
        self.finie = asyncio.Event()
        self.sortie = self.seule_depuis = time.monotonic()
        self._tampon = bytearray()
        self._verrou = asyncio.Lock()       # la reprise ne perd ni ne double une ligne

    async def _envoyer(self, nav: web.WebSocketResponse, donnees: bytes) -> None:
        try:
            await nav.send_bytes(donnees)
        except (ConnectionError, RuntimeError):
            pass                            # coupé : gardé dans le tampon pour la reprise

    async def pomper(self) -> None:
        while donnees := await self.terminal.lire():
            async with self._verrou:
                self.sortie = time.monotonic()
                self._tampon += donnees
                del self._tampon[:-TAMPON]
                if self.nav is not None:
                    await self._envoyer(self.nav, donnees)

    async def brancher(self, nav: web.WebSocketResponse) -> None:
        async with self._verrou:
            self.nav = nav
            if self._tampon:
                await self._envoyer(nav, bytes(self._tampon))

    def debrancher(self, nav: web.WebSocketResponse) -> None:
        if self.nav is nav:                 # sinon un autre appareil l'a déjà reprise
            self.nav, self.seule_depuis = None, time.monotonic()

    def abandonnee(self, inactivite_s: int) -> bool:
        """Personne devant, et plus rien ne s'affiche : une mise à jour en cours, elle, continue."""
        n = time.monotonic()
        return self.nav is None and (n - max(self.sortie, self.seule_depuis) > inactivite_s
                                     or n - self.seule_depuis > ABANDON_S)


class Sessions:
    def __init__(self, pve: Proxmox, inactivite_s: int):
        self.pve, self.inactivite_s = pve, inactivite_s
        self.ouvertes: dict[int, Session] = {}
        self._pompes: set[asyncio.Task] = set()
        self._verrou = asyncio.Lock()

    async def ouvrir(self, vmid: int, colonnes: int, lignes: int) -> tuple[Session, bool]:
        """(session, reprise ?)."""
        async with self._verrou:
            if s := self.ouvertes.get(vmid):
                return s, True
            if len(self.ouvertes) >= MAX_SESSIONS:
                libres = [s for s in self.ouvertes.values() if s.nav is None]
                if not libres:
                    raise ProxmoxErreur(f"Déjà {MAX_SESSIONS} machines ouvertes : fermes-en une.")
                await self.fermer(min(libres, key=lambda s: s.seule_depuis))
            m = await self.pve.machine(vmid)
            s = self.ouvertes[vmid] = Session(m, await self.pve.entrer(vmid, colonnes, lignes))
            t = asyncio.get_running_loop().create_task(self._suivre(s))
            self._pompes.add(t)
            t.add_done_callback(self._pompes.discard)
            return s, False

    async def _suivre(self, s: Session) -> None:
        try:
            await s.pomper()
        finally:
            await self.fermer(s)

    async def fermer(self, s: Session) -> None:
        if self.ouvertes.get(s.vmid) is s:
            del self.ouvertes[s.vmid]
        await s.terminal.fermer()
        s.finie.set()

    async def menage(self) -> None:
        while True:
            await asyncio.sleep(min(15, self.inactivite_s / 4))
            for s in [s for s in self.ouvertes.values() if s.abandonnee(self.inactivite_s)]:
                await self.fermer(s)

    async def tout_fermer(self) -> None:
        for s in list(self.ouvertes.values()):
            await self.fermer(s)
        if self._pompes:
            await asyncio.wait(self._pompes, timeout=2)
