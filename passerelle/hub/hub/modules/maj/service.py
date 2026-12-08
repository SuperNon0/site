"""Mise à jour depuis le hub (Réglages → Mise à jour).

Le hub ne pilote pas Docker : il dépose une demande dans DATA_DIR/maj/ (data/hub/maj/ dans le LXC).
Le service systemd « passerelle-maj » (maj/agent.sh, installé par installer.sh et mettre-a-jour.sh)
la voit, travaille en root dans le LXC et écrit en retour :
  service       présent si le service est installé
  version.json  la version en place (id, date, titre)
  dispo.json    ce qu'il y a de nouveau sur GitHub (etat, nombre, nouveautes, verifie_le)
  etat.json     la dernière mise à jour (en_cours | fini | echec, debut, fin)
  journal.txt   la sortie de mettre-a-jour.sh
"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path


def dossier(cfg) -> Path:
    return Path(cfg.DATA_DIR) / "maj"


def _json(p: Path) -> dict:
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def _age_secondes(iso: str) -> float:
    try:
        d = datetime.fromisoformat(iso)
    except (TypeError, ValueError):
        return 1e9
    if d.tzinfo is None:
        d = d.replace(tzinfo=timezone.utc)
    return (datetime.now(timezone.utc) - d).total_seconds()


def etat(cfg) -> dict:
    d = dossier(cfg)
    dernier = _json(d / "etat.json")
    statut = dernier.get("etat", "")
    if (d / "demande-maj").exists():
        statut = "en_attente"
    elif statut == "en_cours" and _age_secondes(dernier.get("debut", "")) > 50 * 60:
        statut = "echec"  # le service a été coupé en route
    elif statut in ("fini", "echec") and _age_secondes(dernier.get("fin", "")) > 30 * 60:
        statut = ""        # vieux résultat : on n'en parle plus
    journal = ""
    if statut in ("en_cours", "echec"):
        try:
            lignes = (d / "journal.txt").read_text(encoding="utf-8", errors="replace").splitlines()
            journal = "\n".join(lignes[-25:])
        except OSError:
            pass
    return {
        "service": (d / "service").exists(),
        "version": _json(d / "version.json"),
        "dispo": _json(d / "dispo.json"),
        "verification_demandee": (d / "demande-verif").exists(),
        "maj": {**dernier, "etat": statut},
        "journal": journal,
    }


def demander(cfg, quoi: str) -> None:
    """quoi = « maj » ou « verif » : dépose le fichier que le service attend."""
    d = dossier(cfg)
    d.mkdir(parents=True, exist_ok=True)
    (d / f"demande-{quoi}").write_text(datetime.now(timezone.utc).isoformat(), encoding="utf-8")
