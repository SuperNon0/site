"""Proxmox : la liste des conteneurs et l'entrée dans l'un d'eux, comme « pct enter » (directement root, sans mot de passe).

Le service a une clé SSH, acceptée par le nœud seulement depuis ce conteneur et seulement pour lancer
« consoles-acces » (acces-proxmox.sh), qui ne connaît que deux demandes : « liste » et « entrer <numéro> ».
Il n'a donc ni commande libre, ni le Shell de Proxmox, ni les machines virtuelles."""

from __future__ import annotations

import asyncio
import re

import asyncssh

from .reglages import Reglages

LIGNE = re.compile(r"^([1-9][0-9]{2,8}) (\S+) (\S+)$")
DELAI_S = 15


class ProxmoxErreur(Exception):
    """Message montré tel quel."""


class Terminal:
    """Une machine ouverte."""

    def __init__(self, connexion: asyncssh.SSHClientConnection, processus: asyncssh.SSHClientProcess):
        self._c, self._p = connexion, processus

    async def lire(self) -> bytes:
        """Ce qui s'affiche ; vide quand c'est fini."""
        try:
            return await self._p.stdout.read(32768)
        except (asyncssh.Error, OSError):
            return b""

    async def taper(self, donnees: bytes) -> None:
        try:
            self._p.stdin.write(donnees)
            await self._p.stdin.drain()
        except (asyncssh.Error, OSError):
            pass                        # terminée entre-temps : lire() le dira

    def taille(self, colonnes: int, lignes: int) -> None:
        try:
            self._p.change_terminal_size(colonnes, lignes)
        except (asyncssh.Error, OSError):
            pass

    async def fermer(self) -> None:
        """Couper la connexion raccroche : la machine déconnecte la session."""
        self._c.abort()


class Proxmox:
    def __init__(self, r: Reglages):
        self.r = r

    async def _connecter(self) -> asyncssh.SSHClientConnection:
        r = self.r
        try:
            # La clé du nœud est celle notée à l'installation, rien d'autre n'est accepté.
            nom = r.ssh_adresse if r.ssh_port == 22 else f"[{r.ssh_adresse}]:{r.ssh_port}"
            connus = asyncssh.import_known_hosts(f"{nom} {r.ssh_cle_hote}\n")
            return await asyncssh.connect(
                r.ssh_adresse, r.ssh_port, username="root", client_keys=[r.ssh_cle], known_hosts=connus, config=None,
                agent_path=None, preferred_auth="publickey", connect_timeout=DELAI_S, login_timeout=DELAI_S,
                keepalive_interval=25)
        except asyncssh.HostKeyNotVerifiable:
            raise ProxmoxErreur("La clé de Proxmox a changé : relance l'installation si c'est normal.") from None
        except asyncssh.PermissionDenied:
            raise ProxmoxErreur("Proxmox refuse la clé des consoles : relance l'installation.") from None
        except (asyncssh.Error, OSError, asyncio.TimeoutError):
            raise ProxmoxErreur("Proxmox est injoignable.") from None

    async def machines(self) -> list[dict]:
        c = await self._connecter()
        try:
            rep = await c.run("liste", timeout=DELAI_S)
        except (asyncssh.Error, OSError, asyncio.TimeoutError):
            raise ProxmoxErreur("Proxmox n'a pas donné la liste des machines.") from None
        finally:
            c.abort()
        if rep.exit_status != 0:
            raise ProxmoxErreur("Proxmox n'a pas donné la liste des machines.")
        lignes = [m for l in str(rep.stdout).splitlines() if (m := LIGNE.match(l))]
        return sorted(({"vmid": int(m[1]), "nom": m[3], "allumee": m[2] == "running"} for m in lignes),
                      key=lambda m: m["vmid"])

    async def machine(self, vmid: int) -> dict:
        m = next((m for m in await self.machines() if m["vmid"] == vmid), None)
        if m is None:
            raise ProxmoxErreur("Cette machine n'existe pas.")
        if not m["allumee"]:
            raise ProxmoxErreur(f"« {m['nom']} » est éteinte : allume-la d'abord.")
        return m

    async def entrer(self, vmid: int, colonnes: int, lignes: int) -> Terminal:
        c = await self._connecter()
        try:
            p = await asyncio.wait_for(c.create_process(f"entrer {int(vmid)}", term_type="xterm-256color",
                                                        term_size=(colonnes, lignes), encoding=None), DELAI_S)
        except (asyncssh.Error, OSError, asyncio.TimeoutError):
            c.abort()
            raise ProxmoxErreur("Proxmox n'a pas ouvert la machine.") from None
        return Terminal(c, p)
