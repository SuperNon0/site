"""Panel : tableau de bord, fiche, maintenance, disponibilité, surveillance, Proxmox (réponses simulées)."""

from __future__ import annotations

import re

import pytest
import requests

from test_agents import X, bat, brancher, site  # noqa: F401 — fixtures partagées


def _db(app):
    from hub.db import get_db
    return get_db()


# ------------------------------------------------------------------ pages
def test_pages_du_panel(client, adm, membre, site):  # noqa: F811
    for p in ("/panel", f"/panel/sites/{site}", "/panel/sites/0", "/panel/alertes"):
        assert client.get(p, headers=adm).status_code == 200, p
        assert client.get(p, headers=membre).status_code == 403, p
    assert client.get("/panel/sites/999", headers=adm).status_code == 404
    html = client.get(f"/panel/sites/{site}", headers=adm).get_data(as_text=True)
    for onglet in ("Résumé", "Paramètres", "Journal", "Accès", "Proxmox", "Clé"):
        assert f">{onglet}</a>" in html
    for retire in ("Modules", "Sauvegardes", "Vérification"):      # Noë, 17/12/2026
        assert f">{retire}</a>" not in html
    assert "Brancher l'agent" in html
    r = client.get("/api/panel/cartes", headers=adm).get_json()
    assert "Essai" in r["html"] and "data-pn-tout" not in r["html"]


def test_carte_avec_agent(client, adm, site):  # noqa: F811
    jeton = brancher(client, adm, site)
    bat(client, jeton, etat={"version": "2.4", "commit_date": "2026-12-08T10:00:00+01:00", "disque_libre_pct": 42.5,
                             "modules": ["parametres", "identite"], "precedente": True})
    html = client.get("/api/panel/cartes", headers=adm).get_json()["html"]
    assert "2.4" in html and "42 %" not in html and 'data-pn-action="mettre_a_jour"' in html
    fiche = client.get(f"/panel/sites/{site}", headers=adm).get_data(as_text=True)
    assert 'data-pn-module' not in fiche and "Régénérer" in fiche and "Sauvegarder" not in html


def test_tout_mettre_a_jour_saute_la_maintenance(app, client, adm, site):  # noqa: F811
    jeton = brancher(client, adm, site)
    bat(client, jeton)
    r = client.put(f"/api/panel/sites/{site}/maintenance", json={"actif": True, "minutes": 60, "message": "Travaux"},
                   headers={**adm, **X})
    assert r.status_code == 200 and r.get_json()["maintenance"]["actif"]
    res = client.post("/api/panel/tout", json={"action": "mettre_a_jour"}, headers={**adm, **X}).get_json()
    assert res["lances"] == [] and any("maintenance" in s for s in res["sautes"])
    # Le site reçoit la maintenance dans son site.json.
    c = client.get("/api/agent/v1/config", headers={"Authorization": f"Bearer {jeton}"}).get_json()
    assert c["maintenance"]["actif"] and c["maintenance"]["message"] == "Travaux" and c["maintenance"]["fin"].endswith("Z")
    # Tout sauvegarder n'existe plus (17/12/2026).
    assert client.post("/api/panel/tout", json={"action": "sauvegarder"}, headers={**adm, **X}).status_code == 422
    client.put(f"/api/panel/sites/{site}/maintenance", json={"actif": False}, headers={**adm, **X})
    res = client.post("/api/panel/tout", json={"action": "mettre_a_jour"}, headers={**adm, **X}).get_json()
    assert res["lances"] == ["Essai"]


def test_fin_automatique_de_maintenance(app, client, adm, site):  # noqa: F811
    client.put(f"/api/panel/sites/{site}/maintenance", json={"actif": True, "minutes": 5}, headers={**adm, **X})
    from hub.modules import maintenance
    with app.app_context():
        assert maintenance.active(site)
        _db(app).execute("UPDATE maintenance SET fin = datetime('now', '-1 minute')")
        _db(app).commit()
        assert not maintenance.active(site)
        maintenance.finir_expirees()
        assert _db(app).execute("SELECT COUNT(*) FROM maintenance").fetchone()[0] == 0


