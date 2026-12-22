#!/usr/bin/env python3
"""Le bouton « Réparer » du hub, côté LXC (en root, lancé par systemd : passerelle-reparer.path).

Le hub ne pilote pas Docker (exprès) : il dépose UNE demande dans data/hub/reparer/demande :
  {"id": "…", "quoi": "regarder"}                          mesure seulement, ne change rien
  {"id": "…", "quoi": "reparer", "actions": ["images"]}    fait les actions de la liste fermée ACTIONS
et ce script répond dans le même dossier :
  apercu.json   ce qui prend de la place, et ce que chaque action libérerait
  etat.json     le ménage en cours ou le dernier : une ligne par action, puis « tout marche encore »

Ce qui rend le bouton sans risque (condition de Noë, 22/12/2026) :
  - une demande ne contient que des noms d'actions connues, jamais une commande ni un chemin ;
  - rien ici n'efface un compte, un réglage, un site, une sauvegarde ou un volume Docker ;
  - chaque action revérifie tout au moment de travailler, et ne fait rien au moindre doute ;
  - jamais pendant une mise à jour (verrou partagé avec maj/apres-git.sh) ;
  - à la fin, on regarde que tous les conteneurs tournent encore, et on s'arrête au premier problème.
"""

from __future__ import annotations

import fcntl
import json
import os
import re
import shutil
import signal
import stat
import subprocess
import sys
import threading
import time
from datetime import datetime
from pathlib import Path

ICI = Path(__file__).resolve().parent.parent          # dossier passerelle/
DOSSIER = ICI / "data/hub/reparer"
VERROU = Path("/run/lock/passerelle-travaux.lock")
APT = Path("/var/cache/apt/archives")
SYSTEME = Path("/var/log/journal")
AGENT = Path("/var/lib/passerelle-agent")

Mo = 1024 * 1024
SYSTEME_GARDE = 100 * Mo      # ce qu'on garde du journal du système
CACHE_AGE = "72h"             # le cache de construction plus récent sert encore à aller vite
ATTENTE_SANTE = 90            # secondes laissées aux conteneurs pour se dire en forme


class Refus(Exception):
    """L'action n'a rien touché : les conditions ne sont pas réunies."""


# ------------------------------------------------------------------ outils
def lancer(*cmd: str, duree: int = 120) -> str:
    """Lance une commande dans passerelle/ et rend sa sortie. Lève RuntimeError si elle rate."""
    p = subprocess.Popen(cmd, cwd=ICI, text=True, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                         stderr=subprocess.PIPE, start_new_session=True)
    try:
        sortie, err = p.communicate(timeout=duree)
    except subprocess.TimeoutExpired:
        os.killpg(p.pid, signal.SIGTERM)
        p.communicate()
        raise RuntimeError(f"trop long (plus de {duree // 60} min)") from None
    except BaseException:             # service arrêté : on ne laisse pas la commande tourner seule derrière nous
        os.killpg(p.pid, signal.SIGTERM)
        raise
    if p.returncode:
        e = RuntimeError((err.strip() or sortie.strip() or f"code {p.returncode}").splitlines()[-1][:300])
        e.code, e.sortie = p.returncode, sortie
        raise e
    return sortie


def lignes_json(texte: str) -> list[dict]:
    return [json.loads(l) for l in texte.splitlines() if l.strip()]


def octets(texte: str) -> int:
    """« 1.2GB (30%) » (écriture de Docker) → octets."""
    m = re.match(r"\s*([\d.]+)\s*([kKMGT]?)i?B", texte or "")
    return int(float(m[1]) * 1000 ** " KMGT".index(m[2].upper() or " ")) if m else 0


def poids(chemin: Path) -> int:
    """Place prise par un dossier, sans suivre les liens."""
    total = 0
    for racine, _, fichiers in os.walk(chemin):
        for f in fichiers:
            try:
                total += os.lstat(os.path.join(racine, f)).st_blocks * 512
            except OSError:
                pass
    return total


