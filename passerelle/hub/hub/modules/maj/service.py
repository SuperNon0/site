"""Mise à jour depuis le hub (Paramètres → Mise à jour).

Le hub ne pilote pas Docker : il dépose une demande dans DATA_DIR/maj/ (data/hub/maj/ dans le LXC).
Le service systemd « passerelle-maj » (maj/agent.sh, installé par installer.sh et mettre-a-jour.sh)
la voit, travaille en root dans le LXC et écrit en retour :
  service       présent si le service est installé
  version.json  la version en place (id, date, titre)
  dispo.json    ce qu'il y a de nouveau sur GitHub (etat, nombre, nouveautes, verifie_le)
  etat.json     la dernière mise à jour (en_cours | fini | echec, debut, fin)
  journal.txt   la sortie de mettre-a-jour.sh
  vivant        touché toutes les 20 s tant qu'une mise à jour tourne

Un verrou ne reste jamais coincé : une demande que le service ne prend pas (3 min) ou une mise à
jour dont « vivant » n'est plus touché (2 min) comptent comme un échec, et on peut relancer.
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


DEMANDE_MAX_S = 3 * 60    # demande jamais prise par le service
MUET_MAX_S = 2 * 60       # « vivant » plus touché : le service a été coupé
DEBLOQUER = ("systemctl reset-failed passerelle-maj.path passerelle-maj.service; "
             "systemctl restart passerelle-maj.path")


def _age_fichier(p: Path) -> float:
    try:
        return datetime.now(timezone.utc).timestamp() - p.stat().st_mtime
    except OSError:
        return 1e9


def etat(cfg) -> dict:
    d = dossier(cfg)
    dernier = _json(d / "etat.json")
    statut = dernier.get("etat", "")
    demande = d / "demande-maj"
    if demande.exists():
        if _age_fichier(demande) > DEMANDE_MAX_S:
            statut = "echec"
            dernier = {**dernier, "fin": dernier.get("fin", ""), "bloquee": True,
                       "message": "Le service de mise à jour n'a pas pris la demande. Relance ; si ça recommence, "
                                  "lance dans le conteneur de la passerelle : " + DEBLOQUER}
        else:
            statut = "en_attente"
    elif statut == "en_cours":
        vivant = d / "vivant"
        coupee = (_age_fichier(vivant) > MUET_MAX_S if vivant.exists()
                  else _age_secondes(dernier.get("debut", "")) > 50 * 60)   # ancien service sans « vivant »
        if coupee:
            statut = "echec"
            dernier = {**dernier, "message": "La mise à jour a été coupée en route. Tu peux la relancer."}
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
    (d / f"demande-{quoi}").unlink(missing_ok=True)   # une vieille demande coincée : on la remplace
    (d / f"demande-{quoi}").write_text(datetime.now(timezone.utc).isoformat(), encoding="utf-8")