def test_modules_du_site(client, adm, site):  # noqa: F811
    jeton = brancher(client, adm, site)
    bat(client, jeton, etat={"modules": ["donnees", "mcp"]})
    # Plus d'interrupteur (17/12/2026) : ce que le site annonce est allumé.
    assert client.put(f"/api/panel/sites/{site}/modules/mcp", json={"actif": False}, headers={**adm, **X}).status_code in (404, 405)
    c = client.get("/api/agent/v1/config", headers={"Authorization": f"Bearer {jeton}"}).get_json()
    assert c["modules"] == {"donnees": {"actif": True, "options": {}}, "mcp": {"actif": True, "options": {}}}


def test_changer_de_page_sans_attendre_site_par_site(client, adm, site):  # noqa: F811
    """Éteint au départ ; allumé, il part dans le site.json de CE site seulement (option du module apparence)."""
    jeton = brancher(client, adm, site)
    bat(client, jeton, etat={"modules": ["mcp"]})
    config = lambda: client.get("/api/agent/v1/config", headers={"Authorization": f"Bearer {jeton}"}).get_json()  # noqa: E731
    avant = config()
    assert "apparence" not in avant["modules"]
    fiche = client.get(f"/panel/sites/{site}", headers=adm).text
    assert 'data-pn-option="pages">' in fiche and "Changer de page sans attendre" in fiche
    r = client.put(f"/api/panel/sites/{site}/pages", json={"actif": True}, headers={**adm, **X})
    assert r.status_code == 200 and r.get_json()["actif"] is True and "Allumé : Essai" in r.get_json()["message"]
    c = config()
    assert c["modules"]["apparence"] == {"actif": True, "options": {"pages_sans_attendre": True}}
    assert c["empreinte"] != avant["empreinte"]             # l'agent voit le changement au battement suivant
    assert 'data-pn-option="pages" checked>' in client.get(f"/panel/sites/{site}", headers=adm).text
    client.put(f"/api/panel/sites/{site}/pages", json={"actif": "oui"}, headers={**adm, **X})      # seulement un vrai « vrai »
    assert config()["modules"]["apparence"]["options"] == {"pages_sans_attendre": False}
    assert client.put("/api/panel/sites/0/pages", json={"actif": True}, headers={**adm, **X}).status_code == 404
    assert client.put("/api/panel/sites/999/pages", json={"actif": True}, headers={**adm, **X}).status_code == 404
    assert client.put(f"/api/panel/sites/{site}/pages", json={"actif": True}, headers=X).status_code in (302, 401, 403)


def test_ouvrir_sans_reseau_site_par_site(client, adm, site):  # noqa: F811
    """Éteint au départ ; les deux réglages de la fiche ne s'effacent pas l'un l'autre."""
    jeton = brancher(client, adm, site)
    options = lambda: client.get("/api/agent/v1/config", headers={"Authorization": f"Bearer {jeton}"}).get_json()["modules"]["apparence"]["options"]  # noqa: E731
    fiche = client.get(f"/panel/sites/{site}", headers=adm).text
    assert 'data-pn-option="hors-ligne">' in fiche and "Ouvrir sans réseau" in fiche
    client.put(f"/api/panel/sites/{site}/pages", json={"actif": True}, headers={**adm, **X})
    r = client.put(f"/api/panel/sites/{site}/hors-ligne", json={"actif": True}, headers={**adm, **X})
    assert r.status_code == 200 and "Allumé : Essai" in r.get_json()["message"]
    assert options() == {"pages_sans_attendre": True, "hors_ligne": True}
    assert 'data-pn-option="hors-ligne" checked>' in client.get(f"/panel/sites/{site}", headers=adm).text
    client.put(f"/api/panel/sites/{site}/hors-ligne", json={"actif": False}, headers={**adm, **X})
    assert options() == {"pages_sans_attendre": True, "hors_ligne": False}
    assert client.put(f"/api/panel/sites/{site}/autre", json={"actif": True}, headers={**adm, **X}).status_code in (404, 405)
    assert client.put("/api/panel/sites/0/hors-ligne", json={"actif": True}, headers={**adm, **X}).status_code == 404
    assert client.put(f"/api/panel/sites/{site}/hors-ligne", json={"actif": True}, headers=X).status_code in (302, 401, 403)


