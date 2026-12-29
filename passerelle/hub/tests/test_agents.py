"""Panel 1.4 / 1.6 : le hub et l'agent (battement, ordres, clés, révocation), sans vrai agent."""

from __future__ import annotations

import json
import re

import pytest

from conftest import CLE

X = {"X-Hub": "1"}


@pytest.fixture()
def site(app):
    from hub.db import get_db
    with app.app_context():
        db = get_db()
        cur = db.execute("INSERT INTO sites (nom, sous_domaine, cible, lien, type, ak_provider) "
                         "VALUES ('Essai', 'essai', 'http://192.168.0.50:8000', 'https://essai.super-nono.cc', 'protege', 7)")
        db.commit()
        return cur.lastrowid


@pytest.fixture()
def sans_authentik(monkeypatch):
    """Les appels à Authentik (clé du site) sont notés au lieu de partir sur le réseau."""
    from hub.modules import agents
    poses = []
    monkeypatch.setattr(agents, "_poser_cle_authentik", lambda info, cle: poses.append((info["sous_domaine"], cle)))
    monkeypatch.setattr(agents, "_remettre_cle_commune", lambda info: poses.append((info["sous_domaine"], "commune")))
    return poses


def brancher(client, adm, site_id, dossier="/opt/essai"):
    r = client.post(f"/api/panel/sites/{site_id}/agent", json={"dossier": dossier}, headers={**adm, **X})
    assert r.status_code == 200, r.get_json()
    commande = r.get_json()["commande"]
    jeton = re.search(r"--jeton (\S+)", commande).group(1)
    assert "/agent/installer.sh | bash -s --" in commande and f"--dossier {dossier}" in commande
    return jeton


def bat(client, jeton, **corps):
    return client.post("/api/agent/v1/battement", json={"agent": "1.0.0", **corps},
                       headers={"Authorization": f"Bearer {jeton}"})


def test_brancher_et_battement(client, adm, membre, site):
    assert client.post(f"/api/panel/sites/{site}/agent", json={"dossier": "/opt/x"}, headers={**membre, **X}).status_code == 403
    r = client.post(f"/api/panel/sites/{site}/agent", json={"dossier": "../etc"}, headers={**adm, **X})
    assert r.status_code == 422
    jeton = brancher(client, adm, site)
    assert len(jeton) == 43
    # Déjà branché : il faut régénérer
    assert client.post(f"/api/panel/sites/{site}/agent", json={"dossier": "/opt/essai"}, headers={**adm, **X}).status_code == 409
    # Sans jeton, ou faux jeton : refusé. L'API de l'agent n'exige pas X-Hub (c'est une machine).
    assert client.post("/api/agent/v1/battement", json={}).status_code == 401
    assert bat(client, "x" * 43).status_code == 401
    r = bat(client, jeton, etat={"version": "1.2", "modules": ["parametres"]})
    assert r.status_code == 200
    d = r.get_json()
    assert d["ordres"] == [] and d["config"] and d["branche"] == "main" and d["garder"] == 1
    c = client.get("/api/agent/v1/config", headers={"Authorization": f"Bearer {jeton}"}).get_json()
    assert c["format"] == 1 and c["site"] == "essai" and c["jeton"] == jeton and c["empreinte"] == d["config"]
    valeurs = [k["valeur"] for k in c["cles"]]
    assert len(valeurs) == 2 and CLE in valeurs        # pas encore passé : la clé commune reste valable


