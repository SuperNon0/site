"""Passe la liste de cas commune (kits/cas.json) sur un des deux sites d'essai : le kit Python et le kit Node
doivent répondre pareil.

    python3 kits/tester.py python      # site-essai/python (kit Python)
    python3 kits/tester.py node        # site-essai/node (kit Node ; npm install fait avant)
    python3 kits/tester.py node-http   # le même site, Express remplacé par appHttp() du kit (rien à installer)

Le site est lancé sur un port libre avec un site.json et une copie de l'interface commune à lui, dans un
dossier temporaire. Rien n'est envoyé ailleurs. Code de sortie 0 = tous les cas passent.
"""

from __future__ import annotations

import gzip
import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path

ICI = Path(__file__).resolve().parent
PASSERELLE = ICI.parent
sys.path.insert(0, str(PASSERELLE / "hub" / "hub" / "static" / "kit"))

CLE = "cle-du-site-" + "s" * 40
JETON = "jeton-du-site-" + "j" * 40
SECRET_MCP = "secret-mcp-des-essais-" + "m" * 30
LIEN = "https://essai.super-nono.cc"
BASE_SITE_JSON = {"format": 1, "site": "essai", "hub": "http://127.0.0.1:9", "lien": LIEN, "jeton": JETON,
                  "cles": [{"valeur": CLE}], "modules": {}, "maintenance": {"actif": False, "message": "", "fin": None},
                  "groupes": {"admins": "authentik Admins"}}


def port_libre() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def fusion(a: dict, b: dict) -> dict:
    out = dict(a)
    for k, v in b.items():
        out[k] = fusion(out[k], v) if isinstance(v, dict) and isinstance(out.get(k), dict) else v
    return out


def valeur(d, chemin: str):
    """« sections[].id » → liste ; « icons[2].purpose » → valeur ; KeyError si absent."""
    morceaux = chemin.replace("[]", ".[]").split(".")
    courant = [d]
    liste = False
    for m in morceaux:
        if m == "":
            continue
        if m == "[]":
            courant = [x for c in courant for x in c]
            liste = True
            continue
        idx = None
        if m.endswith("]") and "[" in m:
            m, idx = m[:m.index("[")], int(m[m.index("[") + 1:-1])
        suite = []
        for c in courant:
            x = c[m] if m else c
            suite.append(x[idx] if idx is not None else x)
        courant = suite
    return courant if liste else courant[0]


def entetes(qui: str) -> dict:
    personne = {"X-Passerelle-Cle": CLE, "X-Authentik-Email": "noe@exemple.fr", "X-Authentik-Username": "noe",
                "X-Authentik-Name": "Noe"}
    if qui == "admin":
        return {**personne, "X-Authentik-Groups": "authentik Admins"}
    if qui == "membre":
        return {**personne, "X-Authentik-Email": "lea@exemple.fr", "X-Authentik-Username": "lea", "X-Authentik-Groups": "Membres"}
    if qui == "faux":
        return {**personne, "X-Passerelle-Cle": "pas-la-bonne-cle-" + "x" * 30, "X-Authentik-Groups": "authentik Admins"}
    if qui == "hub":
        return {"Authorization": f"Bearer {JETON}"}
    if qui == "claude":
        import passerelle_auth as pa
        j = pa.sceller(LIEN, "ra_", {"t": "at", "e": "noe@exemple.fr", "n": "Noe", "a": True, "g": pa.generation(),
                                     "exp": pa._maintenant() + 600})
        return {"Authorization": f"Bearer {j}"}
    return {}


class PasDeRedirection(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k):
        return None


def appeler(port: int, r: dict) -> tuple[int, dict, str]:
    corps = r.get("corps")
    h = {**entetes(r.get("qui", "aucun")), "Accept": "application/json"}
    if corps is not None:
        h["Content-Type"] = "application/json"
    h.update(r.get("entetes") or {})
    if r.get("x_site"):
        h["X-Site"] = "1"
    req = urllib.request.Request(f"http://127.0.0.1:{port}{r['chemin']}", method=r.get("methode", "GET"),
                                 data=json.dumps(corps).encode() if corps is not None else None, headers=h)
    ouvreur = urllib.request.build_opener(PasDeRedirection)
    try:
        with ouvreur.open(req, timeout=10) as rep:
            brut = rep.read()
            if rep.headers.get("Content-Encoding") == "gzip":
                brut = gzip.decompress(brut)
            return rep.status, dict(rep.headers.items()), brut.decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        return e.code, dict(e.headers.items()), e.read().decode("utf-8", "replace")


