"""Lanceur MultiOutils H1/H2/H4 : le logiciel PC dans le panel (genre « logiciel »), sans vrai agent."""

from __future__ import annotations

import json
import re

import pytest

X = {"X-Hub": "1"}
DOSSIER = r"%LOCALAPPDATA%\Programs\MultiOutils\resources"


def creer(client, adm, **plus):
    corps = {"genre": "logiciel", "nom": "MultiOutils (logiciel)", "dossier_pc": DOSSIER, **plus}
    return client.post("/api/panel/nouveau", json=corps, headers={**adm, **X})


def jeton_de(commande: str) -> str:
    assert "/agent/installer.ps1" in commande and "irm " in commande
    return re.search(r"-Jeton (\S+)", commande).group(1)


def bat(client, jeton, **corps):
    return client.post("/api/agent/v1/battement", json={"agent": "1.3.0", **corps},
                       headers={"Authorization": f"Bearer {jeton}"})


@pytest.fixture()
def logiciel(client, adm):
    r = creer(client, adm)
    d = r.get_json()
    assert r.status_code == 200, d
    return d["id"], jeton_de(d["commande"]), d


def test_creer_un_logiciel(client, adm, logiciel):
    sid, jeton, d = logiciel
    assert d["genre"] == "logiciel" and d["lien"] == ""
    assert f"-Dossier '{DOSSIER}'" in d["commande"]
    pj = json.loads(d["passerelle_json"])
    assert pj["genre"] == "logiciel"
    # Un seul PC pour l'instant : un second logiciel est refusé.
    assert creer(client, adm, nom="Autre").status_code == 409


def test_dossier_windows_refuse_si_dangereux(client, adm):
    for mauvais in ("/opt/x", r"C:\a'b", r"C:\a;b", r"C:\x$y", "C:"):
        assert creer(client, adm, dossier_pc=mauvais).status_code == 422, mauvais


def test_pas_sur_l_accueil_ni_dans_mes_sites(client, adm, logiciel):
    accueil = client.get("/", headers=adm).get_data(as_text=True)
    assert "MultiOutils (logiciel)" not in accueil
    sites = client.get("/api/lanceur/sites", headers=adm).get_json()["sites"]
    assert all(s["nom"] != "MultiOutils (logiciel)" for s in sites)


def test_config_apparence_et_aucune_cle(client, adm, logiciel):
    sid, jeton, _ = logiciel
    client.put("/api/apparence", json={"accent": "rose", "theme": "sombre", "t": 1}, headers={**adm, **X})
    c = client.get("/api/agent/v1/config", headers={"Authorization": f"Bearer {jeton}"}).get_json()
    assert c["genre"] == "logiciel" and c["cles"] == []
    assert c["apparence"] and c["apparence"]["accent"] == "rose"


def test_battement_nouveautes_et_erreurs(app, client, adm, logiciel):
    sid, jeton, _ = logiciel
    r = bat(client, jeton, etat={"genre": "logiciel", "version": "0.7.0"},
            nouveautes=[{"version": "0.7.0", "date": "2026-12-15", "titre": "Lanceur", "points": ["Tous les sites"]}],
            erreurs=[{"t": 1797364800.0, "message": "Boum", "detail": "pile", "chemin": "fenetre", "version": "0.7.0"}])
    assert r.status_code == 200, r.get_json()
    from hub.db import get_db
    with app.app_context():
        db = get_db()
        assert db.execute("SELECT version FROM nouveautes WHERE site_id = ?", (sid,)).fetchone()[0] == "0.7.0"
        assert db.execute("SELECT message FROM erreurs WHERE site_id = ?", (sid,)).fetchone()[0] == "Boum"
    page = client.get(f"/panel/sites/{sid}", headers=adm).get_data(as_text=True)
    assert "Allumé" in page and "Quoi de neuf" in page
    assert "Sauvegardes" not in page and "Proxmox" not in page and "Disponibilité" not in page


