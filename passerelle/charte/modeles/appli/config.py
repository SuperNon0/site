"""Réglages lus au démarrage dans l'environnement (.env).

Seuls les secrets, les adresses et les dossiers restent ici. Tout le reste se
change dans Paramètres (table « reglages », qui passe avant le .env).
"""

from __future__ import annotations

import os


def _s(nom: str, defaut: str = "") -> str:
    return (os.environ.get(nom) or defaut).strip()


class Config:
    def __init__(self) -> None:
        # Nom affiché (modifiable dans Paramètres → Ce site).
        self.NOM_SITE = _s("NOM_SITE", "Mon site")
        # Domaine commun : l'apparence est partagée par tous ses sous-domaines.
        self.DOMAINE = _s("DOMAINE", "super-nono.cc").lower()
        # Adresse du hub (lien « Tous mes sites », compte, apparence).
        self.HUB_URL = _s("HUB_URL", f"https://{self.DOMAINE}").rstrip("/")
        # Notifications : toujours par BotPanel, jamais Discord en direct.
        self.BOTPANEL_URL = _s("BOTPANEL_URL").rstrip("/")
        # Données : base SQLite, icônes dessinées.
        self.DATA_DIR = _s("DATA_DIR", "data")

    @property
    def lien_mon_compte(self) -> str:
        """Mot de passe, connexion Google, appareils : dans Authentik."""
        return f"https://auth.{self.DOMAINE}/if/user/"