def verifier(cas: dict, statut: int, h: dict, texte: str) -> list[str]:
    a, ko = cas["attendu"], []
    if "statut" in a and statut != a["statut"]:
        ko.append(f"statut {statut} au lieu de {a['statut']}")
    if "contient" in a and a["contient"] not in texte:
        ko.append(f"ne contient pas « {a['contient']} »")
    if "absent" in a and a["absent"] in texte:
        ko.append(f"contient « {a['absent']} »")
    hb = {k.lower(): v for k, v in h.items()}
    for k, v in (a.get("entetes") or {}).items():
        if v not in hb.get(k.lower(), ""):
            ko.append(f"en-tête {k} = « {hb.get(k.lower(), '')} »")
    if a.get("json") or a.get("json_liste"):
        try:
            d = json.loads(texte)
        except ValueError:
            return ko + ["réponse pas en JSON"]
        for chemin, attendu in (a.get("json") or {}).items():
            try:
                v = valeur(d, chemin)
            except (KeyError, IndexError, TypeError):
                ko.append(f"{chemin} absent")
                continue
            if v != attendu:
                ko.append(f"{chemin} = {v!r} au lieu de {attendu!r}")
        for chemin, attendu in (a.get("json_liste") or {}).items():
            try:
                v = valeur(d, chemin)
            except (KeyError, IndexError, TypeError):
                v = []
            if attendu not in v:
                ko.append(f"{attendu!r} pas dans {chemin} ({v!r})")
    return ko


def lancer(langage: str, dossier: Path, port: int, plus: dict | None = None) -> subprocess.Popen:
    env = {**os.environ, "PASSERELLE_SITE_JSON": str(dossier / "etat" / "site.json"),
           "ESSAI_DONNEES": str(dossier / "donnees"), "PASSERELLE_MCP_SECRET": SECRET_MCP,
           "PASSERELLE_MCP_FICHIER": str(dossier / "mcp-oauth.json"), "PORT": str(port)}
    for k in ("PASSERELLE_CLE", "PASSERELLE_DEV_EMAIL", "PASSERELLE_URL_SITE", "PASSERELLE_HUB_URL", "ESSAI_TITRE",
              "ESSAI_IDENTITE"):
        env.pop(k, None)
    env.update(plus or {})
    if langage == "python":
        site = PASSERELLE / "site-essai" / "python"
        cmd = [sys.executable, "-c", f"from app import app; app.run(port={port}, threaded=True)"]
    else:
        site = PASSERELLE / "site-essai" / "node"
        sans = ["--import", (ICI / "node" / "essais" / "sans-express.mjs").as_uri()] if langage == "node-http" else []
        cmd = ["node", "--no-warnings", *sans, "app.ts"]
    p = subprocess.Popen(cmd, cwd=site, env=env, stdout=subprocess.DEVNULL, stderr=open(dossier / "site.log", "w"))
    for _ in range(100):
        try:
            urllib.request.urlopen(f"http://127.0.0.1:{port}/sante", timeout=1)
            return p
        except OSError:
            if p.poll() is not None:
                raise RuntimeError(f"Le site {langage} n'a pas démarré :\n" + (dossier / "site.log").read_text()[-2000:])
            time.sleep(0.1)
    p.kill()
    raise RuntimeError(f"Le site {langage} ne répond pas.")


def faux_hub(fichiers: dict[str, bytes], tricher: str = ""):
    """Un hub qui ne sert que /commun/v1/ (manifeste + fichiers). tricher = un fichier servi faux."""
    import hashlib
    import http.server
    import threading
    resume = "\n".join(f"{c}:{hashlib.sha256(b).hexdigest()}" for c, b in sorted(fichiers.items()))
    manifeste = json.dumps({"format": 1, "version": "v1", "empreinte": hashlib.sha256(resume.encode()).hexdigest()[:16],
                            "fichiers": {c: {"sha256": hashlib.sha256(b).hexdigest(), "taille": len(b)}
                                         for c, b in fichiers.items()}}).encode()

    class Gestion(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            c = self.path.removeprefix("/commun/v1/")
            corps = manifeste if c == "manifeste.json" else fichiers.get(c)
            if corps is not None and c == tricher:
                corps = b"X" * len(corps)
            self.send_response(200 if corps is not None else 404)
            self.end_headers()
            self.wfile.write(corps or b"")

        def log_message(self, *a):
            pass

    serveur = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Gestion)
    threading.Thread(target=serveur.serve_forever, daemon=True).start()
    return serveur


