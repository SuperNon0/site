"""Tests du hub : un vrai hub Flask, sans Authentik ni BotPanel (appels simulés).

Les en-têtes d'Authentik sont imités avec la vraie clé X-Passerelle-Cle : on teste donc le
même chemin qu'en production (pas le mode HUB_DEV)."""

from __future__ import annotations

import os
from collections import namedtuple
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

CLE = "cle-de-test-" + "x" * 40
ADMINS = "authentik Admins"


@pytest.fixture()
def app(tmp_path, monkeypatch):
    for k in list(os.environ):
        if k.startswith(("HUB_", "BOTPANEL", "SMTP_", "GOOGLE_")):
            monkeypatch.delenv(k, raising=False)
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    monkeypatch.setenv("PASSERELLE_CLE", CLE)
    monkeypatch.setenv("HUB_SURVEILLANCE", "0")
    monkeypatch.setenv("HUB_TACHES", "0")        # pas de tâches de fond : les tests appellent les fonctions eux-mêmes
    monkeypatch.setenv("AUTHENTIK_TOKEN", "jeton-test")
    from hub import create_app
    a = create_app()
    a.config["TESTING"] = True
    from hub.modules import agents
    monkeypatch.setattr(agents, "_DEMARRE", agents._DEMARRE - 3600)   # hub « démarré depuis longtemps »
    monkeypatch.setattr(agents, "_DERNIER_PASSAGE", [0.0])
    # Le disque de la machine qui lance les tests ne doit pas déclencher l'alerte « disque presque plein ».
    monkeypatch.setattr(agents.shutil, "disk_usage", lambda _d: _Disque(100, 10, 90))
    return a


_Disque = namedtuple("_Disque", "total used free")   # comme le résultat de shutil.disk_usage


@pytest.fixture()
def client(app):
    return app.test_client()


def entetes(email="noe@exemple.fr", admin=True, cle=CLE, **plus):
    h = {"X-Authentik-Email": email, "X-Authentik-Username": email, "X-Authentik-Name": "Noe",
         "X-Authentik-Groups": ADMINS if admin else "Membres"}
    if cle is not None:
        h["X-Passerelle-Cle"] = cle
    h.update(plus)
    return h


@pytest.fixture()
def adm():
    return entetes()


@pytest.fixture()
def membre():
    return entetes("ami@exemple.fr", admin=False)


@pytest.fixture()
def faux_authentik(monkeypatch):
    """Remplace la synchro avec Authentik : rien ne part sur le réseau."""
    from hub import sites

    appels = []

    class Faux:
        def __init__(self, *a, **k):
            pass

        def creer(self, s):
            appels.append(("creer", s.sous_domaine))
            return 1, f"site-{s.sous_domaine}"

        def modifier(self, prov, slug, s):
            appels.append(("modifier", s.sous_domaine))
            return prov or 1, slug or f"site-{s.sous_domaine}"

        def supprimer(self, prov, slug):
            appels.append(("supprimer", slug))

        def etat(self):
            return {}

    vraie = sites.Synchro
    for nom, mod in list(sys.modules.items()):
        if nom.startswith("hub") and getattr(mod, "Synchro", None) is vraie:
            monkeypatch.setattr(mod, "Synchro", Faux)
    return appels