def test_reglages_du_panel(client, adm, site):  # noqa: F811
    assert client.put("/api/panel/reglages", json={"branche": "--x"}, headers={**adm, **X}).status_code == 422
    assert client.put("/api/panel/reglages", json={"branche": "claude/essai"}, headers={**adm, **X}).status_code == 200
    jeton = brancher(client, adm, site)
    d = bat(client, jeton).get_json()
    assert d["branche"] == "claude/essai" and d["garder"] == 1      # une seule : celle d'avant la mise à jour


# ------------------------------------------------------------------ disponibilité
def test_disponibilite_chiffres_justes(app, site):  # noqa: F811
    from hub.modules import disponibilite as D
    with app.app_context():
        db = _db(app)
        # 24 h : 96 relevés, 4 ratés → 95,83 %. Il y a 5 jours : 100 relevés dont 50 ratés.
        for i in range(96):
            D.noter(site, i >= 4, 100 + i)
        db.execute("UPDATE mesures SET quand = datetime('now', '-' || (rowid * 10) || ' minutes')")
        for i in range(100):
            db.execute("INSERT INTO mesures (site_id, quand, ok_n, ms_total) VALUES (?, datetime('now', '-5 days'), ?, 0)",
                       (site, int(i >= 50)))
        # Des relevés en maintenance ne comptent pas.
        for _ in range(10):
            db.execute("INSERT INTO mesures (site_id, quand, ok_n, maintenance) VALUES (?, datetime('now', '-1 hour'), 0, 1)",
                       (site,))
        db.commit()
        s = D.stats(site)
        assert s["24h"] == pytest.approx(100 * 92 / 96, abs=0.01)
        assert s["7j"] == pytest.approx(100 * (92 + 50) / 196, abs=0.01)
        assert s["ms"] == round(sum(100 + i for i in range(4, 96)) / 92)
        avant = s["7j"]
        D.compacter()
        assert db.execute("SELECT COUNT(*) FROM mesures WHERE heure = 1").fetchone()[0] >= 1
        assert D.stats(site)["7j"] == pytest.approx(avant, abs=0.01)     # regrouper ne change pas les chiffres
        db.execute("UPDATE mesures SET quand = datetime('now', '-31 days')")
        D.compacter()
        assert db.execute("SELECT COUNT(*) FROM mesures").fetchone()[0] == 0
        svg = D.svg(s["barres"])
        assert svg.count("<rect") >= 30 and "d-panne" in svg and "vert" not in svg


# ------------------------------------------------------------------ surveillance
class FauxSite:
    """Une session requests qui fait répondre le site comme on veut."""

    def __init__(self):
        self.ok = True

    def get(self, url, **_):
        if not self.ok:
            raise requests.ConnectionError("éteint")

        class R:
            status_code = 200

            @staticmethod
            def json():
                return {"ok": True}
        return R()


def test_panne_alerte_puis_retabli(app, site, monkeypatch):  # noqa: F811
    from hub.modules.statut import surveillance as S
    faux = FauxSite()
    monkeypatch.setattr(app.config["HUB"], "BOTPANEL_SLUG_RETABLI", "site_retabli", raising=False)
    with app.app_context():
        db = _db(app)
        S.relever_tout(app, faux)
        faux.ok = False
        S.relever_tout(app, faux)
        assert db.execute("SELECT COUNT(*) FROM alertes").fetchone()[0] == 0      # 1 raté : pas encore
        S.relever_tout(app, faux)
        assert [r["type"] for r in db.execute("SELECT type FROM alertes")] == ["site_en_panne"]
        S.relever_tout(app, faux)
        assert db.execute("SELECT COUNT(*) FROM alertes").fetchone()[0] == 1      # pas de doublon
        faux.ok = True
        S.relever_tout(app, faux)
        assert [r["type"] for r in db.execute("SELECT type FROM alertes ORDER BY id")] == ["site_en_panne", "site_retabli"]
        p = db.execute("SELECT * FROM pannes").fetchall()
        assert len(p) == 1 and p[0]["fin"]
        assert db.execute("SELECT COUNT(*) FROM mesures").fetchone()[0] == 5