def test_eteint_n_est_pas_une_panne(app, client, adm, logiciel):
    sid, jeton, _ = logiciel
    bat(client, jeton, etat={"genre": "logiciel", "version": "0.7.0"})
    from hub.db import get_db
    from hub.modules import agents
    with app.app_context():
        db = get_db()
        db.execute("UPDATE agents SET vu_le = datetime('now', '-5 minutes')")
        db.commit()
        agents.veiller()
        assert db.execute("SELECT connecte FROM agents").fetchone()[0] == 0
        assert db.execute("SELECT COUNT(*) FROM alertes").fetchone()[0] == 0
    cartes = client.get("/panel", headers=adm).get_data(as_text=True)
    assert "Éteint depuis" in cartes and "Logiciel sur le PC" in cartes


def test_mettre_a_jour_demande_au_logiciel(app, client, adm, logiciel):
    sid, jeton, _ = logiciel
    bat(client, jeton, etat={"genre": "logiciel", "version": "0.7.0"})
    oid = client.post(f"/api/panel/sites/{sid}/ordres", json={"action": "mettre_a_jour"},
                      headers={**adm, **X}).get_json()["ordre"]
    bat(client, jeton, resultats=[{"ordre": oid, "etat": "fini", "resultat": {"demande": True}}])
    from hub.db import get_db
    with app.app_context():
        db = get_db()
        assert db.execute("SELECT COUNT(*) FROM alertes").fetchone()[0] == 0
        assert db.execute("SELECT etat FROM ordres WHERE id = ?", (oid,)).fetchone()[0] == "fini"


def test_regenerer_rend_une_ligne_powershell(client, adm, logiciel):
    sid, jeton, _ = logiciel
    r = client.post(f"/api/panel/sites/{sid}/agent/regenerer", headers={**adm, **X})
    d = r.get_json()
    assert r.status_code == 200 and d["genre"] == "logiciel"
    assert jeton_de(d["commande"]) != jeton
    # Rebrancher après révocation : dossier Windows demandé.
    assert client.post(f"/api/panel/sites/{sid}/agent/revoquer", headers={**adm, **X}).status_code == 200
    assert client.post(f"/api/panel/sites/{sid}/agent", json={"dossier": "/opt/x"}, headers={**adm, **X}).status_code == 422
    r = client.post(f"/api/panel/sites/{sid}/agent", json={"dossier": DOSSIER}, headers={**adm, **X})
    assert r.status_code == 200 and "installer.ps1" in r.get_json()["commande"]


def test_fichiers_windows_publics(client, tmp_path, monkeypatch):
    r = client.get("/agent/installer.ps1")
    assert r.status_code == 200
    texte = r.get_data(as_text=True)
    assert "SHA256SUMS" in texte and "{{" not in texte and "https://super-nono.cc" in texte
    d = tmp_path / "agent"
    d.mkdir()
    (d / "passerelle-agent-windows-amd64.exe").write_bytes(b"MZ")
    monkeypatch.setenv("AGENT_DIR", str(d))
    assert client.get("/agent/passerelle-agent-windows-amd64.exe").data == b"MZ"
    from hub.sites import SKIP_HUB
    assert re.search(SKIP_HUB, "/agent/installer.ps1") or "installer\\.ps1" in SKIP_HUB


def test_pages_regroupees(client, adm, logiciel):
    sid, jeton, _ = logiciel
    bat(client, jeton, etat={"genre": "logiciel", "version": "0.7.0"},
        nouveautes=[{"version": "0.7.0", "date": "2026-12-15", "titre": "Le lanceur", "points": ["Tous les sites"]}],
        erreurs=[{"t": 1797364800.0, "message": "Le Stream Deck ne répond pas", "version": "0.7.0"}])
    maj = client.get("/panel/mises-a-jour", headers=adm).get_data(as_text=True)
    assert "MultiOutils (logiciel)" in maj and "Logiciel sur le PC" in maj and "version 0.7.0" in maj
    assert "Le lanceur" in client.get("/panel/nouveautes", headers=adm).get_data(as_text=True)
    assert "Stream Deck" in client.get("/panel/erreurs", headers=adm).get_data(as_text=True)
