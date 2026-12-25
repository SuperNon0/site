"""Les réglages (/etc/passerelle-consoles/config.json, écrit par l'installeur) et l'état gardé sur le disque
(clés d'accès, codes de secours, code d'inscription : /var/lib/passerelle-consoles/etat.json)."""

from __future__ import annotations

import hashlib
import hmac
import json
import os
import secrets
import time
from dataclasses import dataclass, field
from pathlib import Path

CONFIG = Path(os.environ.get("CONSOLES_CONFIG", "/etc/passerelle-consoles/config.json"))
ETAT = Path(os.environ.get("CONSOLES_ETAT", "/var/lib/passerelle-consoles/etat.json"))
NB_SECOURS = 8
DUREE_CODE_S = 3600
# Sans 0/O, 1/I/L : les codes se recopient à la main.
ALPHABET = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"


@dataclass(frozen=True)
class Reglages:
    hote: str                 # consoles.super-nono.cc
    hub: str                  # https://super-nono.cc
    cle: str                  # la clé d'en-tête propre à ce site (X-Passerelle-Cle)
    jeton: str                # pour prévenir le hub (alerte BotPanel)
    personnes: tuple[str, ...]  # les e-mails autorisés, et personne d'autre
    ssh_adresse: str          # le nœud Proxmox : 192.168.0.10
    ssh_cle_hote: str         # sa clé publique (« ssh-ed25519 AAAA… »), notée à l'installation
    ssh_port: int = 22
    ssh_cle: str = "/etc/passerelle-consoles/cle_ssh"   # la clé privée du service
    passerelle_ip: str = ""   # seule cette machine peut parler au service ("" = pas de contrôle)
    port: int = 8200
    inactivite_s: int = 600
    origines_essai: tuple[str, ...] = field(default=())

    @property
    def origine(self) -> str:
        return f"https://{self.hote}"

    @property
    def origines(self) -> list[str]:
        return [self.origine, *self.origines_essai]


def lire(chemin: Path = CONFIG) -> Reglages:
    d = json.loads(chemin.read_text(encoding="utf-8"))
    d["personnes"] = tuple(p.strip().lower() for p in d["personnes"] if p.strip())
    r = Reglages(**{k: v for k, v in d.items() if k in Reglages.__dataclass_fields__ and k != "origines_essai"})
    for champ in ("hote", "hub", "cle", "jeton", "personnes", "ssh_adresse", "ssh_cle_hote"):
        if not getattr(r, champ):
            raise ValueError(f"réglage manquant : {champ}")
    if len(r.cle) < 32:
        raise ValueError("clé d'en-tête trop courte")
    return r


def nouveau_code(groupes: int = 4) -> str:
    """« ABCD-EFGH-JKMN-PQRS » : presque 80 bits, impossible à deviner."""
    return "-".join("".join(secrets.choice(ALPHABET) for _ in range(4)) for _ in range(groupes))


def empreinte(code: str) -> str:
    """Les codes sont tirés au hasard (80 bits) : une simple empreinte suffit, jamais le code en clair."""
    net = "".join(c for c in str(code).upper() if c.isalnum())
    return hashlib.sha256(net.encode()).hexdigest()


class Etat:
    """Un seul fichier JSON, relu à chaque usage (la commande « code » l'écrit depuis un autre processus)."""

    def __init__(self, chemin: Path = ETAT):
        self.chemin = chemin

    def lire(self) -> dict:
        try:
            d = json.loads(self.chemin.read_text(encoding="utf-8"))
        except FileNotFoundError:
            d = {}
        # Un fichier abîmé lève une erreur : on ne repart jamais de zéro tout seul (ce serait rouvrir l'inscription).
        return {"cles": [], "secours": [], "inscription": None, "personne": "", **d}

    def ecrire(self, d: dict) -> None:
        self.chemin.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.chemin.with_suffix(".tmp")
        tmp.unlink(missing_ok=True)
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(d, f, ensure_ascii=False, indent=1)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, self.chemin)

    # ------------------------------------------------------------- codes
    def code_inscription(self) -> str:
        """Un code à usage unique, valable une heure, pour ajouter une clé d'accès."""
        code = nouveau_code()
        d = self.lire()
        d["inscription"] = {"empreinte": empreinte(code), "fin": int(time.time()) + DUREE_CODE_S}
        self.ecrire(d)
        return code

    def nouveaux_secours(self) -> list[str]:
        codes = [nouveau_code() for _ in range(NB_SECOURS)]
        d = self.lire()
        d["secours"] = [empreinte(c) for c in codes]
        self.ecrire(d)
        return codes

    def consommer(self, code: str) -> str:
        """« inscription », « secours », ou "" si le code est faux. Un code ne sert qu'une fois."""
        e, d = empreinte(code), self.lire()
        i = d["inscription"]
        if i and hmac.compare_digest(i["empreinte"], e):
            d["inscription"] = None
            self.ecrire(d)
            return "inscription" if i["fin"] > time.time() else ""
        for s in d["secours"]:
            if hmac.compare_digest(s, e):
                d["secours"].remove(s)
                self.ecrire(d)
                return "secours"
        return ""