def test_panne_en_maintenance_sans_alerte(app, client, adm, site):  # noqa: F811
    from hub.modules.statut import surveillance as S
    client.put(f"/api/panel/sites/{site}/maintenance", json={"actif": True}, headers={**adm, **X})
    faux = FauxSite()
    faux.ok = False
    with app.app_context():
        db = _db(app)
        for _ in range(3):
            S.relever_tout(app, faux)
        assert db.execute("SELECT etat FROM surveillance").fetchone()[0] == "panne"
        assert db.execute("SELECT COUNT(*) FROM alertes").fetchone()[0] == 0
        db.execute("DELETE FROM maintenance")
        db.commit()
        S.relever_tout(app, faux)     # la maintenance finie et toujours en panne : l'alerte part
        assert [r["type"] for r in db.execute("SELECT type FROM alertes")] == ["site_en_panne"]


def _vieillir(app):
    _db(app).execute("UPDATE alertes SET quand = datetime('now', '-10 minutes')")
    _db(app).commit()


def test_alerte_a_creer_dans_botpanel(app, client, adm, site, monkeypatch):  # noqa: F811
    """La notification n'existe pas dans BotPanel : on le dit, sans l'appeler ; elle part dès que Noë l'a créée."""
    from hub.modules import alertes
    envois, existe = [], ["site_en_panne"]
    monkeypatch.setattr(alertes, "slugs_existants", lambda frais=False: (list(existe), ""))
    monkeypatch.setattr(alertes, "notifier", lambda slug, **v: envois.append(slug) or True)
    with app.app_context():
        assert alertes.alerter("disque_presque_plein", site, "Essai", "plein") is False
        assert envois == []
        assert "À créer dans BotPanel" in client.get("/panel/alertes", headers=adm).get_data(as_text=True)
        existe.append("disque_presque_plein")
        _vieillir(app)
        assert alertes.renvoyer() == 1 and envois == ["disque_presque_plein"]


def test_panne_finie_pas_renvoyee(app, site, monkeypatch):  # noqa: F811
    from hub.modules import alertes
    ok = [False]
    monkeypatch.setattr(alertes, "notifier", lambda slug, **v: ok[0])
    with app.app_context():
        alertes.alerter("site_en_panne", site, "Essai", "éteint")
        ok[0] = True
        alertes.alerter("site_retabli", site, "Essai", "revenu")
        _vieillir(app)
        assert alertes.renvoyer() == 0
        assert _db(app).execute("SELECT raison FROM alertes WHERE type = 'site_en_panne'").fetchone()[0] == alertes.PERIMEE


def test_alerte_ratee_renvoyee(app, site, monkeypatch):  # noqa: F811
    from hub.modules import alertes
    envois = []
    monkeypatch.setattr(alertes, "notifier", lambda slug, **v: envois.append(slug) or len(envois) > 1)
    with app.app_context():
        assert alertes.alerter("site_en_panne", site, "Essai", "éteint") is False
        assert _db(app).execute("SELECT envoyee FROM alertes").fetchone()[0] == 0
        assert alertes.renvoyer() == 0      # trop récente : le premier envoi est peut-être encore en cours
        _vieillir(app)
        assert alertes.renvoyer() == 1
        assert _db(app).execute("SELECT envoyee FROM alertes").fetchone()[0] == 1


# ------------------------------------------------------------------ Proxmox (simulé)
@pytest.fixture()
def proxmox_regle(app, client, adm, monkeypatch):
    from hub.modules import proxmox as P
    appels = []
    reponses = {
        ("GET", "/cluster/resources?type=vm"): [
            {"type": "lxc", "node": "pve", "vmid": 115, "name": "passerelle", "status": "running"},
            {"type": "lxc", "node": "pve", "vmid": 120, "name": "essai", "status": "running"},
            {"type": "qemu", "node": "pve", "vmid": 200, "name": "windows"}],
        ("GET", "/nodes/pve/lxc/115/config"): {"net0": "name=eth0,bridge=vmbr0,ip=192.168.0.115/24"},
        ("GET", "/nodes/pve/lxc/120/config"): {"net0": "name=eth0,bridge=vmbr0,ip=192.168.0.50/24,gw=192.168.0.1"},
        ("GET", "/nodes/pve/lxc/120/status/current"): {"status": "running", "cpu": 0.05, "cpus": 2, "mem": 536870912,
                                                       "maxmem": 2147483648, "disk": 1073741824, "maxdisk": 8589934592,
                                                       "uptime": 93600},
        ("POST", "/nodes/pve/lxc/120/status/reboot"): "UPID:pve:reboot",
    }

    def faux(self, methode, chemin):
        appels.append((methode, chemin))
        if self.s.headers["Authorization"].endswith("=deadbeef-0000-0000-0000-000000000000"):
            raise P.ProxmoxErreur("Proxmox refuse le jeton (identifiant ou secret faux).")
        return reponses[(methode, chemin)]
    monkeypatch.setattr(P.Client, "_requete", faux)
    r = client.put("/api/proxmox/reglages", json={"adresse": "https://192.168.0.10:8006", "jeton_id": "hub@pve!panel",
                                                  "secret": "12345678-1234-1234-1234-123456789abc",
                                                  "empreinte": ":".join(["AB"] * 32)}, headers={**adm, **X})
    assert r.status_code == 200
    return appels


