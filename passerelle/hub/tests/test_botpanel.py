"""Module à la carte BotPanel (modules qui se parlent, brique 3) : le site envoie par le hub, BotPanel agit
sur le site par le hub (signature vérifiée), le hub décrit ses propres notifications. Sans vrai BotPanel."""

from __future__ import annotations

import hashlib
import hmac
import json
import time

import pytest

from test_agents import X, brancher, site  # noqa: F401

SECRET = "secret-webhook-" + "w" * 30


@pytest.fixture()
def bp(app, monkeypatch):
    """BotPanel réglé, mais rien ne part : les envois et les créations sont notés."""
    from hub.modules import botpanel as M
    app.config["HUB"].BOTPANEL_URL = "http://botpanel.local:8080"
    app.config["HUB"].BOTPANEL_WEBHOOK_SECRET = SECRET
    envois, creees = [], []
    monkeypatch.setattr(M, "notifier", lambda slug, **v: envois.append((slug, v)) or True)
    monkeypatch.setattr(M, "slugs_existants", lambda frais=False: (["essai_tache_ajoutee", "autre_truc"], ""))
    M._envois.clear()
    return envois, creees


def site_h(jeton, **plus):
    return {"Authorization": f"Bearer {jeton}", **plus}


def test_le_site_envoie_par_le_hub(client, adm, site, bp):  # noqa: F811
    envois, _ = bp
    jeton = brancher(client, adm, site)
    r = client.post("/api/site/v1/botpanel/notifier", json={"slug": "essai_tache_ajoutee", "vars": {"titre": "Pain"}},
                    headers=site_h(jeton))
    assert r.status_code == 200, r.get_json()
    assert envois == [("essai_tache_ajoutee", {"titre": "Pain"})]
    # Un site ne parle que pour lui : le slug d'un autre site est refusé
    r = client.post("/api/site/v1/botpanel/notifier", json={"slug": "cine_film", "vars": {}}, headers=site_h(jeton))
    assert r.status_code == 422 and len(envois) == 1
    # Sans jeton du site : refusé
    assert client.post("/api/site/v1/botpanel/notifier", json={"slug": "essai_x"}).status_code == 401


def test_coupe_et_trop(app, client, adm, site, bp):  # noqa: F811
    envois, _ = bp
    jeton = brancher(client, adm, site)
    with app.app_context():
        from hub.db import get_db
        get_db().execute("INSERT INTO site_modules (site_id, module, actif, options) VALUES (?, 'botpanel', 0, '{}')", (site,))
        get_db().commit()
        from hub.modules import agents
        agents.get_db().execute("UPDATE agents SET etat = ? WHERE site_id = ?",
                                (json.dumps({"modules": ["botpanel"]}), site))
        agents.get_db().commit()
    r = client.post("/api/site/v1/botpanel/notifier", json={"slug": "essai_a", "vars": {}}, headers=site_h(jeton))
    assert r.status_code == 409 and not envois
    with app.app_context():
        from hub.db import get_db
        get_db().execute("UPDATE site_modules SET actif = 1 WHERE site_id = ?", (site,))
        get_db().commit()
    codes = [client.post("/api/site/v1/botpanel/notifier", json={"slug": "essai_a", "vars": {}},
                         headers=site_h(jeton)).status_code for _ in range(31)]
    assert codes[:30] == [200] * 30 and codes[30] == 429


def test_existe_et_pas_de_creation(client, adm, site, bp):  # noqa: F811
    """Le hub dit ce qui existe dans BotPanel, mais ne crée jamais de notification (Noë les crée lui-même)."""
    jeton = brancher(client, adm, site)
    assert client.get("/api/site/v1/botpanel/existe", headers=site_h(jeton)).get_json()["slugs"] == ["essai_tache_ajoutee"]
    noe = {"X-Passerelle-Pour": "noe@exemple.fr", "X-Passerelle-Groupes": "authentik Admins"}
    assert client.post("/api/site/v1/botpanel/creer", json={}, headers=site_h(jeton, **noe)).status_code in (404, 405)
    assert client.post("/api/notifications/creer", json={"slug": "site_en_panne"}, headers={**adm, **X}).status_code in (404, 405)


def signe(corps: bytes, secret=SECRET, decalage=0):
    ts = str(int(time.time()) + decalage)
    return {"X-BotPanel-Timestamp": ts, "Content-Type": "application/json",
            "X-BotPanel-Signature": "sha256=" + hmac.new(secret.encode(), ts.encode() + b"." + corps, hashlib.sha256).hexdigest()}


