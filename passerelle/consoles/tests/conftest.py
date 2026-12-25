"""Un vrai service, un faux nœud Proxmox (un vrai serveur SSH qui répond comme « consoles-acces ») et un faux hub. L'appareil qui porte la
clé d'accès est imité avec de vraies signatures : la vérification WebAuthn est la vraie."""

from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

import asyncssh
import pytest_asyncio
from aiohttp import web
from aiohttp.test_utils import TestClient, TestServer
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import ec
from webauthn.helpers import encode_cbor

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from service.app import creer  # noqa: E402
from service.cles import b64, deb64  # noqa: E402
from service.reglages import Etat, Reglages  # noqa: E402

CLE = "cle-de-test-" + "x" * 40
HOTE = "consoles.super-nono.cc"
ORIGINE = f"https://{HOTE}"
NOE = {"X-Passerelle-Cle": CLE, "X-Authentik-Email": "Noe@exemple.fr", "X-Site": "1", "Origin": ORIGINE}


class FauxProxmox:
    LISTE = "170 running botpanel\n115 running passerelle\n120 stopped eteinte\nligne bizarre\n"

    def __init__(self):
        self.recu: list[tuple[str, object]] = []
        self.ouvertes = 0
        self.actifs: list[asyncssh.SSHServerProcess] = []

    async def demarrer(self, dossier: Path):
        hote, client = asyncssh.generate_private_key("ssh-ed25519"), asyncssh.generate_private_key("ssh-ed25519")
        client.write_private_key(dossier / "cle_ssh")
        (dossier / "cle_ssh").chmod(0o600)
        (dossier / "autorisees").write_bytes(client.export_public_key())
        self.cle_hote = " ".join(hote.export_public_key().decode().split()[:2])
        self.serveur = await asyncssh.listen("127.0.0.1", 0, server_host_keys=[hote], process_factory=self.traiter,
                                             authorized_client_keys=str(dossier / "autorisees"), encoding=None)
        self.port = self.serveur.get_port()
        return self

    async def traiter(self, p: asyncssh.SSHServerProcess):
        if p.command == "liste":
            p.stdout.write(self.LISTE.encode())
            p.exit(0)
            return
        vmid = p.command.removeprefix("entrer ")
        assert vmid.isdigit() and p.term_type == "xterm-256color"
        self.ouvertes += 1
        self.actifs.append(p)
        self.recu.append(("taille", p.term_size[:2]))
        invite = f"root@{vmid}:~# ".encode()
        p.stdout.write(invite)
        try:
            while True:
                try:
                    if not (d := await p.stdin.read(4096)):
                        break
                except asyncssh.TerminalSizeChanged as t:
                    self.recu.append(("taille", (t.width, t.height)))
                    continue
                self.recu.append(("tape", d))
                if d == b"exit\r":
                    break
                p.stdout.write(d.replace(b"\r", b"\r\n" + invite))
        except (asyncssh.Error, OSError):
            pass
        finally:
            self.ouvertes -= 1
            self.actifs.remove(p)
            p.exit(0)


class Appareil:
    """Un téléphone avec une clé d'accès."""

    def __init__(self, hote=HOTE, origine=ORIGINE, verifie=True):
        self.k = ec.generate_private_key(ec.SECP256R1())
        self.id = hashlib.sha256(str(id(self)).encode()).digest()
        self.hote, self.origine, self.drapeau = hote, origine, 0x05 if verifie else 0x01

    def _client(self, genre, defi):
        return json.dumps({"type": genre, "challenge": defi, "origin": self.origine, "crossOrigin": False}).encode()

    def creer(self, options):
        n = self.k.public_key().public_numbers()
        cose = encode_cbor({1: 2, 3: -7, -1: 1, -2: n.x.to_bytes(32, "big"), -3: n.y.to_bytes(32, "big")})
        auth = (hashlib.sha256(self.hote.encode()).digest() + bytes([self.drapeau | 0x40]) + bytes(4) + bytes(16)
                + len(self.id).to_bytes(2, "big") + self.id + cose)
        return {"id": b64(self.id), "rawId": b64(self.id), "type": "public-key", "clientExtensionResults": {}, "response": {
            "attestationObject": b64(encode_cbor({"fmt": "none", "attStmt": {}, "authData": auth})),
            "clientDataJSON": b64(self._client("webauthn.create", options["challenge"]))}}

    def signer(self, options):
        auth = hashlib.sha256(self.hote.encode()).digest() + bytes([self.drapeau]) + bytes(4)
        client = self._client("webauthn.get", options["challenge"])
        sig = self.k.sign(auth + hashlib.sha256(client).digest(), ec.ECDSA(hashes.SHA256()))
        return {"id": b64(self.id), "rawId": b64(self.id), "type": "public-key", "clientExtensionResults": {}, "response": {
            "authenticatorData": b64(auth), "clientDataJSON": b64(client), "signature": b64(sig), "userHandle": None}}


class Banc:
    def __init__(self, client, pve, etat, alertes, reglages):
        self.client, self.pve, self.etat, self.alertes, self.r = client, pve, etat, alertes, reglages

    async def post(self, chemin, corps, entetes=NOE):
        rep = await self.client.post(chemin, json=corps, headers=entetes)
        return rep.status, await rep.json()

    async def inscrire(self, appareil, nom="iPhone", code=None):
        _, d = await self.post("/api/code", {"pour": "cles", "code": code or self.etat.code_inscription()})
        _, o = await self.post("/api/cles/options", {"ticket": d.get("ticket")})
        return await self.post("/api/cles", {"defi": o["defi"], "nom": nom, "reponse": appareil.creer(o["options"])})

    async def ticket(self, appareil, **pour):
        _, o = await self.post("/api/defi", pour)
        return await self.post("/api/verifier", {"defi": o["defi"], "reponse": appareil.signer(o["options"])})

    async def console(self, ticket):
        ws = await self.client.ws_connect("/api/console", headers=NOE)
        await ws.send_json({"ticket": ticket, "colonnes": 80, "lignes": 24})
        return ws


@pytest_asyncio.fixture()
async def banc(tmp_path):
    pve = await FauxProxmox().demarrer(tmp_path)
    alertes = []

    async def evenement(req):
        alertes.append((req.headers.get("Authorization"), await req.json()))
        return web.json_response({"ok": True})
    hub = web.Application()
    hub.router.add_post("/api/consoles/evenement", evenement)
    serveur_hub = TestServer(hub)
    await serveur_hub.start_server()

    r = Reglages(hote=HOTE, hub=str(serveur_hub.make_url("")).rstrip("/"), cle=CLE, jeton="jeton", personnes=("noe@exemple.fr",),
                 ssh_adresse="127.0.0.1", ssh_port=pve.port, ssh_cle_hote=pve.cle_hote,
                 ssh_cle=str(tmp_path / "cle_ssh"), passerelle_ip="127.0.0.1", inactivite_s=2)
    etat = Etat(tmp_path / "etat.json")
    client = TestClient(TestServer(creer(r, etat)))
    await client.start_server()
    yield Banc(client, pve, etat, alertes, r)
    await client.close()
    pve.serveur.close()
    await serveur_hub.close()
