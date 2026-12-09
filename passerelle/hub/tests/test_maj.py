"""Mise à jour du hub (Paramètres → Mise à jour) : un verrou ne reste jamais coincé."""

from __future__ import annotations

import json
import os
import time
from types import SimpleNamespace

from hub.modules.maj import service as M


def _cfg(tmp_path):
    d = tmp_path / "maj"
    d.mkdir(exist_ok=True)
    (d / "service").write_text("service")
    return SimpleNamespace(DATA_DIR=str(tmp_path)), d


def _vieillir(p, secondes):
    t = time.time() - secondes
    os.utime(p, (t, t))


def test_demande_fraiche_en_attente(tmp_path):
    cfg, d = _cfg(tmp_path)
    M.demander(cfg, "maj")
    assert M.etat(cfg)["maj"]["etat"] == "en_attente"


def test_demande_jamais_prise_ne_bloque_plus(tmp_path):
    cfg, d = _cfg(tmp_path)
    M.demander(cfg, "maj")
    _vieillir(d / "demande-maj", 10 * 60)
    e = M.etat(cfg)["maj"]
    assert e["etat"] == "echec" and e["bloquee"] and "systemctl" in e["message"]
    M.demander(cfg, "maj")                       # relancer remplace la vieille demande
    assert M.etat(cfg)["maj"]["etat"] == "en_attente"


def test_en_cours_vivant(tmp_path):
    cfg, d = _cfg(tmp_path)
    from datetime import datetime, timezone
    (d / "etat.json").write_text(json.dumps({"etat": "en_cours", "debut": datetime.now(timezone.utc).isoformat()}))
    (d / "vivant").write_text("")
    assert M.etat(cfg)["maj"]["etat"] == "en_cours"
    _vieillir(d / "vivant", 5 * 60)              # service coupé : plus de pouls
    e = M.etat(cfg)["maj"]
    assert e["etat"] == "echec" and "coupée" in e["message"]


def test_ancien_service_sans_pouls(tmp_path):
    cfg, d = _cfg(tmp_path)
    from datetime import datetime, timedelta, timezone
    debut = (datetime.now(timezone.utc) - timedelta(minutes=10)).isoformat()
    (d / "etat.json").write_text(json.dumps({"etat": "en_cours", "debut": debut}))
    assert M.etat(cfg)["maj"]["etat"] == "en_cours"   # pas de « vivant » : règle des 50 minutes


def test_reappliquer_authentik(client, adm, membre, monkeypatch):
    """Paramètres → Avancé → « Réappliquer » : toute la configuration d'Authentik, réservé aux admins."""
    from hub import reglages_hub as R
    appels = []
    monkeypatch.setattr(R, "reconfigurer_authentik", lambda app, qui, tout=False: appels.append((qui, tout)))
    assert client.post("/api/reglages/authentik", headers={**membre, "X-Hub": "1"}).status_code == 403
    r = client.post("/api/reglages/authentik", headers={**adm, "X-Hub": "1"})
    assert r.status_code == 200 and r.get_json()["ok"] and appels and appels[0][1] is True