def test_proxmox_reglages_valides(client, adm):
    mauvais = {"adresse": "http://x", "jeton_id": "root", "secret": "x", "empreinte": "AB"}
    assert client.put("/api/proxmox/reglages", json=mauvais, headers={**adm, **X}).status_code == 422
    html = client.get("/parametres", headers=adm).get_data(as_text=True)
    assert "pveum role add PasserelleHub" in html


def test_proxmox_etat_et_redemarrage(client, adm, site, proxmox_regle):  # noqa: F811
    assert "12345678" not in client.get("/parametres", headers=adm).get_data(as_text=True)    # secret jamais renvoyé
    assert client.post("/api/proxmox/tester", headers={**adm, **X}).get_json()["message"].startswith("Proxmox répond : 2 conteneurs")
    html = client.get(f"/api/proxmox/sites/{site}", headers=adm).get_json()["html"]
    assert "Conteneur 120 sur pve" in html and "Redémarrer le conteneur" in html     # retrouvé par l'IP
    r = client.post(f"/api/proxmox/sites/{site}/reboot", headers={**adm, **X})
    assert r.status_code == 200 and ("POST", "/nodes/pve/lxc/120/status/reboot") in proxmox_regle
    assert client.post(f"/api/proxmox/sites/{site}/shutdown", headers={**adm, **X}).status_code == 404


def test_proxmox_mauvais_droits(client, adm, site, proxmox_regle):  # noqa: F811
    client.put("/api/proxmox/reglages", json={"adresse": "https://192.168.0.10:8006", "jeton_id": "hub@pve!panel",
                                              "secret": "deadbeef-0000-0000-0000-000000000000",
                                              "empreinte": ":".join(["AB"] * 32)}, headers={**adm, **X})
    r = client.post("/api/proxmox/tester", headers={**adm, **X})
    assert r.status_code == 502 and "refuse le jeton" in r.get_json()["message"]
    assert "refuse le jeton" in client.get(f"/api/proxmox/sites/{site}", headers=adm).get_json()["html"]


def test_proxmox_choisir_a_la_main(client, adm, proxmox_regle):
    html = client.get("/api/proxmox/sites/0", headers=adm).get_json()["html"]
    assert 'data-px-choisir="115"' in html and 'data-px-choisir="200"' not in html     # les conteneurs seulement
    assert client.post("/api/proxmox/sites/0/choisir", json={"vmid": 115, "noeud": "pve; rm"}, headers={**adm, **X}).status_code == 422
    assert client.post("/api/proxmox/sites/0/choisir", json={"vmid": 115, "noeud": "pve"}, headers={**adm, **X}).status_code == 200
    # « Changer de conteneur » : le choix est oublié, et la liste revient (même pour la Passerelle, qui n'a pas d'IP)
    assert client.post("/api/proxmox/sites/0/choisir", json={"noeud": ""}, headers={**adm, **X}).status_code == 200
    html = client.get("/api/proxmox/sites/0?liste=1", headers=adm).get_json()["html"]
    assert 'data-px-choisir="115"' in html


def test_erreur_403_claire():
    from hub.modules.proxmox import Client

    class Rep:
        status_code = 403
    c = Client({"adresse": "https://192.168.0.10:8006", "jeton_id": "hub@pve!panel", "secret": "s",
                "empreinte": ":".join(["AB"] * 32)})
    c.s.request = lambda *a, **k: Rep()
    with pytest.raises(Exception, match="VM.Audit"):
        c.conteneurs()


