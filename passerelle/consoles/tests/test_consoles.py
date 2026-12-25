from __future__ import annotations

import asyncio
import dataclasses
import json
import subprocess
from pathlib import Path

import asyncssh
import pytest
from aiohttp import WSServerHandshakeError
from aiohttp.test_utils import TestClient, TestServer

from conftest import NOE, Appareil
from service.app import creer
from service.reglages import Etat

pytestmark = pytest.mark.asyncio


async def test_qui_entre(banc):
    c = banc.client
    for chemin in ("/sante", "/statut", "/manifest.webmanifest", "/apple-touch-icon.png", "/icones/icone-512.png"):
        assert (await c.get(chemin)).status == 200, chemin                  # ouverts, rien de secret
    for faux in ({}, {**NOE, "X-Passerelle-Cle": "x"}, {**NOE, "X-Authentik-Email": "autre@exemple.fr"},
                 {"X-Authentik-Email": "noe@exemple.fr"}):
        for chemin in ("/", "/api/etat", "/api/machines", "/web/consoles.js"):
            assert (await c.get(chemin, headers=faux)).status == 403, (faux, chemin)
    r = await c.get("/", headers=NOE)
    assert r.status == 200 and "{{" not in await r.text()
    csp = r.headers["Content-Security-Policy"]
    assert "script-src 'self';" in csp and f"frame-ancestors {banc.r.hub}" in csp


async def test_une_autre_page_web_ne_peut_rien_demander(banc):
    for faux in ({**NOE, "Origin": "https://cine.super-nono.cc"}, {k: v for k, v in NOE.items() if k != "Origin"},
                 {k: v for k, v in NOE.items() if k != "X-Site"}):
        assert (await banc.post("/api/defi", {"vmid": 115}, faux))[0] == 403
    with pytest.raises(WSServerHandshakeError):
        await banc.client.ws_connect("/api/console", headers={**NOE, "Origin": "https://cine.super-nono.cc"})


async def test_seule_la_passerelle_peut_se_connecter(banc, tmp_path):
    r = dataclasses.replace(banc.r, passerelle_ip="192.168.0.40")
    async with TestClient(TestServer(creer(r, Etat(tmp_path / "e.json")))) as c:
        assert (await c.get("/", headers=NOE)).status == 403
        assert (await c.get("/sante")).status == 403


async def test_machines(banc):
    d = await (await banc.client.get("/api/machines", headers=NOE)).json()
    assert [(m["vmid"], m["nom"], m["allumee"]) for m in d["machines"]] == [
        (115, "passerelle", True), (120, "eteinte", False), (170, "botpanel", True)]


async def test_ouvrir_une_console(banc):
    tel = Appareil()
    code, d = await banc.inscrire(tel)
    assert code == 200 and len(d["secours"]) == 8
    code, d = await banc.ticket(tel, vmid=115)
    assert code == 200, d
    ws = await banc.console(d["ticket"])
    assert await ws.receive_json() == {"ouverte": "passerelle", "reprise": False}
    assert await ws.receive_bytes() == b"root@115:~# "
    await ws.send_bytes("é".encode())
    assert await ws.receive_bytes() == "é".encode()
    await ws.send_json({"colonnes": 100, "lignes": 30})
    await ws.send_json({"colonnes": "1:1:0:4:rm", "lignes": 30})            # ignoré : que des nombres
    await ws.send_bytes(b"exit\r")
    assert (await ws.receive_json())["fin"] == "terminee"
    assert [r for r in banc.pve.recu if r[0] == "taille"] == [("taille", (80, 24)), ("taille", (100, 30))]
    await asyncio.sleep(0.05)
    jeton, alerte = banc.alertes[-1]
    assert jeton == "Bearer jeton" and alerte["machine"] == "passerelle" and alerte["avec"] == "iPhone"
    # Le ticket est brûlé, et n'est jamais accepté deux fois.
    ws = await banc.console(d["ticket"])
    assert (await ws.receive_json())["fin"] == "erreur"
    assert banc.pve.ouvertes == 0


async def test_cle_d_acces_refusee(banc):
    tel = Appareil()
    await banc.inscrire(tel)
    assert (await banc.ticket(Appareil(), vmid=115))[0] == 403              # clé inconnue
    voleur = Appareil()
    voleur.id = tel.id                                                       # bon numéro, mauvaise signature
    assert (await banc.ticket(voleur, vmid=115))[0] == 403
    for champ, valeur in (("origine", "https://cine.super-nono.cc"), ("hote", "super-nono.cc"), ("drapeau", 0x01)):
        avant = getattr(tel, champ)
        setattr(tel, champ, valeur)                                          # autre site, ou visage pas vérifié
        assert (await banc.ticket(tel, vmid=115))[0] == 403, champ
        setattr(tel, champ, avant)
    # Une réponse ne sert qu'une fois.
    _, o = await banc.post("/api/defi", {"vmid": 115})
    rep = {"defi": o["defi"], "reponse": tel.signer(o["options"])}
    assert (await banc.post("/api/verifier", rep))[0] == 200
    assert (await banc.post("/api/verifier", rep))[0] == 403