def disque() -> dict:
    u = shutil.disk_usage(ICI / "data")
    return {"total": u.total, "libre": u.free, "utilise": u.used}


def maintenant() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


# Le dossier appartient au hub (compte 1000) : on n'y suit jamais un lien, pour qu'une écriture faite ici en root
# ne puisse pas arriver ailleurs.
def ouvrir_dossier() -> int:
    return os.open(DOSSIER, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)


def ecrire(nom: str, d: dict) -> None:
    dfd = ouvrir_dossier()
    try:
        tmp = f".{nom}.{os.getpid()}.{threading.get_ident()}"
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o644, dir_fd=dfd)
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            os.fchmod(f.fileno(), 0o644)
            json.dump(d, f, ensure_ascii=False)
        os.rename(tmp, nom, src_dir_fd=dfd, dst_dir_fd=dfd)
    finally:
        os.close(dfd)


def prendre_demande() -> dict | None:
    dfd = ouvrir_dossier()
    try:
        try:
            fd = os.open("demande", os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=dfd)
        except FileNotFoundError:
            return None
        except OSError:
            os.unlink("demande", dir_fd=dfd)
            return None
        with os.fdopen(fd, "rb") as f:
            brut = f.read(4096) if stat.S_ISREG(os.fstat(f.fileno()).st_mode) else b""
        os.unlink("demande", dir_fd=dfd)
    finally:
        os.close(dfd)
    try:
        d = json.loads(brut)
    except ValueError:
        return None
    return d if isinstance(d, dict) else None


# ------------------------------------------------------------------ Docker
def docker_df() -> dict[str, dict]:
    return {l["Type"]: l for l in lignes_json(lancer("docker", "system", "df", "--format", "json"))}


def conteneurs() -> dict[str, dict]:
    """service → état, pour les conteneurs de la Passerelle."""
    return {c["Service"]: c for c in lignes_json(lancer("docker", "compose", "ps", "-a", "--format", "json"))}


def problemes() -> list[str]:
    """Ce qui ne tourne pas : un service sans conteneur, arrêté, ou qui se dit malade."""
    voulus = lancer("docker", "compose", "config", "--services").split()
    la = conteneurs()
    sortie = []
    for s in sorted(voulus):
        c = la.get(s)
        if c is None:
            sortie.append(f"{s} n'a pas de conteneur")
        elif c.get("State") != "running":
            sortie.append(f"{s} est arrêté")
        elif c.get("Health") in ("unhealthy", "starting"):
            sortie.append(f"{s} ne va pas bien" if c["Health"] == "unhealthy" else f"{s} démarre encore")
    return sortie


def journaux() -> list[tuple[Path, int]]:
    """Les journaux des conteneurs et leur taille. Seulement de vrais journaux, dans le dossier de Docker."""
    ids = lancer("docker", "ps", "-aq", "--no-trunc").split()
    if not ids:
        return []
    racine = Path(lancer("docker", "info", "-f", "{{.DockerRootDir}}").strip()).resolve() / "containers"
    sortie = []
    for i in ids:
        try:
            p = Path(lancer("docker", "inspect", "-f", "{{.LogPath}}", i).strip())
        except RuntimeError:
            continue            # conteneur parti entre-temps
        if p == racine / i / f"{i}-json.log" and p.is_file() and not p.is_symlink():
            sortie.append((p, p.stat().st_blocks * 512))
    return sortie


# ------------------------------------------------------------------ les actions : mesurer() et faire()
def m_images() -> dict:
    # « au plus » : selon le stockage de Docker, il compte aussi la version compressée ou des couches partagées.
    return {"gain": octets(docker_df()["Images"]["Reclaimable"]), "au_plus": True}


def f_images() -> None:
    # Une image n'est « inutile » que si chaque service a son conteneur : sinon on effacerait celle dont il a besoin.
    voulus = set(lancer("docker", "compose", "config", "--services").split())
    if manque := voulus - set(conteneurs()):
        raise Refus(f"{', '.join(sorted(manque))} n'a pas de conteneur : son image pourrait encore servir")
    lancer("docker", "image", "prune", "-af", duree=900)


