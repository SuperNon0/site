"""2.4 : erreurs de tous les sites regroupées, alerte en boucle, erreurs du hub."""

from __future__ import annotations

import time

from test_agents import X, brancher, sans_authentik, site  # noqa: F401


def test_regroupement_et_curseur(app, client, adm, membre, site):  # noqa: F811
    from hub.modules import erreurs
    t = time.time()
    with app.app_context():
        l = [{"t": t - 30, "message": "KeyError : 'id 12'", "chemin": "/api/x", "detail": "Traceback…", "version": "0.1.0"},
             {"t": t - 20, "message": "KeyError : 'id 57'", "chemin": "/api/x", "detail": "Traceback 2", "version": "0.1.0"},
             {"t": t - 10, "message": "RuntimeError : boum", "chemin": "/", "detail": "", "version": "0.1.0"}]
        assert erreurs.recevoir(site, l) == 3
        assert erreurs.recevoir(site, l) == 0          # déjà reçues : rien en double
    r = client.get("/panel/erreurs", headers=adm)
    assert r.status_code == 200
    html = r.data.decode()
    assert html.count('data-err="') == 2              # deux erreurs différentes
    assert "×2" in html and "Corriger avec Claude" in html and "Corrige cette erreur du site « Essai »" in html
    assert client.get("/panel/erreurs", headers=membre).status_code == 403
    # Marquer comme vu
    with app.app_context():
        from hub.db import get_db
        eid = get_db().execute("SELECT id FROM erreurs WHERE message LIKE 'Runtime%'").fetchone()["id"]
    assert client.post("/api/panel/erreurs/vu", json={"id": eid}, headers={**adm, **X}).get_json()["reste"] == 1
    assert client.get("/panel/erreurs", headers=adm).data.decode().count('data-err="') == 1
    assert client.get("/panel/erreurs?toutes=1", headers=adm).data.decode().count('data-err="') == 2
    assert client.post("/api/panel/erreurs/vu", json={"tout": True}, headers={**adm, **X}).get_json()["reste"] == 0
    # Une erreur vue qui revient redevient « pas vue »
    with app.app_context():
        erreurs.recevoir(site, [{"t": t, "message": "RuntimeError : boum", "chemin": "/"}])
    assert client.get("/panel/erreurs", headers=adm).data.decode().count('data-err="') == 1


def test_erreurs_en_boucle(app, site, monkeypatch):  # noqa: F811
    from hub.modules import agents, erreurs
    envoyees = []
    monkeypatch.setattr(agents, "_alerter", lambda type_, sid, msg, **v: envoyees.append((type_, sid)))
    t = time.time()
    with app.app_context():
        erreurs.recevoir(site, [{"t": t - 100 + i, "message": f"boum {i}"} for i in range(20)])
        assert envoyees == []                                   # 20 : pas encore
        erreurs.recevoir(site, [{"t": t - 50 + i, "message": "boum"} for i in range(5)])
        assert envoyees == [("site_erreurs_en_boucle", site)]
        erreurs.recevoir(site, [{"t": t - 10 + i, "message": "boum"} for i in range(5)])
        assert len(envoyees) == 1                               # une par heure au plus


def test_releve_par_le_hub(app, client, adm, site, sans_authentik, monkeypatch):  # noqa: F811
    from hub.modules import commun, erreurs
    brancher(client, adm, site)
    with app.app_context():
        from hub.db import get_db
        get_db().execute("UPDATE agents SET connecte = 1 WHERE site_id = ?", (site,))
        get_db().commit()
    appels = []

    def faux(sid, methode, chemin, corps=None, delai=6):
        appels.append((sid, chemin))
        return 200, {"ok": True, "erreurs": [{"t": time.time(), "message": "Erreur provoquée exprès", "chemin": "/api/essai/erreur"}]}
    monkeypatch.setattr(commun, "appeler_site", faux)
    with app.app_context():
        erreurs.relever()
        assert appels == [(site, "/api/commun/erreurs")]
        erreurs.relever()       # ensuite, seulement ce qui est arrivé depuis
        assert appels[1][1].startswith("/api/commun/erreurs?depuis=1") and len(appels) == 2
    assert "Erreur provoquée exprès" in client.get("/panel/erreurs", headers=adm).data.decode()


def test_erreur_du_hub_notee(app, client, adm):
    def boum():
        raise ValueError("panne du hub")
    app.add_url_rule("/api/boum-test", "boum", boum)
    r = client.get("/api/boum-test", headers=adm)
    assert r.status_code == 500 and "notée" in r.get_json()["message"]
    html = client.get("/panel/erreurs?site=0", headers=adm).data.decode()
    assert "ValueError : panne du hub" in html