def test_ordres_journal_et_resultat(client, adm, site):
    jeton = brancher(client, adm, site)
    bat(client, jeton)
    r = client.post(f"/api/panel/sites/{site}/ordres", json={"action": "rm -rf"}, headers={**adm, **X})
    assert r.status_code == 422                     # hors de la liste fermée
    r = client.post(f"/api/panel/sites/{site}/ordres", json={"action": "restaurer", "params": {"id": "../x"}},
                    headers={**adm, **X})
    assert r.status_code == 422
    # Plus de sauvegarde à la main (17/12/2026 : Proxmox Backup Server s'en charge).
    assert client.post(f"/api/panel/sites/{site}/ordres", json={"action": "sauvegarder"}, headers={**adm, **X}).status_code == 422
    oid = client.post(f"/api/panel/sites/{site}/ordres", json={"action": "redemarrer"}, headers={**adm, **X}).get_json()["ordre"]
    o = bat(client, jeton).get_json()["ordres"]
    assert [x["id"] for x in o] == [oid] and o[0]["params"]["garder"] == 1
    assert bat(client, jeton).get_json()["ordres"] == []          # pas envoyé deux fois
    bat(client, jeton, resultats=[{"ordre": oid, "etat": "en_cours", "journal": "1. Arrêt"}])
    rep = bat(client, jeton, resultats=[{"ordre": oid, "etat": "fini", "journal": "2. Démarrage"},
                                  {"ordre": -5, "etat": "fini"}])      # ordre de l'agent lui-même : ignoré
    d = client.get(f"/api/panel/ordres/{oid}", headers=adm).get_json()["ordre"]
    assert d["etat"] == "fini" and d["journal"] == "1. Arrêt\n2. Démarrage"
    # Après une action lourde : relevé de l'état et liste des sauvegardes (dans la même réponse).
    suite = rep.get_json()["ordres"]
    # (la veille du hub peut glisser une recherche de mise à jour au même moment : on ne regarde pas celle-là)
    assert sorted(x["action"] for x in suite if x["action"] != "chercher_maj") == ["etat", "lister_sauvegardes"]


def test_supprimer_une_sauvegarde(client, adm, site):
    jeton = brancher(client, adm, site)
    bat(client, jeton)
    r = client.post(f"/api/panel/sites/{site}/ordres", json={"action": "supprimer_sauvegarde", "params": {"id": "../x"}},
                    headers={**adm, **X})
    assert r.status_code == 422
    ids = ["20261208-210000-manuelle", "20261209-210000-manuelle"]
    oids = [client.post(f"/api/panel/sites/{site}/ordres", json={"action": "supprimer_sauvegarde", "params": {"id": i}},
                        headers={**adm, **X}).get_json()["ordre"] for i in ids]
    assert oids[0] != oids[1]                       # deux sauvegardes différentes : deux ordres
    o = bat(client, jeton).get_json()["ordres"]
    assert sorted(x["params"]["id"] for x in o) == ids
    bat(client, jeton, resultats=[{"ordre": oids[0], "etat": "fini", "journal": "",
                                   "resultat": {"supprimee": ids[0], "sauvegardes": [{"id": ids[1], "taille": 10}]}}])
    p = client.get(f"/api/panel/sites/{site}/ordres", headers=adm).get_json()
    assert any(x["action"] == "supprimer_sauvegarde" and x["etat"] == "fini" for x in p["ordres"])
    from hub.modules import agents
    with client.application.app_context():
        assert [b["id"] for b in agents.lire_json(agents.agent(site)["sauvegardes"], [])] == [ids[1]]


def test_menage_des_vieilles_sauvegardes(app, client, adm, site):
    """Les anciennes sauvegardes (jusqu'à 10) partent seules : on ne garde que la plus récente (17/12/2026)."""
    jeton = brancher(client, adm, site)
    bat(client, jeton, etat={"sauvegardes": 3})
    from hub.db import get_db
    from hub.modules import agents
    with app.app_context():
        agents.veiller()
        assert [o["action"] for o in get_db().execute("SELECT action FROM ordres WHERE action LIKE '%sauvegarde%'")] \
            == ["lister_sauvegardes"]
        liste = [{"id": f"2026120{i}-210000-avant-maj", "taille": 1} for i in (9, 8, 7)]
        get_db().execute("UPDATE agents SET sauvegardes = ?", (agents.json.dumps(liste),))
        get_db().execute("UPDATE ordres SET etat = 'fini'")
        get_db().commit()
        agents.veiller()
        o = get_db().execute("SELECT params FROM ordres WHERE action = 'supprimer_sauvegarde'").fetchone()
        assert agents.json.loads(o["params"])["id"] == "20261207-210000-avant-maj"     # la plus vieille d'abord