async def test_un_ticket_ne_sert_qu_a_une_chose(banc):
    tel = Appareil()
    await banc.inscrire(tel)
    _, d = await banc.ticket(tel, vmid=115)
    assert (await banc.post("/api/cles/options", {"ticket": d["ticket"]}))[0] == 403
    _, d = await banc.ticket(tel, pour="cles")
    ws = await banc.console(d["ticket"])
    assert (await ws.receive_json())["fin"] == "erreur"
    for vmid in (99, "115", True, None, "../../x"):
        assert (await banc.post("/api/defi", {"vmid": vmid}))[0] == 403


async def test_codes(banc):
    tel = Appareil()
    code = banc.etat.code_inscription()
    assert (await banc.post("/api/code", {"vmid": 115, "code": code}))[0] == 403   # n'ouvre pas de console
    _, d = await banc.inscrire(tel)
    secours = d["secours"][0]
    assert secours not in banc.etat.chemin.read_text() and banc.etat.chemin.stat().st_mode & 0o777 == 0o600
    c, t = await banc.post("/api/code", {"vmid": 115, "code": secours.lower().replace("-", " ")})
    assert c == 200
    ws = await banc.console(t["ticket"])
    assert await ws.receive_json() == {"ouverte": "passerelle", "reprise": False}
    await ws.close()
    assert (await banc.post("/api/code", {"vmid": 115, "code": secours}))[0] == 403
    for _ in range(5):
        await banc.post("/api/code", {"vmid": 115, "code": "FAUX"})
    c, r = await banc.post("/api/code", {"vmid": 115, "code": d["secours"][1]})
    assert c == 403 and "quart d'heure" in r["message"]


async def test_plusieurs_cles(banc):
    tel, pc = Appareil(), Appareil()
    await banc.inscrire(tel)
    _, d = await banc.ticket(tel, pour="cles")
    assert (await banc.post("/api/cles/retirer", {"ticket": d["ticket"], "id": "x"}))[0] == 403
    _, d = await banc.ticket(tel, pour="cles")
    _, o = await banc.post("/api/cles/options", {"ticket": d["ticket"]})
    c, r = await banc.post("/api/cles", {"defi": o["defi"], "nom": "PC", "reponse": pc.creer(o["options"])})
    assert c == 200 and r["secours"] == []                                   # les codes ne changent pas
    assert (await banc.ticket(pc, vmid=115))[0] == 200
    e = await (await banc.client.get("/api/etat", headers=NOE)).json()
    assert [k["nom"] for k in e["cles"]] == ["iPhone", "PC"] and "publique" not in json.dumps(e)
    _, d = await banc.ticket(pc, pour="cles")
    assert (await banc.post("/api/cles/retirer", {"ticket": d["ticket"], "id": e["cles"][0]["id"]}))[0] == 200
    assert (await banc.ticket(tel, vmid=115))[0] == 403
    _, d = await banc.ticket(pc, pour="cles")
    c, r = await banc.post("/api/cles/retirer", {"ticket": d["ticket"], "id": e["cles"][1]["id"]})
    assert c == 403 and "dernière" in r["message"]


async def entrer(banc, appareil, vmid=170):
    _, d = await banc.ticket(appareil, vmid=vmid)
    ws = await banc.console(d["ticket"])
    return ws, await ws.receive_json()


async def test_coupure_puis_reprise(banc):
    """L'iPhone passe sur une autre appli : la commande continue, et on retrouve l'écran."""
    tel, pc = Appareil(), Appareil()
    await banc.inscrire(tel)
    ws, _ = await entrer(banc, tel)
    await ws.receive_bytes()
    await ws.send_bytes(b"apt upgrade\r")
    await ws.receive_bytes()
    await ws.close()                                                         # coupé, sans « Fermer »
    await asyncio.sleep(0.1)
    banc.pve.actifs[0].stdout.write(b"suite")
    d = await (await banc.client.get("/api/machines", headers=NOE)).json()
    assert [m["vmid"] for m in d["machines"] if m["ouverte"]] == [170]
    ws, premier = await entrer(banc, tel)
    assert premier == {"ouverte": "botpanel", "reprise": True} and banc.pve.ouvertes == 1
    assert await ws.receive_bytes() == b"root@170:~# apt upgrade\r\nroot@170:~# suite"
    # Un autre appareil la reprend : le premier est coupé, la machine non.
    ws2, premier = await entrer(banc, tel)
    assert premier["reprise"] and (await ws.receive_json())["fin"] == "reprise"
    await ws2.receive_bytes()
    await ws2.send_bytes(b"a")
    assert await ws2.receive_bytes() == b"a"
    # « Fermer » déconnecte pour de vrai.
    await ws2.send_json({"fermer": True})
    await ws2.receive()
    await asyncio.sleep(0.1)
    assert banc.pve.ouvertes == 0


