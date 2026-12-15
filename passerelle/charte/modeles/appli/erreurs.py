"""Erreurs récentes du site (charte, point A8). Le MÊME fichier sur tous les sites.

Les 50 derniers avertissements et erreurs restent en mémoire : Claude les lit avec
l'outil « site » (action journal), Paramètres → Journal les montre, et /statut
compte les erreurs de la dernière heure (le hub prévient Noë si ça s'emballe).
Rien n'est écrit sur le disque, aucune donnée personnelle n'est gardée en plus.
"""

from __future__ import annotations

import logging
import time
from collections import deque

RECENTES: deque[dict] = deque(maxlen=50)


class _Memoire(logging.Handler):
    def emit(self, r: logging.LogRecord) -> None:
        try:
            texte = r.getMessage()
        except Exception:  # noqa: BLE001
            texte = str(r.msg)
        if r.exc_info and r.exc_info[0]:
            texte += f" ({r.exc_info[0].__name__}: {r.exc_info[1]})"
        RECENTES.append({"t": r.created, "quand": time.strftime("%d/%m %H:%M:%S", time.localtime(r.created)),
                         "niveau": "erreur" if r.levelno >= logging.ERROR else "attention",
                         "ou": r.name, "texte": texte[:500]})


def brancher(app) -> None:
    h = _Memoire(level=logging.WARNING)
    if not any(isinstance(x, _Memoire) for x in logging.getLogger().handlers):
        logging.getLogger().addHandler(h)   # app.logger remonte jusque-là


def dernieres(n: int = 50) -> list[dict]:
    return [{k: v for k, v in e.items() if k != "t"} for e in list(RECENTES)[-n:]][::-1]


def nombre_derniere_heure() -> int:
    limite = time.time() - 3600
    return sum(1 for e in RECENTES if e["niveau"] == "erreur" and e["t"] > limite)
