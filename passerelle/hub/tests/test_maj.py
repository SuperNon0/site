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


def test_passerelle_par_son_agent(app, client, adm):
    """Avec l'agent branché sur la Passerelle (site 0), Paramètres → Mise à jour passe par lui : un seul chemin."""
    from hub.db import get_db
    from hub.modules import agents
    with app.app_context():
        agents.brancher(0, "/opt/site")
        get_db().execute("UPDATE agents SET connecte = 1, etat = ?, maj_dispo = ?, maj_cherchee_le = datetime('now') "
                         "WHERE site_id = 0", (json.dumps({"version": "1.2", "commit": "abcdef123", "precedente": True}),
                                               json.dumps({"nombre": 2, "commits": ["Un", "Deux"]})))
        get_db().commit()
    h = {**adm, "X-Hub": "1"}
    e = client.get("/api/maj", headers=h).get_json()
    assert e["mode"] == "agent" and e["dispo"]["nombre"] == 2 and e["version"]["id"] == "1.2" and e["precedente"]
    assert client.post("/api/maj/lancer", headers=h).get_json()["ok"]
    assert client.get("/api/maj", headers=h).get_json()["maj"]["etat"] == "en_attente"
    assert client.post("/api/maj/lancer", headers=h).status_code == 409          # pas deux à la fois
    assert client.post("/api/maj/verifier", headers=h).get_json()["ok"]
    with app.app_context():
        actions = [r["action"] for r in get_db().execute("SELECT action FROM ordres WHERE site_id = 0")]
    assert actions == ["mettre_a_jour", "chercher_maj"]