def test_une_action_lourde_a_la_fois(client, adm, site):
    jeton = brancher(client, adm, site)
    a = client.post(f"/api/panel/sites/{site}/ordres", json={"action": "mettre_a_jour"}, headers={**adm, **X}).get_json()["ordre"]
    b = client.post(f"/api/panel/sites/{site}/ordres", json={"action": "redemarrer"}, headers={**adm, **X}).get_json()["ordre"]
    deux = client.post(f"/api/panel/sites/{site}/ordres", json={"action": "mettre_a_jour"}, headers={**adm, **X}).get_json()["ordre"]
    assert deux == a                                              # pas de double
    assert [x["id"] for x in bat(client, jeton).get_json()["ordres"]] == [a]
    assert bat(client, jeton).get_json()["ordres"] == []
    rep = bat(client, jeton, resultats=[{"ordre": a, "etat": "echec", "message": "Le site ne répond pas : retour"}])
    assert b in [x["id"] for x in rep.get_json()["ordres"]]


def test_maj_annulee_alerte(app, client, adm, site):
    jeton = brancher(client, adm, site)
    oid = client.post(f"/api/panel/sites/{site}/ordres", json={"action": "mettre_a_jour"}, headers={**adm, **X}).get_json()["ordre"]
    bat(client, jeton)
    bat(client, jeton, resultats=[{"ordre": oid, "etat": "echec", "message": "retour à la version d'avant"}])
    from hub.db import get_db
    with app.app_context():
        a = get_db().execute("SELECT * FROM alertes").fetchall()
    assert [(x["type"], x["envoyee"]) for x in a] == [("site_maj_annulee", 0)]   # BotPanel absent : à renvoyer


def test_deconnecte_puis_alerte(app, client, adm, site):
    jeton = brancher(client, adm, site)
    bat(client, jeton)
    from hub.db import get_db
    from hub.modules import agents
    with app.app_context():
        db = get_db()
        agents.veiller()
        assert db.execute("SELECT connecte FROM agents").fetchone()[0] == 1
        db.execute("UPDATE agents SET vu_le = datetime('now', '-31 seconds')")
        db.commit()
        agents.veiller()        # 31 s : un battement raté ne suffit plus (17/12/2026)
        assert db.execute("SELECT connecte FROM agents").fetchone()[0] == 1
        db.execute("UPDATE agents SET vu_le = datetime('now', '-61 seconds')")
        db.commit()
        agents.veiller()
        assert db.execute("SELECT connecte FROM agents").fetchone()[0] == 0
        assert db.execute("SELECT COUNT(*) FROM alertes").fetchone()[0] == 0     # affiché, mais pas encore d'alerte
        db.execute("UPDATE agents SET vu_le = datetime('now', '-11 minutes')")
        db.commit()
        agents.veiller()
        agents.veiller()        # une seule alerte par silence
        assert [r["type"] for r in db.execute("SELECT type FROM alertes")] == ["agent_deconnecte"]


def _muet(db, minutes=11):
    db.execute("UPDATE agents SET connecte = 0, vu_le = datetime('now', ?)", (f"-{minutes} minutes",))
    db.commit()


def test_agent_muet_pas_d_alerte_si_le_site_est_en_panne(app, client, adm, site):
    """« Un site ne répond plus » suffit ; si le site revient sans son agent, l'alerte de l'agent part."""
    bat(client, brancher(client, adm, site))
    from hub.db import get_db
    from hub.modules import agents
    with app.app_context():
        db = get_db()
        _muet(db)
        db.execute("INSERT INTO surveillance (site_id, etat) VALUES (?, 'panne')", (site,))
        db.commit()
        agents.veiller()
        assert db.execute("SELECT COUNT(*) FROM alertes").fetchone()[0] == 0
        db.execute("UPDATE surveillance SET etat = 'ok'")
        db.commit()
        agents.veiller()
        assert db.execute("SELECT COUNT(*) FROM alertes").fetchone()[0] == 1


def test_agent_muet_pas_d_alerte_quand_le_hub_vient_de_demarrer(app, client, adm, site, monkeypatch):
    """Hub arrêté 20 min : au retour, le silence des agents ne vient pas d'eux."""
    bat(client, brancher(client, adm, site))
    from hub.db import get_db
    from hub.modules import agents
    monkeypatch.setattr(agents, "_DEMARRE", agents.time.monotonic() - 120)
    with app.app_context():
        _muet(get_db(), 20)
        agents.veiller()
        assert get_db().execute("SELECT COUNT(*) FROM alertes").fetchone()[0] == 0