def test_pas_de_maintenance_pour_la_passerelle(client, adm):
    r = client.put("/api/panel/sites/0/maintenance", json={"actif": True}, headers={**adm, "X-Hub": "1"})
    assert r.status_code == 400
    assert "data-pn-maintenance" not in client.get("/panel/sites/0", headers=adm).get_data(as_text=True)


def _maj(app, sid, **maj):
    import json
    with app.app_context():
        _db(app).execute("UPDATE agents SET maj_dispo = ? WHERE site_id = ?", (json.dumps(maj), sid))
        _db(app).commit()


def test_changement_sans_nouvelle_version(app, client, adm, site):  # noqa: F811
    """« version 31.1.0 » annoncée sur un site déjà en 31.1.0 (Ciné, 24/12/2026) : le nombre de changements suffit."""
    jeton = brancher(client, adm, site)
    bat(client, jeton, etat={"version": "31.1.0"})
    _maj(app, site, nombre=1, version="31.1.0", commits=["Kit commun 1.2.1 (venu du hub)"])
    html = client.get("/api/panel/cartes", headers=adm).get_json()["html"]
    assert "Mise à jour prête · 1 changement<" in html and "prête · 31.1.0" not in html
    page = client.get("/panel/mises-a-jour", headers=adm).get_data(as_text=True)
    assert "1 changement</span>" in page
    _maj(app, site, nombre=1, version="31.2.0", commits=["Neuf"])
    assert "Mise à jour prête · 31.2.0" in client.get("/api/panel/cartes", headers=adm).get_json()["html"]


def test_tout_mettre_a_jour_laisse_ceux_qui_sont_a_jour(app, client, adm, site):  # noqa: F811
    bat(client, brancher(client, adm, site))
    _maj(app, site, nombre=0, commits=[])
    res = client.post("/api/panel/tout", json={"action": "mettre_a_jour"}, headers={**adm, **X}).get_json()
    assert res["lances"] == [] and res["message"] == "Tout est déjà à jour."
    _maj(app, site, nombre=2, commits=["a", "b"])
    res = client.post("/api/panel/tout", json={"action": "mettre_a_jour"}, headers={**adm, **X}).get_json()
    assert res["lances"] == ["Essai"]


def test_rafraichir_ne_renvoie_pas_ce_que_la_page_a_deja(client, adm, site):  # noqa: F811
    for url in ("/api/panel/cartes", f"/api/panel/sites/{site}/resume"):
        r = client.get(url, headers=adm).get_json()
        assert r["html"] and r["vu"]
        assert client.get(f"{url}?vu={r['vu']}", headers=adm).get_json() == {"ok": True, "pareil": True, "vu": r["vu"]}
        assert client.get(f"{url}?vu=autre", headers=adm).get_json()["html"]


def test_adresses_n_attend_pas_authentik(client, adm, membre, site, monkeypatch):  # noqa: F811
    from hub.authentik import AuthentikErreur
    from hub.modules import sites as M
    def panne():
        raise AuthentikErreur("Authentik ne répond pas.")
    monkeypatch.setattr(M, "synchro", panne)
    assert client.get("/admin/sites", headers=adm).status_code == 200
    assert client.get("/api/sites/etat", headers=membre).status_code == 403
    assert client.get("/api/sites/etat", headers=adm).status_code == 502
    class Sy:
        def etat(self):
            return {1: True}
    monkeypatch.setattr(M, "synchro", Sy)
    assert isinstance(client.get("/api/sites/etat", headers=adm).get_json()["actifs"], list)


# ------------------------------------------------------------------ critique du 1/1/2027
def _cartes(client, adm):
    return client.get("/api/panel/cartes", headers=adm).get_json()["html"]


def _releve(app, sid, etat="ok", detail="", **plus):
    with app.app_context():
        db = _db(app)
        db.execute("INSERT OR REPLACE INTO surveillance (site_id, etat, detail, depuis, releve_le, ms, lent_depuis, habituel) "
                   "VALUES (?, ?, ?, datetime('now', '-1 hour'), datetime('now'), ?, ?, ?)",
                   (sid, etat, detail, plus.get("ms", 40), plus.get("lent", ""), plus.get("habituel")))
        db.commit()