def test_action_par_webhook(client, adm, site, bp, monkeypatch):  # noqa: F811
    brancher(client, adm, site)
    from hub.modules import commun
    appels = []

    def faux_site(site_id, methode, chemin, corps=None, delai=6):
        appels.append((site_id, methode, chemin, corps))
        return 200, {"ok": True, "message": "✅ Tâche n° 3 faite."}
    monkeypatch.setattr(commun, "appeler_site", faux_site)
    corps = json.dumps({"event": "button_click", "user": {"name": "Noë"}, "vars": {"id": "3"},
                        "data": {"id": "3"}}).encode()
    url = "/api/botpanel/action/essai/tache_faite"
    assert client.post(url, data=corps, headers=signe(corps, secret="pas-le-bon")).status_code == 401
    assert client.post(url, data=corps, headers=signe(corps, decalage=-3600)).status_code == 401   # trop vieux
    r = client.post(url, data=corps, headers=signe(corps))
    assert r.status_code == 200 and r.get_json()["message"] == "✅ Tâche n° 3 faite."
    assert appels == [(site, "POST", "/api/commun/botpanel/action/tache_faite",
                       {"donnees": {"id": "3"}, "qui": "Discord : Noë"})]
    r = client.post("/api/botpanel/action/inconnu/tache_faite", data=corps, headers=signe(corps))
    assert r.status_code == 404 and len(appels) == 1


def test_notifications_du_hub(client, adm, bp, monkeypatch):
    from hub.modules import notifications as N
    monkeypatch.setattr(N, "slugs_existants", lambda frais=False: (["hub_demande"], ""))
    d = client.get("/api/notifications/fiches", headers=adm).get_json()
    slugs = [f["slug"] for f in d["notifications"]]
    assert slugs[0] == "hub_demande" and "site_en_panne" in slugs and len(slugs) == 8 and "sauvegarde_ratee" not in slugs
    demande = d["notifications"][0]
    assert {v["nom"] for v in demande["variables"]} >= {"nom_complet", "email", "id"}
    assert [b["donnees"].get("action") for b in demande["boutons"] if b.get("type") != "lien"] == ["accepter", "refuser"]
    assert d["existe"] == ["hub_demande"]


def test_boutons_du_panel(client, adm, site, bp):  # noqa: F811
    """« Redémarrer » d'une alerte : webhook signé → ordre pour l'agent du site (liste fermée)."""
    import json as _json
    jeton = brancher(client, adm, site)
    corps = _json.dumps({"data": {"site": str(site)}, "user": {"name": "noe"}}).encode()
    assert client.post("/api/botpanel/panel/redemarrer", data=corps, headers=signe(corps, secret="faux")).status_code == 401
    assert client.post("/api/botpanel/panel/supprimer", data=corps, headers=signe(corps)).status_code == 404
    r = client.post("/api/botpanel/panel/redemarrer", data=corps, headers=signe(corps))
    assert r.status_code == 200 and r.get_json()["ok"], r.get_json()
    from test_agents import bat
    o = bat(client, jeton).get_json()["ordres"]
    assert [x["action"] for x in o if x["action"] != "chercher_maj"] == ["redemarrer"]
    autre = _json.dumps({"data": {"site": "999"}}).encode()
    assert client.post("/api/botpanel/panel/redemarrer", data=autre, headers=signe(autre)).get_json()["ok"] is False


def test_fiches_du_hub_avec_champs_et_boutons(client, adm):
    d = client.get("/api/notifications/fiches", headers=adm).get_json()
    panne = next(n for n in d["notifications"] if n["slug"] == "site_en_panne")
    assert [c["nom"] for c in panne["champs"]] == ["Problème", "Depuis", "Adresse"]
    assert panne["boutons"][0]["url"].endswith("/api/botpanel/panel/redemarrer")
    assert panne["boutons"][0]["donnees"] == {"site": "{var:site_id}"}
    assert {b.get("type") for b in panne["boutons"][1:]} == {"lien"}


def test_heures_lisibles_dans_les_alertes(app, monkeypatch):
    """Les dates partent à l'heure de Paris, lisibles, avec la durée : jamais « 2026-12-10T14:41:59+00:00 »."""
    from datetime import datetime, timedelta, timezone
    from hub import duree_fr, heure_fr
    from hub.modules import alertes as A
    maintenant = datetime(2026, 12, 10, 15, 0, tzinfo=timezone.utc)
    assert heure_fr("2026-12-10T14:41:59+00:00", maintenant) == "aujourd'hui à 15 h 41"
    assert heure_fr("2026-12-09 22:30:00", maintenant) == "hier à 23 h 30"
    assert heure_fr("2026-12-01 08:05:00", maintenant) == "1 déc. à 9 h 05"
    assert duree_fr("2026-12-10T14:41:00+00:00", maintenant) == "19 min"
    assert duree_fr("2026-12-10T13:20:00+00:00", maintenant) == "1 h 40"
    envois = []
    monkeypatch.setattr(A, "notifier", lambda slug, **v: envois.append(v) or True)
    il_y_a = (datetime.now(timezone.utc) - timedelta(minutes=25)).isoformat(timespec="seconds")
    with app.app_context():
        A.alerter("site_retabli", None, "Bot Panel", "De nouveau en ligne.", depuis=il_y_a)
    v = envois[-1]
    assert "T" not in v["depuis"] and " h " in v["depuis"] and v["duree"] in ("25 min", "24 min", "26 min")
