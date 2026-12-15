"""Mise à jour du site (Paramètres → Mise à jour). Le MÊME fichier sur tous les sites.

Le site ne se met pas à jour lui-même : il dépose une demande dans DATA_DIR/maj/.
Le service systemd « <site>-maj » (maj/agent.sh, installé par deploy/installer.sh)
la voit, travaille en root dans le LXC et écrit en retour :
  service       présent si le service est installé
  version.json  la version en place (id, date, titre)
  dispo.json    ce qu'il y a de nouveau sur GitHub (etat, nombre, nouveautes, verifie_le)
  etat.json     la dernière mise à jour (en_cours | fini | echec, debut, fin)
  journal.txt   la sortie de mettre-a-jour.sh
  precedente    la version d'avant la dernière mise à jour (pour « Revenir »)
  annulee.json  posé si la nouvelle version ne démarrait pas et que l'agent est revenu
                tout seul à l'ancienne (charte, point A3) : le site prévient Noë par BotPanel.
Demandes : demande-verif, demande-maj, demande-retour (revenir à la version précédente).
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
    elif statut in ("fini", "echec", "annulee", "revenu") and _age_secondes(dernier.get("fin", "")) > 30 * 60:
        statut = ""        # vieux résultat : on n'en parle plus
    journal = ""
    if statut in ("en_cours", "echec", "annulee"):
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
        "precedente": _texte(d / "precedente"),
    }


def _texte(p: Path) -> str:
    try:
        return p.read_text(encoding="utf-8").strip()[:12]
    except OSError:
        return ""


def prevenir_si_annulee(cfg) -> None:
    """Au démarrage : si l'agent a dû revenir à l'ancienne version, prévenir Noë une fois."""
    p = dossier(cfg) / "annulee.json"
    if not p.exists():
        return
    info = _json(p)
    from .notifications import notifier
    ok, _m = notifier("site_maj_annulee", site=cfg.NOM_SITE, version=info.get("essayee", "?"),
                      revenu_a=info.get("revenu_a", "?"))
    if ok or not cfg.BOTPANEL_URL:
        p.unlink(missing_ok=True)


def demander(cfg, quoi: str) -> None:
    """quoi = « maj », « verif » ou « retour » : dépose le fichier que le service attend."""
    d = dossier(cfg)
    d.mkdir(parents=True, exist_ok=True)
    (d / f"demande-{quoi}").write_text(datetime.now(timezone.utc).isoformat(), encoding="utf-8")