def test_les_pannes_d_abord_avec_la_raison(app, client, adm, site):  # noqa: F811
    with app.app_context():
        db = _db(app)
        autre = db.execute("INSERT INTO sites (nom, sous_domaine, cible, type) VALUES ('Alpha', 'alpha', 'http://192.168.0.51:1', 'protege')").lastrowid
        db.commit()
    jeton = brancher(client, adm, site)
    bat(client, jeton, etat={"version": "1.0.0", "disque_libre_pct": 60})
    _maj(app, site, nombre=0)
    html = _cartes(client, adm)
    assert "Tout va bien" not in html and "pas encore vérifiés" in html       # jamais relevé : on ne sait pas
    _releve(app, site)
    _releve(app, autre)
    html = _cartes(client, adm)
    assert "Tout va bien" in html and html.index('data-nom="Alpha"') < html.index('data-nom="Essai"')
    assert "data-pn-tout" not in html and "À jour" in html and 'data-pn-action="mettre_a_jour"' not in html
    # En panne : la carte passe devant, dit pourquoi, et propose de redémarrer.
    _releve(app, site, "panne", "Ne répond plus (délai dépassé)")
    html = _cartes(client, adm)
    assert "Essai est en panne" in html and "Tout va bien" not in html
    assert html.index('data-nom="Essai"') < html.index('data-nom="Passerelle"') < html.index('data-nom="Alpha"')
    assert "<li>Ne répond plus (délai dépassé), depuis " in html and 'data-pn-action="redemarrer"' in html
    fiche = client.get(f"/panel/sites/{site}", headers=adm).text
    assert "Que faire ?" in fiche and 'data-pn-action="journal_service"' in fiche
    # En maintenance, la panne est voulue : la carte ne passe plus devant.
    client.put(f"/api/panel/sites/{site}/maintenance", json={"actif": True, "minutes": 60, "message": "Travaux"}, headers={**adm, **X})
    html = _cartes(client, adm)
    assert "est en panne" not in html and "Essai est en maintenance" in html and "« Travaux » jusqu'à" in html
    assert "Terminer la maintenance" in html


def test_a_surveiller_disque_et_lenteur(app, client, adm, site):  # noqa: F811
    jeton = brancher(client, adm, site)
    bat(client, jeton, etat={"version": "1.0.0", "disque_libre_pct": 9})
    _releve(app, site, ms=1210, lent="2027-01-01 10:00:00", habituel=180)
    html = _cartes(client, adm)
    assert "Essai est à surveiller" in html and "Disque presque plein : 9 % de libre" in html
    assert "Répond en 1210 ms au lieu de 180" in html
    assert "Disque presque plein" in client.get(f"/panel/sites/{site}", headers=adm).text


def test_mises_a_jour_se_rafraichit_seule(app, client, adm, membre, site):  # noqa: F811
    jeton = brancher(client, adm, site)
    bat(client, jeton, etat={"version": "1.0.0"})
    page = client.get("/panel/mises-a-jour", headers=adm).text
    assert 'data-pn-rafraichir="/api/panel/mises-a-jour"' in page and "Pas vérifié" in page
    _maj(app, site, nombre=2, version="1.1.0", commits=["a", "b"])
    r = client.get("/api/panel/mises-a-jour", headers=adm).get_json()
    assert "1.1.0" in r["html"] and "Tout mettre à jour (1)" in r["html"]
    assert client.get(f"/api/panel/mises-a-jour?vu={r['vu']}", headers=adm).get_json().get("pareil")
    assert client.get("/api/panel/mises-a-jour", headers=membre).status_code == 403


def test_le_nom_d_un_reglage_allume_son_interrupteur():
    """Un « ? » placé avant la case dans un <label> lui volait le clic : le texte ouvrait l'aide (1/1/2027)."""
    from pathlib import Path
    racine = Path(__file__).resolve().parents[2]
    fautifs = [f"{f.name}:{n}" for d in ("hub/hub", "kits", "site-essai", "charte/modeles") for f in (racine / d).rglob("*")
               if f.suffix in (".html", ".js") and "node_modules" not in f.parts
               for n, l in enumerate(f.read_text(encoding="utf-8").split("\n"), 1)
               for bloc in re.findall(r"<label\b.*?</label>", l) if re.search(r'class="q".*<input', bloc)]
    assert not fautifs, fautifs