def secours(langage: str, bavard: bool = True) -> list[tuple[str, list[str]]]:
    """Sans agent : le site prend l'interface commune sur le hub (copie de secours vérifiée), et sert l'appli."""
    fichiers = {"commun.css": b":root{--secours:1}", "commun.js": b"// secours", "polices/a.woff2": b"\x00\x01"}
    echecs = []
    for nom, tricher, attendu in [("sans agent : style pris sur le hub", "", 200),
                                  ("sans agent : fichier faux sur le hub refusé", "commun.js", 503)]:
        hub = faux_hub(fichiers, tricher)
        dossier = Path(tempfile.mkdtemp(prefix=f"secours-{langage}-"))
        (dossier / "etat").mkdir()
        (dossier / "etat" / "site.json").write_text(json.dumps(BASE_SITE_JSON))
        port = port_libre()
        p = lancer(langage, dossier, port, {"PASSERELLE_HUB_URL": f"http://127.0.0.1:{hub.server_port}"})
        ko = []
        try:
            statut, _h, texte = appeler(port, {"chemin": "/commun/v1/commun.css"})
            if statut != attendu:
                ko.append(f"statut {statut} au lieu de {attendu}")
            if attendu == 200:
                if texte != fichiers["commun.css"].decode():
                    ko.append("commun.css différent de celui du hub")
                if not (dossier / "donnees" / "commun-secours" / "v1" / "polices" / "a.woff2").exists():
                    ko.append("copie de secours pas gardée dans les données")
                statut, _h, texte = appeler(port, {"chemin": "/statut"})
                if '"ok": true' not in texte.replace('"ok":true', '"ok": true'):
                    ko.append(f"/statut pas ok : {texte[:200]}")
            elif (dossier / "donnees" / "commun-secours" / "v1").exists():
                ko.append("copie fausse gardée")
        finally:
            p.terminate()
            try:
                p.wait(5)
            except subprocess.TimeoutExpired:
                p.kill()
            hub.shutdown()
            shutil.rmtree(dossier, ignore_errors=True)
        if bavard:
            print(("  ✓ " if not ko else "  ✗ ") + nom + ("" if not ko else " : " + " ; ".join(ko)))
        if ko:
            echecs.append((nom, ko))
    return echecs


def passer(langage: str, bavard: bool = True) -> list[tuple[str, list[str]]]:
    os.environ["PASSERELLE_MCP_SECRET"] = SECRET_MCP          # le même que le site : pour signer le jeton « claude »
    cas = json.loads((ICI / "cas.json").read_text(encoding="utf-8"))["cas"]
    dossier = Path(tempfile.mkdtemp(prefix=f"cas-{langage}-"))
    os.environ["PASSERELLE_MCP_FICHIER"] = str(dossier / "mcp-oauth.json")
    copie = dossier / "etat" / "commun" / "v1"
    copie.mkdir(parents=True)
    (copie / "manifeste.json").write_text(json.dumps({"empreinte": "abc", "fichiers": {"commun.js": {"sha256": "f" * 64}}}))
    (copie / "commun.css").write_text(":root{--essai:1}")
    (copie / "commun.js").write_text("// commun")
    (copie / "sw.js").write_text("// sw")
    (copie / ".cache").write_text("secret")
    site_json = dossier / "etat" / "site.json"
    site_json.write_text(json.dumps(BASE_SITE_JSON))
    port = port_libre()
    p = lancer(langage, dossier, port)
    echecs, actuel = [], {}
    try:
        for c in cas:
            voulu = c.get("site_json") or {}
            if voulu != actuel:
                site_json.write_text(json.dumps(fusion(BASE_SITE_JSON, voulu)))
                actuel = voulu
                time.sleep(1.15)         # le kit relit site.json au plus une fois par seconde
            statut, h, texte = appeler(port, c["requete"])
            ko = verifier(c, statut, h, texte)
            if bavard:
                print(("  ✓ " if not ko else "  ✗ ") + c["nom"] + ("" if not ko else " : " + " ; ".join(ko)))
            if ko:
                echecs.append((c["nom"], ko))
    finally:
        p.terminate()
        try:
            p.wait(5)
        except subprocess.TimeoutExpired:
            p.kill()
        shutil.rmtree(dossier, ignore_errors=True)
    return echecs + secours(langage, bavard)


if __name__ == "__main__":
    if len(sys.argv) != 2 or sys.argv[1] not in ("python", "node", "node-http"):
        sys.exit("Usage : python3 kits/tester.py python|node|node-http")
    print(f"Kit {sys.argv[1]} :")
    e = passer(sys.argv[1])
    n = len(json.loads((ICI / "cas.json").read_text(encoding="utf-8"))["cas"]) + 2   # + les 2 cas « secours »
    print(f"{n - len(e)} / {n} cas passent.")
    sys.exit(1 if e else 0)
