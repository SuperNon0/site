"""Un vrai service, un faux Proxmox (HTTPS, même langage que « termproxy ») et un faux hub. L'appareil qui porte la
clé d'accès est imité avec de vraies signatures : la vérification WebAuthn est la vraie."""

from __future__ import annotations

import asyncio
import datetime
import hashlib
import json
import ssl
import sys
from pathlib import Path

import pytest_asyncio
from aiohttp import web
from aiohttp.test_utils import TestClient, TestServer
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.x509.oid import NameOID
from webauthn.helpers import encode_cbor

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from service.app import creer  # noqa: E402
from service.cles import b64, deb64  # noqa: E402
from service.reglages import Etat, Reglages  # noqa: E402

CLE = "cle-de-test-" + "x" * 40
HOTE = "consoles.super-nono.cc"
ORIGINE = f"https://{HOTE}"
NOE = {"X-Passerelle-Cle": CLE, "X-Authentik-Email": "Noe@exemple.fr", "X-Site": "1", "Origin": ORIGINE}


def certificat(dossier: Path) -> tuple[ssl.SSLContext, str]:
    k = ec.generate_private_key(ec.SECP256R1())
    nom = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "pve")])
    n = datetime.datetime.now(datetime.timezone.utc)
    c = (x509.CertificateBuilder().subject_name(nom).issuer_name(nom).public_key(k.public_key())
         .serial_number(1).not_valid_before(n - datetime.timedelta(days=1)).not_valid_after(n + datetime.timedelta(days=9))
         .sign(k, hashes.SHA256()))
    (dossier / "pve.pem").write_bytes(
        k.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption())
        + c.public_bytes(serialization.Encoding.PEM))
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    ctx.load_cert_chain(dossier / "pve.pem")
    return ctx, c.fingerprint(hashes.SHA256()).hex(":").upper()


class FauxProxmox:
    """Ne répond que si le ticket, le jeton CSRF et la première ligne de la console sont bons."""

    def __init__(self):
        self.recu: list[tuple[str, object]] = []
        self.ouvertes = 0
        self.app = web.Application()
        n = "/api2/json/nodes/pve1/lxc/{vmid}"
        self.app.add_routes([web.post("/api2/json/access/ticket", self.ticket),
                             web.get("/api2/json/cluster/resources", self.liste),
                             web.post(n + "/termproxy", self.termproxy), web.get(n + "/vncwebsocket", self.ws)])

    async def ticket(self, req):
        d = await req.post()
        if d.get("username") != "consoles@pve" or d.get("password") != "mdp":
            return web.Response(status=401)
        return web.json_response({"data": {"ticket": "PVE:consoles@pve:AB+C/D==", "CSRFPreventionToken": "csrf"}})

    def _ok(self, req):
        if req.cookies.get("PVEAuthCookie") != "PVE%3Aconsoles%40pve%3AAB%2BC%2FD%3D%3D":
            raise web.HTTPUnauthorized

    async def liste(self, req):
        self._ok(req)
        return web.json_response({"data": [
            {"type": "lxc", "vmid": 170, "name": "botpanel", "node": "pve1", "status": "running"},
            {"type": "lxc", "vmid": 115, "name": "passerelle", "node": "pve1", "status": "running"},
            {"type": "lxc", "vmid": 120, "name": "eteinte", "node": "pve1", "status": "stopped"},
            {"type": "lxc", "vmid": 900, "name": "modele", "node": "pve1", "status": "stopped", "template": 1},
            {"type": "qemu", "vmid": 200, "name": "vm", "node": "pve1", "status": "running"}]})

    async def termproxy(self, req):
        self._ok(req)
        if req.headers.get("CSRFPreventionToken") != "csrf":
            raise web.HTTPForbidden
        return web.json_response({"data": {"port": "5900", "ticket": "PVEVNC:x+y/z==", "user": "consoles@pve"}})

    async def ws(self, req):
        self._ok(req)
        if req.query != {"port": "5900", "vncticket": "PVEVNC:x+y/z=="}:
            raise web.HTTPForbidden
        s = web.WebSocketResponse(protocols=("binary",))
        await s.prepare(req)
        assert await s.receive_str() == "consoles@pve:PVEVNC:x+y/z==\n"
        self.ouvertes += 1
        invite = f"root@{req.match_info['vmid']}:~# ".encode()
        await s.send_bytes(b"OK" + invite)
        try:
            async for m in s:
                brut = m.data.encode() if isinstance(m.data, str) else m.data
                if brut == b"2":
                    self.recu.append(("ping", None))
                elif brut.startswith(b"1:"):
                    self.recu.append(("taille", brut.decode()))
                else:
                    genre, longueur, reste = brut.split(b":", 2)
                    assert genre == b"0" and int(longueur) == len(reste)
                    self.recu.append(("tape", reste))
                    if reste == b"exit\r":
                        await s.close()
                    else:
                        await s.send_bytes(reste.replace(b"\r", b"\r\n" + invite))
        finally:
            self.ouvertes -= 1
        return s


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
    ctx, empreinte = certificat(tmp_path)
    pve = FauxProxmox()
    serveur_pve = TestServer(pve.app, scheme="https")
    await serveur_pve.start_server(ssl=ctx)
    alertes = []

    async def evenement(req):
        alertes.append((req.headers.get("Authorization"), await req.json()))
        return web.json_response({"ok": True})
    hub = web.Application()
    hub.router.add_post("/api/consoles/evenement", evenement)
    serveur_hub = TestServer(hub)
    await serveur_hub.start_server()

    r = Reglages(hote=HOTE, hub=str(serveur_hub.make_url("")).rstrip("/"), cle=CLE, jeton="jeton", personnes=("noe@exemple.fr",),
                 pve_adresse=f"https://127.0.0.1:{serveur_pve.port}", pve_empreinte=empreinte,
                 pve_utilisateur="consoles@pve", pve_mot_de_passe="mdp", passerelle_ip="127.0.0.1", inactivite_s=2)
    etat = Etat(tmp_path / "etat.json")
    client = TestClient(TestServer(creer(r, etat)))
    await client.start_server()
    yield Banc(client, pve, etat, alertes, r)
    await client.close()
    await asyncio.gather(serveur_pve.close(), serveur_hub.close())
