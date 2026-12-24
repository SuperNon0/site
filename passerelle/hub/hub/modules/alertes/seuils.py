"""« Mes alertes » : à partir de quand Noë est prévenu (choisi par lui le 24/12/2026).

Les choix vivent dans la table « reglages » (ALERTE_*). Sans choix, tout se passe comme avant : une panne est annoncée
au 2e relevé raté, un disque à moins de 20 % de place libre, et rien n'est retenu la nuit."""

from __future__ import annotations

from datetime import datetime
from zoneinfo import ZoneInfo
import os

from ...outils import ecrire_reglage, reglage

# clé → valeurs permises (la première qui est dans DEFAUT est celle d'avant)
CHOIX: dict[str, tuple[str, ...]] = {
    "panne": ("2", "5", "10", "15", "30"),          # minutes de panne avant l'alerte
    "disque": ("5", "10", "15", "20", "30"),        # moins de … % de place libre
    "lent": ("non", "3", "5"),                      # … fois plus lent que d'habitude
    "nuit": ("non", "oui"),
    "nuit_de": tuple(str(h) for h in range(24)),
    "nuit_a": tuple(str(h) for h in range(24)),
}
DEFAUT = {"panne": "2", "disque": "20", "lent": "3", "nuit": "non", "nuit_de": "22", "nuit_a": "8"}

# Ce qui réveille toujours : un site coupé (et son retour), un disque en danger, quelqu'un qui attend une réponse, une console ouverte.
GRAVES = ("site_en_panne", "site_retabli", "passerelle_en_panne", "disque_urgence", "demande_acces", "console_ouverte")


def lire() -> dict[str, str]:
    r = {}
    for cle, permis in CHOIX.items():
        v = reglage(f"ALERTE_{cle.upper()}")
        r[cle] = v if v in permis else DEFAUT[cle]
    return r


def ecrire(d: dict) -> str:
    """Garde les réglages donnés. Rend "" si tout est bon, sinon le message d'erreur (rien n'est alors gardé)."""
    neufs = {k: str(d[k]) for k in CHOIX if k in d}
    if not neufs or any(v not in CHOIX[k] for k, v in neufs.items()):
        return "Réglage inconnu."
    apres = {**lire(), **neufs}
    if apres["nuit"] == "oui" and apres["nuit_de"] == apres["nuit_a"]:
        return "Le début et la fin de la nuit doivent être différents."
    for k, v in neufs.items():
        ecrire_reglage(f"ALERTE_{k.upper()}", v)
    return ""


def silence(type_: str, maintenant: datetime | None = None) -> bool:
    """Cette alerte attend-elle le matin ? (heure de Paris ; la nuit peut passer minuit)"""
    if type_ in GRAVES:
        return False
    r = lire()
    if r["nuit"] != "oui":
        return False
    h = (maintenant or datetime.now(ZoneInfo(os.environ.get("TZ") or "Europe/Paris"))).hour
    de, a = int(r["nuit_de"]), int(r["nuit_a"])
    return de <= h < a if de < a else (h >= de or h < a)