def m_cache() -> dict:
    # Seulement ce qui partira vraiment : pas utilisé, pas partagé avec une image, et pas touché depuis CACHE_AGE.
    limite = datetime.now().timestamp() - int(CACHE_AGE[:-1]) * 3600
    gain = 0
    for c in json.loads(lancer("docker", "system", "df", "-v", "--format", "{{json .BuildCache}}")) or []:
        if c["InUse"] == "true" or c["Shared"] == "true":
            continue
        quand = datetime.strptime(re.sub(r"\.\d+", "", c["LastUsedAt"] or c["CreatedAt"])[:25], "%Y-%m-%d %H:%M:%S %z")
        if quand.timestamp() < limite:
            gain += octets(c["Size"])
    return {"gain": gain, "au_plus": True}


def f_cache() -> None:
    lancer("docker", "builder", "prune", "-f", "--filter", f"until={CACHE_AGE}", duree=900)


def m_systeme() -> dict:
    return {"gain": poids(APT) + max(0, poids(SYSTEME) - SYSTEME_GARDE)}


def f_systeme() -> None:
    if shutil.which("apt-get"):
        lancer("apt-get", "clean")
    if shutil.which("journalctl"):
        lancer("journalctl", f"--vacuum-size={SYSTEME_GARDE // Mo}M", duree=300)


def m_base() -> dict:
    s = lancer("./maj/nettoyer-base.sh", "--verifier", duree=180)
    d = {k: int(v) for k, v in re.findall(r"(\w+)=(\d+)", s)}
    return {"gain": d["gain"], "besoin": d["besoin"], "taille": d["taille"]}


def f_base() -> None:
    try:
        lancer("./maj/nettoyer-base.sh", duree=60 * 60)
    except RuntimeError as exc:
        if getattr(exc, "code", 0) == 3:
            raise Refus("pas assez de place libre pour le faire sans danger") from exc
        if getattr(exc, "code", 0) == 4:
            raise Refus("un ménage de la base tourne déjà") from exc
        raise


# Pas de « vider les journaux des conteneurs » ici, exprès : vidé à la main, un journal sans limite bloque ensuite
# « docker logs » (essayé le 22/12/2026). La limite de 3 × 10 Mo de compose.yml suffit : la mise à jour qui l'a posée
# a refait les conteneurs, et leurs anciens journaux sont partis avec.
# Dans l'ordre : ce qui libère sans avoir besoin de place d'abord, la base (qui en demande) en dernier.
ACTIONS = {
    "images": (m_images, f_images, 100 * Mo),
    "cache": (m_cache, f_cache, 200 * Mo),
    "systeme": (m_systeme, f_systeme, 100 * Mo),
    "base": (m_base, f_base, 200 * Mo),
}


# ------------------------------------------------------------------ regarder
def regarder(ident: str) -> dict:
    d = disque()
    actions, base = [], 0
    for nom, (mesurer, _, seuil) in ACTIONS.items():
        try:
            m = mesurer()
            base = m.pop("taille", base)
            actions.append({"id": nom, "utile": m["gain"] >= seuil, **m})
        except Exception as exc:  # noqa: BLE001 — une mesure ratée : l'action n'est pas proposée, le reste oui
            print(f"{nom} : mesure impossible ({exc})", file=sys.stderr)
            actions.append({"id": nom, "utile": False, "gain": 0, "erreur": str(exc)[:200]})
    # La base a besoin de place pour travailler : sinon elle n'est pas proposée, il faut d'abord faire le reste.
    for a in actions:
        if a.get("besoin"):
            a["bloque"] = a["utile"] and d["libre"] < a["besoin"]

    postes = []
    def poste(nom, f):
        try:
            postes.append({"id": nom, "taille": int(f())})
        except Exception as exc:  # noqa: BLE001
            print(f"{nom} : taille inconnue ({exc})", file=sys.stderr)
    poste("images", lambda: octets(docker_df()["Images"]["Size"]))
    poste("cache", lambda: octets(docker_df()["Build Cache"]["Size"]))
    poste("journaux", lambda: sum(t for _, t in journaux()))
    poste("base", lambda: base)
    poste("sauvegardes", lambda: poids(ICI / "data/sauvegardes") + poids(AGENT / "sauvegardes"))
    poste("hub", lambda: poids(ICI / "data/hub"))
    poste("systeme", lambda: poids(APT) + poids(SYSTEME))
    postes = sorted((p for p in postes if p["taille"] > 0), key=lambda p: -p["taille"])
    reste = d["utilise"] - sum(p["taille"] for p in postes)
    if reste > 0:
        postes.append({"id": "reste", "taille": reste})
    return {"id": ident, "quand": maintenant(), "disque": d, "postes": postes, "actions": actions}