def test_pas_d_alerte_juste_apres_le_demarrage(app, client, adm, site, monkeypatch):
    jeton = brancher(client, adm, site)
    bat(client, jeton)
    from hub.db import get_db
    from hub.modules import agents
    monkeypatch.setattr(agents, "_DEMARRE", agents.time.monotonic())
    with app.app_context():
        get_db().execute("UPDATE agents SET vu_le = datetime('now', '-40 seconds')")
        get_db().commit()
        agents.veiller()
        assert get_db().execute("SELECT connecte FROM agents").fetchone()[0] == 1


def test_tous_muets_ensemble_pas_de_rafale(app, client, adm, site):
    """Trois agents (ou plus) se taisent au même moment : c'est le hub, pas les sites → aucune alerte (17/12/2026)."""
    from hub.db import get_db
    from hub.modules import agents
    with app.app_context():
        db = get_db()
        for sid in (101, 102, 103):
            db.execute("INSERT INTO sites (id, nom, sous_domaine, type) VALUES (?, ?, ?, 'protege')", (sid, f"S{sid}", f"s{sid}"))
            db.execute("INSERT INTO agents (site_id, connecte, vu_le) VALUES (?, 1, datetime('now', '-90 seconds'))", (sid,))
        db.commit()
        agents.veiller()
        assert db.execute("SELECT COUNT(*) FROM agents WHERE connecte = 1").fetchone()[0] == 0
        assert db.execute("SELECT COUNT(*) FROM alertes").fetchone()[0] == 0
        db.execute("UPDATE agents SET vu_le = datetime('now', '-11 minutes')")
        db.commit()
        agents.veiller()        # toujours aucun agent après 10 min : c'est encore le hub
        assert db.execute("SELECT COUNT(*) FROM alertes").fetchone()[0] == 0
        db.execute("UPDATE agents SET connecte = 1, vu_le = datetime('now') WHERE site_id IN (101, 102)")
        db.commit()
        agents.veiller()        # les autres sont revenus, pas lui : là, on prévient
        assert [r["site_id"] for r in db.execute("SELECT site_id FROM alertes")] == [103]


def test_hub_bloque_laisse_revenir_les_agents(app, client, adm, site, monkeypatch):
    jeton = brancher(client, adm, site)
    bat(client, jeton)
    from hub.db import get_db
    from hub.modules import agents
    monkeypatch.setattr(agents, "_DERNIER_PASSAGE", [agents.time.monotonic() - 120])   # veille bloquée 2 min
    with app.app_context():
        get_db().execute("UPDATE agents SET vu_le = datetime('now', '-90 seconds')")
        get_db().commit()
        agents.veiller()
        assert get_db().execute("SELECT connecte FROM agents").fetchone()[0] == 1


def test_passage_a_la_cle_du_site(app, client, adm, site, sans_authentik):
    jeton = brancher(client, adm, site)
    bat(client, jeton, etat={"modules": ["identite"]})      # le site sait lire site.json
    from hub.modules import agents
    with app.app_context():
        agents.veiller()
        cle = agents.agent(site)["cle"]
    assert sans_authentik == [("essai", cle)]
    c = client.get("/api/agent/v1/config", headers={"Authorization": f"Bearer {jeton}"}).get_json()
    assert c["cles"][0] == {"valeur": cle}
    assert c["cles"][1]["valeur"] == CLE and c["cles"][1]["jusqua"]   # la commune, le temps d'une connexion