async def test_fermeture_sans_rien_taper(banc):
    tel = Appareil()
    await banc.inscrire(tel)
    ws, _ = await entrer(banc, tel)
    await ws.receive_bytes()
    await asyncio.sleep(1.2)
    await ws.send_bytes(b"a")                                                # taper repousse la fermeture
    await ws.receive_bytes()
    await ws.send_json({"colonnes": 90, "lignes": 30})                       # changer la taille, non
    with pytest.raises(asyncio.TimeoutError):
        await ws.receive(timeout=1.2)
    assert (await ws.receive_json(timeout=2))["fin"] == "inactivite"
    for _ in range(4):                                                       # une commande qui affiche encore continue
        await asyncio.sleep(0.8)
        banc.pve.actifs[0].stdout.write(b".")
    assert banc.pve.ouvertes == 1
    await asyncio.sleep(3)                                                   # plus rien : la machine est quittée
    assert banc.pve.ouvertes == 0


async def test_six_machines_au_plus(banc):
    banc.pve.LISTE = "".join(f"{n} running m{n}\n" for n in range(101, 109))
    tel = Appareil()
    await banc.inscrire(tel)
    ouvertes = [await entrer(banc, tel, n) for n in range(101, 107)]
    assert "Déjà 6" in (await entrer(banc, tel, 107))[1]["message"]
    await ouvertes[2][0].close()                                             # une session sans personne laisse sa place
    await asyncio.sleep(0.1)
    assert (await entrer(banc, tel, 107))[1]["ouverte"] == "m107" and banc.pve.ouvertes == 6


async def test_machine_eteinte_ou_inconnue(banc):
    tel = Appareil()
    await banc.inscrire(tel)
    for vmid, mot in ((120, "éteinte"), (200, "n'existe pas")):
        _, d = await banc.ticket(tel, vmid=vmid)
        ws = await banc.console(d["ticket"])
        assert mot in (await ws.receive_json())["message"]


async def test_proxmox_verifie(banc, tmp_path):
    autre = asyncssh.generate_private_key("ssh-ed25519")
    autre.write_private_key(tmp_path / "autre")
    for change, mot in (({"ssh_cle_hote": " ".join(autre.export_public_key().decode().split()[:2])}, "a changé"),
                        ({"ssh_cle": str(tmp_path / "autre")}, "refuse la clé"), ({"ssh_port": 1}, "injoignable")):
        r = dataclasses.replace(banc.r, **change)
        async with TestClient(TestServer(creer(r, Etat(tmp_path / "e.json")))) as c:
            rep = await c.get("/api/machines", headers=NOE)
            assert rep.status == 502 and mot in (await rep.json())["message"]


async def test_le_script_de_proxmox_ne_fait_que_deux_choses(tmp_path):
    """acces-proxmox.sh, le vrai, avec un faux « pct »."""
    (tmp_path / "pct").write_text(
        '#!/bin/sh\n[ "$1" = list ] && printf "VMID Status Lock Name\\n115 running  hub\\n120 stopped backup vieux\\n" || echo "pct $*"\n')
    (tmp_path / "pct").chmod(0o755)
    script = (Path(__file__).parent.parent / "acces-proxmox.sh").read_text().replace("PATH=", f"PATH={tmp_path}:")

    def lancer(demande):
        r = subprocess.run(["bash", "-c", script], env={"SSH_ORIGINAL_COMMAND": demande}, capture_output=True, text=True)
        return r.returncode, r.stdout
    assert lancer("liste") == (0, "115 running hub\n120 stopped vieux\n")
    assert lancer("entrer 115") == (0, "pct enter 115\n")
    for faux in ("", "id", "entrer", "entrer 0", "entrer 115; id", "entrer 115\nid", "entrer 115 --x", "entrer $(id)",
                 "liste; id", "liste\nid", " liste", "entrer -1", "shell"):
        assert lancer(faux) == (1, ""), faux


async def test_etat_abime_ne_rouvre_pas_l_inscription(banc):
    await banc.inscrire(Appareil())
    banc.etat.chemin.write_text("{")
    assert (await banc.client.get("/api/etat", headers=NOE)).status == 500