# ------------------------------------------------------------------ réparer
def attendre_sante(avant: list[str]) -> list[str]:
    """Les problèmes APPARUS depuis le début. On laisse aux conteneurs le temps de se remettre."""
    fin = time.monotonic() + ATTENTE_SANTE
    while True:
        try:
            neufs = [p for p in problemes() if p not in avant]
        except Exception as exc:  # noqa: BLE001
            neufs = [f"Docker ne répond pas ({exc})"]
        if not neufs or time.monotonic() > fin:
            return neufs
        time.sleep(3)


def reparer(ident: str, demandees: list) -> None:
    choix = [a for a in ACTIONS if a in demandees]        # liste fermée, dans notre ordre
    etat = {"id": ident, "etat": "en_cours", "debut": maintenant(), "battement": time.time(),
            "avant": disque(), "etapes": [{"id": a, "etat": "attente"} for a in choix]}
    verrou_etat = threading.Lock()
    fini = threading.Event()

    def noter(**plus) -> None:
        with verrou_etat:
            etat.update(plus, battement=time.time())
            ecrire("etat.json", etat)

    def pouls() -> None:            # le hub voit ainsi que le ménage tourne vraiment
        while not fini.wait(10):
            noter()

    noter()
    battre = threading.Thread(target=pouls, daemon=True)
    battre.start()

    def terminer(**plus) -> None:
        fini.set()
        battre.join()
        noter(fin=maintenant(), apres=disque(), **plus)

    def coupe(*_a) -> None:
        raise SystemExit("coupé")
    signal.signal(signal.SIGTERM, coupe)

    try:
        with open(VERROU, "w") as v:
            try:
                fcntl.flock(v, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except OSError:
                terminer(etat="refuse", message="Une mise à jour est en cours : rien n'a été touché. Réessaie après.")
                return
            avant = problemes()
            for e in etat["etapes"]:
                libre = disque()["libre"]
                e["etat"] = "en_cours"
                noter()
                try:
                    ACTIONS[e["id"]][1]()
                    e.update(etat="fait", gain=max(0, disque()["libre"] - libre))
                except Refus as exc:
                    e.update(etat="refuse", message=str(exc))
                except Exception as exc:  # noqa: BLE001
                    e.update(etat="rate", message=str(exc)[:300])
                noter()
                if soucis := attendre_sante(avant):
                    # Quelque chose ne va plus : on n'enchaîne pas.
                    terminer(etat="echec", problemes=soucis, message="Arrêté : " + " ; ".join(soucis) + ".")
                    return
            terminer(etat="fini", problemes=avant)
    except BaseException as exc:
        if not fini.is_set():
            for e in etat["etapes"]:
                if e["etat"] == "en_cours":
                    e.update(etat="rate", message="coupé en route")
            terminer(etat="echec", message=f"Le ménage s'est arrêté : {exc}")
        raise


def principal() -> int:
    d = prendre_demande()
    if d is None:
        return 0
    ident = re.sub(r"[^\w-]", "", str(d.get("id", "")))[:64]
    if d.get("quoi") == "reparer" and isinstance(d.get("actions"), list):
        reparer(ident, d["actions"])
    ecrire("apercu.json", regarder(ident))
    return 0


if __name__ == "__main__":
    sys.exit(principal())