def test_regenerer_puis_revoquer(app, client, adm, site, sans_authentik):
    jeton = brancher(client, adm, site)
    bat(client, jeton, etat={"modules": ["identite"]})
    from hub.modules import agents
    with app.app_context():
        agents.veiller()
        ancienne = agents.agent(site)["cle"]
    r = client.post(f"/api/panel/sites/{site}/agent/regenerer", headers={**adm, **X})
    assert r.status_code == 200
    nouveau = re.search(r"--jeton (\S+)", r.get_json()["commande"]).group(1)
    assert bat(client, jeton).status_code == 401                  # l'ancien jeton : refusé tout de suite
    assert bat(client, nouveau).status_code == 200
    c = client.get("/api/agent/v1/config", headers={"Authorization": f"Bearer {nouveau}"}).get_json()
    assert ancienne in [k["valeur"] for k in c["cles"] if k.get("jusqua")]
    assert len(sans_authentik) == 2 and sans_authentik[1][1] != ancienne
    # Révoquer : le site reste ouvert. Authentik renvoie la clé commune, l'agent reçoit une dernière fois un
    # site.json qui ne contient qu'elle, puis plus rien.
    assert client.post(f"/api/panel/sites/{site}/agent/revoquer", headers={**adm, **X}).status_code == 200
    assert sans_authentik[-1] == ("essai", "commune")
    d = bat(client, nouveau).get_json()
    assert d["ordres"] == []
    c = client.get("/api/agent/v1/config", headers={"Authorization": f"Bearer {nouveau}"}).get_json()
    assert c["cles"] == [{"valeur": CLE}]
    assert bat(client, nouveau).status_code == 401
    # Rebrancher après une révocation : possible.
    brancher(client, adm, site)


def test_fichiers_publics(client, tmp_path, monkeypatch):
    r = client.get("/agent/installer.sh")
    assert r.status_code == 200
    texte = r.get_data(as_text=True)
    assert texte.startswith("#!/usr/bin/env bash") and 'HUB="https://super-nono.cc"' in texte
    assert "SHA256SUMS" in texte and "{{" not in texte
    assert client.get("/agent/passerelle-agent-linux-mips").status_code == 404
    d = tmp_path / "agent"
    d.mkdir()
    (d / "passerelle-agent-linux-amd64").write_bytes(b"\x7fELF")
    (d / "VERSION").write_text("1.0.1\n")
    monkeypatch.setenv("AGENT_DIR", str(d))
    assert client.get("/agent/passerelle-agent-linux-amd64").data == b"\x7fELF"


def test_agent_voulu(client, adm, site, tmp_path, monkeypatch):
    d = tmp_path / "agent"
    d.mkdir()
    (d / "VERSION").write_text("1.0.1\n")
    monkeypatch.setenv("AGENT_DIR", str(d))
    jeton = brancher(client, adm, site)
    assert bat(client, jeton).get_json()["agent_voulu"] == "1.0.1"


def test_installer_sh_valide(client, tmp_path):
    import subprocess
    f = tmp_path / "installer.sh"
    f.write_text(client.get("/agent/installer.sh").get_data(as_text=True))
    assert subprocess.run(["bash", "-n", str(f)]).returncode == 0
    r = subprocess.run(["bash", str(f), "--jeton", "court", "--dossier", "/tmp"], capture_output=True, text=True)
    assert r.returncode != 0


def test_ordres_vieux_abandonnes(app, client, adm, site):
    jeton = brancher(client, adm, site)
    oid = client.post(f"/api/panel/sites/{site}/ordres", json={"action": "redemarrer"}, headers={**adm, **X}).get_json()["ordre"]
    bat(client, jeton)
    from hub.db import get_db
    from hub.modules import agents
    with app.app_context():
        db = get_db()
        db.execute("UPDATE ordres SET maj_le = datetime('now', '-21 minutes') WHERE id = ?", (oid,))
        db.commit()
        agents.veiller()
        o = db.execute("SELECT * FROM ordres WHERE id = ?", (oid,)).fetchone()
    assert o["etat"] == "echec" and "nouvelles" in o["message"]


def test_json_site_contient_modules(app, site):
    from hub.modules import agents
    with app.app_context():
        agents.brancher(site, "/opt/essai")
        c = agents.config_site(site)
    assert set(c) >= {"format", "site", "hub", "jeton", "cles", "modules", "maintenance", "commun", "empreinte"}
    assert json.dumps(c)


def test_recherche_relancee_quand_on_regarde(app, client, adm, site):  # noqa: F811
    """Ouvrir le panel relance la recherche sur GitHub si la dernière date de plus d'une minute."""
    jeton = brancher(client, adm, site)
    bat(client, jeton)
    with app.app_context():
        from hub.db import get_db
        db = get_db()
        db.execute("DELETE FROM ordres WHERE action = 'chercher_maj'")
        db.execute("UPDATE agents SET maj_cherchee_le = datetime('now', '-2 minutes') WHERE site_id = ?", (site,))
        db.commit()
    assert client.get("/panel", headers=adm).status_code == 200
    client.get("/panel", headers=adm)                      # une seule fois par minute
    with app.app_context():
        from hub.db import get_db
        n = get_db().execute("SELECT COUNT(*) FROM ordres WHERE action = 'chercher_maj' AND site_id = ?", (site,)).fetchone()[0]
    assert n == 1


def test_empreinte_lue_sur_la_branche_du_hub(client, adm, site, tmp_path):
    """L'empreinte de l'agent se lit sur la branche du hub, même si le site suit « main » d'un autre dépôt."""
    texte = client.get("/agent/installer.sh").get_data(as_text=True)
    assert 'BRANCHE_HUB="main"' in texte and "$DEPOT/$BRANCHE_HUB/passerelle/agent/SHA256SUMS" in texte
    (tmp_path / "branche-du-code").write_text("claude/essai-hub\n")
    texte = client.get("/agent/installer.sh").get_data(as_text=True)
    assert 'BRANCHE_HUB="claude/essai-hub"' in texte and 'BRANCHE="main"' in texte
    jeton = brancher(client, adm, site)
    d = bat(client, jeton).get_json()
    assert d["branche"] == "main" and d["branche_hub"] == "claude/essai-hub"
    (tmp_path / "branche-du-code").write_text("--mauvaise..\n")
    assert bat(client, jeton).get_json()["branche_hub"] == "main"


def test_empreinte_lue_sur_le_commit_du_hub(client, adm, site, tmp_path):
    """Avec le commit noté, l'empreinte se lit sur CE commit : « main » peut avancer sur GitHub sans que
    l'agent servi par un hub pas encore mis à jour soit refusé."""
    c = "0123456789abcdef0123456789abcdef01234567"
    (tmp_path / "branche-du-code").write_text("main\n")
    (tmp_path / "commit-du-code").write_text(c + "\n")
    assert f'$BrancheHub = "{c}"' in client.get("/agent/installer.ps1").get_data(as_text=True)
    assert f'BRANCHE_HUB="{c}"' in client.get("/agent/installer.sh").get_data(as_text=True)
    jeton = brancher(client, adm, site)
    assert bat(client, jeton).get_json()["branche_hub"] == c
    (tmp_path / "commit-du-code").write_text("pas-un-commit\n")
    assert bat(client, jeton).get_json()["branche_hub"] == "main"


def test_deja_a_jour_efface_la_maj_proposee(client, adm, site):
    """Deux sites dans un même dépôt : l'un a déjà avancé le code, l'autre répond « déjà à jour ».
    La mise à jour annoncée ne doit plus être proposée, et une nouvelle recherche part tout de suite."""
    jeton = brancher(client, adm, site)
    bat(client, jeton)
    cid = client.post(f"/api/panel/sites/{site}/ordres", json={"action": "chercher_maj"}, headers={**adm, **X}).get_json()["ordre"]
    bat(client, jeton)
    bat(client, jeton, resultats=[{"ordre": cid, "etat": "fini", "resultat": {"nombre": 1, "commits": ["x"], "version": "0.3.0"}}])
    from hub.modules.agents import agent
    with client.application.app_context():
        assert json.loads(agent(site)["maj_dispo"])["nombre"] == 1
    oid = client.post(f"/api/panel/sites/{site}/ordres", json={"action": "mettre_a_jour"}, headers={**adm, **X}).get_json()["ordre"]
    bat(client, jeton)
    rep = bat(client, jeton, resultats=[{"ordre": oid, "etat": "fini", "resultat": {"deja_a_jour": True}}])
    with client.application.app_context():
        assert not json.loads(agent(site)["maj_dispo"])["nombre"]
    assert "chercher_maj" in [x["action"] for x in rep.get_json()["ordres"]]


def test_alerte_n_appelle_botpanel_qu_apres_commit(app, client, adm, site, monkeypatch):
    """L'appel à BotPanel ne se fait jamais avec une écriture en cours (sinon « database is locked » pour les
    battements de tous les agents, qui passent « Déconnecté »)."""
    from hub.db import get_db
    from hub.modules import alertes
    vu = []
    with app.app_context():
        db = get_db()
        monkeypatch.setattr(alertes, "notifier", lambda *a, **k: vu.append(db.in_transaction) or True)
        db.execute("UPDATE sites SET nom = nom")       # une écriture en cours, comme dans le battement
        assert db.in_transaction
        assert alertes.alerter("sauvegarde_ratee", site, "Essai", "raté")
        assert vu == [False]
        assert db.execute("SELECT envoyee FROM alertes").fetchone()[0] == 1


def test_disque_presque_plein_une_alerte_par_jour(app, client, adm, site, monkeypatch):
    jeton = brancher(client, adm, site)
    bat(client, jeton)
    from hub.db import get_db
    from hub.modules import agents
    with app.app_context():
        db = get_db()
        for libre in (15, 15, 6.2, 6.2, 15):       # se remplit, puis moins de 10 % : une urgence, le même jour
            db.execute(f"UPDATE agents SET etat = '{{\"disque_libre_pct\": {libre}}}'")
            db.commit()
            agents.veiller()
        lignes = [dict(r) for r in db.execute("SELECT type, message FROM alertes ORDER BY id")]
        assert [r["type"] for r in lignes] == ["disque_presque_plein", "disque_urgence"]
        assert "15 %" in lignes[0]["message"] and "6 %" in lignes[1]["message"]


def test_disque_de_la_passerelle_lu_par_le_hub(app, monkeypatch):
    """21/12/2026 : disque de la Passerelle plein (erreur 502) sans alerte. Le hub lit son propre disque et prévient
    dès qu'il est rempli à plus de 80 %, même sans agent branché ; une alerte par jour au plus."""
    from hub.db import get_db
    from hub.modules import agents
    monkeypatch.setattr(agents.shutil, "disk_usage", lambda _d: type("D", (), {"total": 100, "used": 85, "free": 15})())
    with app.app_context():
        agents.veiller()
        agents.veiller()
        lignes = [dict(r) for r in get_db().execute("SELECT type, site_id, message FROM alertes")]
        assert [(r["type"], r["site_id"]) for r in lignes] == [("disque_presque_plein", 0)]
        assert "15 %" in lignes[0]["message"]


def test_disque_a_moitie_plein_pas_d_alerte(app, monkeypatch):
    from hub.db import get_db
    from hub.modules import agents
    monkeypatch.setattr(agents.shutil, "disk_usage", lambda _d: type("D", (), {"total": 100, "used": 50, "free": 50})())
    with app.app_context():
        agents.veiller()
        assert get_db().execute("SELECT COUNT(*) FROM alertes").fetchone()[0] == 0


def test_changer_le_type_debranche_l_agent(client, adm, faux_authentik, sans_authentik):
    """17/12/2026 : on change le type d'un site sans le recréer ; « Protégé, sans agent » débranche l'agent."""
    from hub.db import get_db
    site = {"type": "protege", "nom": "Essai", "sous_domaine": "essai", "cible": "192.168.0.50:8000",
            "acces": "admins", "icone": "compass"}
    sid = client.post("/api/sites", json=site, headers={**adm, **X}).get_json()["id"]
    jeton = brancher(client, adm, sid)
    bat(client, jeton)
    r = client.put(f"/api/sites/{sid}", json={**site, "type": "seul"}, headers={**adm, **X})
    assert r.status_code == 200, r.get_json()
    with client.application.app_context():
        db = get_db()
        ligne = db.execute("SELECT type, sans_agent FROM sites WHERE id=?", (sid,)).fetchone()
        assert (ligne["type"], ligne["sans_agent"]) == ("protege", 1)
        assert db.execute("SELECT COUNT(*) FROM agents WHERE site_id=?", (sid,)).fetchone()[0] == 0
    assert bat(client, jeton).status_code == 401          # l'ancien agent n'entre plus
    page = client.get(f"/admin/sites/{sid}", headers=adm).get_data(as_text=True)
    assert "sans agent" in page
    # Et retour « avec un agent » : le site redevient géré par le panel.
    assert client.put(f"/api/sites/{sid}", json=site, headers={**adm, **X}).status_code == 200
    with client.application.app_context():
        assert get_db().execute("SELECT sans_agent FROM sites WHERE id=?", (sid,)).fetchone()[0] == 0


# ------------------------------------------------------------------ battements calmes (27/12/2026)
def test_battement_calme_ou_vif(app, client, monkeypatch, tmp_path):
    """15 s en temps calme, 5 s dès que quelqu'un regarde le panel ou qu'un ordre attend."""
    from hub.modules import agents
    from hub.db import get_db
    monkeypatch.setattr(agents, "_marque_regard", lambda: tmp_path / "regard")
    monkeypatch.setattr(agents, "_REGARDE_NOTE", [0.0])
    with app.app_context():
        jeton = agents.brancher(0, "/opt/site")
    def attente():
        r = client.post("/api/agent/v1/battement", json={"agent": "1.7.0"}, headers={"Authorization": f"Bearer {jeton}"})
        assert r.status_code == 200
        return r.get_json()["attente"]
    assert attente() == 15
    assert not (tmp_path / "regard").exists()          # un battement n'est pas quelqu'un qui regarde
    with app.app_context():
        oid = agents.ordonner(0, "chercher_maj", par="panel")
    assert attente() == 5
    client.post("/api/agent/v1/battement", json={"agent": "1.7.0", "resultats": [{"ordre": oid, "etat": "fini", "resultat": {"nombre": 0}}]},
                headers={"Authorization": f"Bearer {jeton}"})
    assert attente() == 15
    with app.app_context():
        agents.noter_regard()
    assert attente() == 5
    import os, time
    os.utime(tmp_path / "regard", (time.time() - 600,) * 2)
    assert attente() == 15


def test_regarder_le_panel_reveille_les_agents(app, client, adm, monkeypatch, tmp_path):
    from hub.modules import agents
    monkeypatch.setattr(agents, "_marque_regard", lambda: tmp_path / "regard")
    monkeypatch.setattr(agents, "_REGARDE_NOTE", [0.0])
    client.get("/panel")                               # sans connexion : rien
    assert not (tmp_path / "regard").exists()
    assert client.get("/panel", headers=adm).status_code == 200
    assert (tmp_path / "regard").exists()


def test_recherche_ratee_ne_dit_pas_a_jour(app, client, adm, site):  # noqa: F811
    """Trois jours « à jour » alors que chaque recherche échouait (FuelLog, 29/12/2026) : le panel dit qu'il ne sait pas."""
    from hub.db import get_db
    from hub.modules import agents
    jeton = brancher(client, adm, site)

    def chercher(etat, **suite):
        with app.app_context():
            get_db().execute("DELETE FROM ordres")
            oid = agents.ordonner(site, "chercher_maj", par="panel")
        r = bat(client, jeton, resultats=[{"ordre": oid, "etat": etat, **suite}])
        assert r.status_code == 200

    fiche = lambda: client.get(f"/api/panel/sites/{site}/resume", headers=adm).get_json()["html"]  # noqa: E731
    chercher("fini", resultat={"nombre": 0, "version": "1.0.0", "commits": []})
    chercher("echec", message="git a échoué : exit status 128")
    assert "à jour" in fiche() and "impossible" not in fiche()          # GitHub absent un instant : rien à dire
    with app.app_context():
        d = json.loads(get_db().execute("SELECT maj_dispo FROM agents WHERE site_id = ?", (site,)).fetchone()[0])
        d["ratee"]["depuis"] -= 3600
        get_db().execute("UPDATE agents SET maj_dispo = ? WHERE site_id = ?", (json.dumps(d), site))
        get_db().commit()
    chercher("echec", message="git a échoué : exit status 128")         # le début du raté est gardé
    assert "Recherche de mise à jour impossible" in fiche() and "exit status 128" in fiche() and "pas vérifié" in fiche()
    page = client.get("/panel/mises-a-jour", headers=adm).text
    assert "Pas vérifié" in page
    dispo = client.get(f"/api/panel/sites/{site}/maj", headers=adm).get_json()["dispo"]
    assert dispo["etat"] == "erreur" and "exit status 128" in dispo["message"]
    chercher("fini", resultat={"nombre": 1, "version": "1.1.0", "commits": ["Un"]})
    assert "impossible" not in fiche() and "à installer" in fiche()
