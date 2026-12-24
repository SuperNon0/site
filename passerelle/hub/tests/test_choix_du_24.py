"""Les nouveautés choisies par Noë le 24/12/2026 : accueil, barre du bas, surveillance, disques, lire avant d'installer,
« Corriger avec Claude »."""

from __future__ import annotations

import json
import time
from datetime import datetime
from zoneinfo import ZoneInfo

import pytest

from test_agents import X, bat, brancher, sans_authentik, site  # noqa: F401 — fixtures partagées
from test_panel import proxmox_regle  # noqa: F401


@pytest.fixture()
def db(app):
    from hub.db import get_db
    with app.app_context():
        yield get_db()


@pytest.fixture()
def client(app):
    """« db » garde un contexte ouvert : sans contexte neuf, chaque demande reprendrait la personne d'avant (flask.g)."""
    vrai = app.test_client()
    ouvrir = vrai.open

    def neuf(*a, **k):
        with app.app_context():
            return ouvrir(*a, **k)
    vrai.open = neuf
    return vrai


def _releve(db, sid, etat="ok", **k):  # noqa: F811
    v = {"etat": etat, "depuis": "2026-12-24T01:00:00+00:00", "releve_le": datetime.now(ZoneInfo("UTC")).isoformat(timespec="seconds"),
         "lent_depuis": "", **k}
    db.execute("INSERT OR REPLACE INTO surveillance (site_id, etat, depuis, releve_le, lent_depuis) VALUES (?, ?, ?, ?, ?)",
               (sid, v["etat"], v["depuis"], v["releve_le"], v["lent_depuis"]))
    db.commit()


# ------------------------------------------------------------------ accueil
def test_tout_va_bien(client, adm, membre, site, db):  # noqa: F811
    page = lambda h=adm: client.get("/", headers=h).get_data(as_text=True)  # noqa: E731
    assert "acc-etat" not in page()                       # rien de surveillé : rien d'affirmé
    _releve(db, site)
    assert "Tout va bien, 1 site en ligne" in page()
    assert "acc-etat" not in page(membre)                 # l'état des sites, c'est pour Noë
    _releve(db, site, "panne")
    html = page()
    assert "Essai ne répond plus depuis" in html and f'class="acc-etat err" href="/panel/sites/{site}"' in html
    _releve(db, site, lent_depuis="2026-12-24T01:00:00+00:00")
    assert "Essai est lent depuis" in page()
    _releve(db, site, releve_le="2026-12-20T01:00:00+00:00")
    assert "Sites pas vérifiés depuis" in page()          # surveillance arrêtée : surtout pas « tout va bien »


def test_preferes_et_derniers_ouverts(client, adm, membre, site, db):  # noqa: F811
    for i, nom in enumerate(("Ciné", "Jeux", "Secret"), 1):
        db.execute("INSERT INTO sites (nom, sous_domaine, cible, lien, type, acces) VALUES (?, ?, ?, ?, 'protege', ?)",
                   (nom, f"s{i}", f"http://1.2.3.{i}:1", f"https://s{i}.super-nono.cc", "admins" if nom == "Secret" else "tous"))
    db.commit()
    ids = {r["nom"]: r["id"] for r in db.execute("SELECT id, nom FROM sites")}
    put = lambda l, h: client.put("/api/accueil/preferes", json={"ids": l}, headers={**h, **X})  # noqa: E731
    assert put([ids["Jeux"], ids["Essai"]], adm).status_code == 200
    html = client.get("/", headers=adm).get_data(as_text=True)
    assert f'data-preferes="{ids["Jeux"]},{ids["Essai"]}"' in html and "Derniers ouverts" not in html
    assert client.post("/api/accueil/ouvert", json={"id": ids["Ciné"]}, headers={**adm, **X}).status_code == 200
    assert client.post("/api/accueil/ouvert", json={"id": ids["Jeux"]}, headers={**adm, **X}).status_code == 200
    html = client.get("/", headers=adm).get_data(as_text=True)
    derniers = html.split("Derniers ouverts")[1].split("liste-sites")[0]
    assert "Ciné" in derniers and "Jeux" not in derniers          # déjà dans les préférés : pas deux fois
    # Chacun les siens, et jamais un site qu'on ne peut pas ouvrir.
    assert 'data-preferes=""' in client.get("/", headers=membre).get_data(as_text=True)
    assert put([ids["Secret"]], membre).status_code == 422
    assert client.post("/api/accueil/ouvert", json={"id": ids["Secret"]}, headers={**membre, **X}).status_code == 422
    for faux in ("1", None, [True], [999]):
        assert client.put("/api/accueil/preferes", json={"ids": faux}, headers={**adm, **X}).status_code == 422
    assert client.put("/api/accueil/preferes", json={"ids": []}, headers=adm).status_code in (400, 403)      # sans X-Hub


# ------------------------------------------------------------------ barre du bas
def _barre(html):
    return html.split('class="tabbar"')[1].split("</nav>")[0]


def test_ma_barre_du_hub(client, adm, membre):
    lire = lambda h: _barre(client.get("/", headers=h).get_data(as_text=True))  # noqa: E731
    origine, ami = lire(adm), lire(membre)
    assert "/admin/journal" not in origine
    d = json.loads(client.get("/parametres", headers=adm).get_data(as_text=True).split('id="barre-donnees">')[1].split("</script>")[0])
    possibles = [p["id"] for p in d["pages"]]
    assert set(d["origine"]) <= set(possibles) and "parametres" in possibles
    choix = ["parametres", "journal", d["origine"][0]]
    assert set(choix) <= set(possibles)
    assert client.put("/api/barre", json={"pages": choix}, headers={**adm, **X}).status_code == 200
    barre = _barre(client.get("/", headers=adm).get_data(as_text=True))
    assert barre.index("/parametres") < barre.index("journal") and barre.count("<a ") == 3 and "Plus" in barre
    assert lire(membre) == ami                            # chacun la sienne
    assert client.put("/api/barre", json={"pages": ["a", "b", "c", "d", "e"]}, headers={**adm, **X}).status_code == 422
    assert client.put("/api/barre", json={"pages": ["a", "a"]}, headers={**adm, **X}).status_code == 422
    client.put("/api/barre", json={"pages": ["page_disparue"]}, headers={**adm, **X})
    assert _barre(client.get("/", headers=adm).get_data(as_text=True)).count("<a ") >= 3    # jamais une barre vide
    client.put("/api/barre", json={"pages": []}, headers={**adm, **X})
    assert lire(adm) == origine


def test_barre_d_un_site_par_le_relais(client, adm, site, sans_authentik):  # noqa: F811
    p = {"Authorization": f"Bearer {brancher(client, adm, site)}", "X-Passerelle-Pour": "noe@exemple.fr"}
    lire = lambda: client.get("/api/site/v1/apparence", headers=p).get_json()  # noqa: E731
    client.put("/api/site/v1/apparence", json={"accent": "rose", "theme": "sombre", "t": 10}, headers=p)
    assert lire()["barre"] is None
    assert client.put("/api/site/v1/apparence", json={"barre": {"pages": ["films", "/stats"], "t": 5}}, headers=p).status_code == 200
    assert lire()["barre"] == {"pages": ["films", "/stats"], "t": 5} and lire()["apparence"]["accent"] == "rose"
    client.put("/api/site/v1/apparence", json={"barre": {"pages": ["vieux"], "t": 2}}, headers=p)      # plus ancien : ignoré
    assert lire()["barre"]["pages"] == ["films", "/stats"]
    assert client.put("/api/site/v1/apparence", json={"barre": "x"}, headers=p).status_code == 422
    ami = {**p, "X-Passerelle-Pour": "ami@exemple.fr"}
    assert client.get("/api/site/v1/apparence", headers=ami).get_json()["barre"] is None


# ------------------------------------------------------------------ mes alertes, site lent
def _alertes(db):
    return [(a["type"], a["site"], a["raison"]) for a in db.execute("SELECT * FROM alertes ORDER BY id")]


def test_mes_alertes(app, client, adm, membre, db, monkeypatch):
    from hub.modules.alertes import seuils
    put = lambda d, h=adm: client.put("/api/alertes/seuils", json=d, headers={**h, **X}).status_code  # noqa: E731
    assert seuils.lire() == seuils.DEFAUT
    assert put({"disque": "10", "panne": "5"}) == 200 and put({"disque": "10"}, membre) == 403
    assert put({"disque": "12"}) == 422 and put({}) == 422 and put({"nuit": "oui", "nuit_de": "8", "nuit_a": "8"}) == 422
    r = client.get("/parametres", headers=adm).get_data(as_text=True)
    assert "Mes alertes" in r
    from hub.db import get_db
    assert get_db().execute("SELECT COUNT(*) FROM reglages WHERE cle LIKE 'ALERTE_%'").fetchone()[0]
    h = lambda n: datetime(2026, 12, 24, n, 30, tzinfo=ZoneInfo("Europe/Paris"))  # noqa: E731
    assert not seuils.silence("site_lent", h(23))         # pas de silence tant qu'il n'est pas choisi
    put({"nuit": "oui", "nuit_de": "22", "nuit_a": "8"})
    assert [seuils.silence("site_lent", h(x)) for x in (21, 22, 3, 7, 8)] == [False, True, True, True, False]
    assert not seuils.silence("site_en_panne", h(3))      # un site coupé réveille toujours


def test_retenue_la_nuit_envoyee_le_matin(app, client, adm, site, db, monkeypatch):  # noqa: F811
    from hub.modules import alertes as A
    monkeypatch.setattr(A, "slugs_existants", lambda frais=False: (["site_lent", "disque_fatigue"], ""))
    partis = []
    monkeypatch.setattr(A, "notifier", lambda *a, **k: partis.append(a[1] if len(a) > 1 else a) or True)
    nuit = [True]
    monkeypatch.setattr(A.seuils, "silence", lambda t, m=None: nuit[0] and t not in A.seuils.GRAVES)
    A.alerter("site_lent", site, "Essai", "lent")
    A.alerter("disque_fatigue", None, "Le serveur", "fatigué")
    assert not partis and {a[2] for a in _alertes(db)} == {A.RETENUE}
    db.execute("UPDATE alertes SET quand = datetime('now', '-3 hours')")
    _releve(db, site)          # le site va de nouveau bien le matin
    nuit[0] = False
    A.renvoyer()
    assert len(partis) == 1 and dict((a[0], a[2]) for a in _alertes(db))["site_lent"] == A.PERIMEE


def _mesures(db, sid, ms, depuis_min, jusqua_min, pas=1):  # noqa: F811
    db.executemany("INSERT INTO mesures (site_id, quand, ok_n, ms_total) VALUES (?, datetime('now', ?), 1, ?)",
                   [(sid, f"-{m} minutes", ms) for m in range(jusqua_min, depuis_min, pas)])
    db.commit()


def test_site_lent_une_alerte_par_episode(app, site, db, monkeypatch):  # noqa: F811
    from hub.modules import disponibilite as D
    from hub.modules.statut import surveillance as S
    monkeypatch.setattr(D, "_HABITUEL", {})
    s = db.execute("SELECT * FROM sites WHERE id = ?", (site,)).fetchall()
    _releve(db, site)
    _mesures(db, site, 1200, 9, 0)
    S._lenteurs(s, "3")
    assert not _alertes(db)                               # pas encore d'habitude connue : silence
    D._HABITUEL.clear()
    _mesures(db, site, 100, 3 * 1440, 70, 10)
    S._lenteurs(s, "non")
    assert not _alertes(db)
    S._lenteurs(s, "3"); S._lenteurs(s, "3")  # noqa: E702
    assert [a[0] for a in _alertes(db)] == ["site_lent"] and S.etats(db)[site]["habituel"] == 100
    db.execute("UPDATE mesures SET ms_total = 110 WHERE ms_total = 1200")
    db.commit()
    S._lenteurs(s, "3")
    assert S.etats(db)[site]["lent_depuis"] == "" and len(_alertes(db)) == 1
    db.execute("UPDATE mesures SET ms_total = 350 WHERE ms_total = 110")
    db.commit()
    S._lenteurs(s, "3")                                   # 3 fois plus, mais 250 ms d'écart : ne se voit pas
    assert len(_alertes(db)) == 1


def test_tous_lents_une_seule_alerte(app, site, db, monkeypatch):  # noqa: F811
    from hub.modules import disponibilite as D
    from hub.modules.statut import surveillance as S
    monkeypatch.setattr(D, "_HABITUEL", {})
    for i in range(3):
        db.execute("INSERT INTO sites (nom, sous_domaine, cible, lien, type) VALUES (?, ?, 'http://1.2.3.4:1', 'https://x', 'protege')", (f"S{i}", f"s{i}"))
    sites = db.execute("SELECT * FROM sites").fetchall()
    for s in sites:
        _releve(db, s["id"])
        _mesures(db, s["id"], 2000, 9, 0)
        _mesures(db, s["id"], 100, 3 * 1440, 70, 20)
    S._lenteurs(sites, "3")
    assert [(a[0], a[1]) for a in _alertes(db)] == [("site_lent", "Le serveur")]


def test_courbe_du_temps_de_reponse(client, adm, membre, site, db):  # noqa: F811
    _mesures(db, site, 80, 60, 0)
    u = f"/api/panel/sites/{site}/reponse"
    d = client.get(u, headers=adm).get_json()
    assert 5 <= len(d["points"]) <= 8 and all(p[1] == 80 for p in d["points"]) and d["habituel"] is None
    assert client.get(u + "?p=30j", headers=adm).status_code == 200
    assert client.get(u + "?p=an", headers=adm).status_code == 422 and client.get(u, headers=membre).status_code == 403


# ------------------------------------------------------------------ machines et disques
class FauxProxmox:
    def __init__(self, **k):
        self.d = {"devpath": "/dev/sda", "serial": "ABC", "model": "Crucial", "type": "ssd", "size": 10**12, "health": "PASSED", "wearout": 88, **k}
        self.erreurs = "0"

    def noeuds(self):
        return ["pve"]

    def disques(self, noeud):
        return [self.d]

    def smart(self, noeud, chemin):
        return {"type": "ata", "attributes": [{"id": "5", "raw": self.erreurs}, {"id": "9", "raw": "4000"}]}


def test_sante_des_disques(app, client, adm, db):
    from hub.modules import machines as M
    px = FauxProxmox()
    M.relever_disques(px)
    assert not _alertes(db) and M.disques()[0]["problemes"] == []
    px.d["wearout"], px.erreurs = 18, "3"
    M.relever_disques(px); M.relever_disques(px)  # noqa: E702
    a = db.execute("SELECT * FROM alertes").fetchall()
    assert len(a) == 1 and "18 % de vie" in a[0]["message"] and "3 erreurs au total" in a[0]["message"]
    px.d["wearout"] = 9
    M.relever_disques(px)
    px.d["health"] = "FAILED"
    M.relever_disques(px); M.relever_disques(px)  # noqa: E702
    assert [r[0] for r in db.execute("SELECT type FROM alertes ORDER BY id")] == ["disque_fatigue", "disque_fatigue", "disque_urgence"]
    assert len(_alertes(db)) == 3                         # un palier, puis « mauvais état » : jamais deux fois
    px.d.update(wearout="N/A", health="UNKNOWN", serial="NEUF")
    px.erreurs = "0"
    M.relever_disques(px)
    assert len(_alertes(db)) == 3 and len(M.disques()) == 1      # disque remplacé : reparti de zéro


def test_page_machines(client, adm, membre, proxmox_regle):  # noqa: F811
    assert client.get("/panel/machines", headers=membre).status_code == 403
    assert "PasserelleLecture" not in client.get("/panel/machines", headers=membre).get_data(as_text=True)
    assert client.get("/panel/machines", headers=adm).status_code == 200
    d = client.get("/api/panel/machines", headers=adm).get_json()["machines"]
    assert {m["nom"] for m in d} == {"passerelle", "essai", "windows"} and d[-1]["nom"] == "windows"
    for u in ("pve/lxc/115/courbes?p=an", "pve/autre/115/courbes", "pve;rm/lxc/115/courbes"):
        assert client.get(f"/api/panel/machines/{u}", headers=adm).status_code == 422


def test_droit_des_disques_a_donner(client, adm, db, proxmox_regle, monkeypatch):  # noqa: F811
    from hub.modules import machines as M
    monkeypatch.setattr(M.Client, "noeuds", lambda self: ["pve"])

    def refuse(self, noeud):
        raise M.ProxmoxDroit("droit")
    monkeypatch.setattr(M.Client, "disques", refuse)
    h = client.post("/api/panel/machines/disques", headers={**adm, **X}).get_json()["html"]
    assert "pveum role add PasserelleLecture" in h and "--users hub@pve " in h and "Sys.Audit" in h


# ------------------------------------------------------------------ lire avant d'installer
def test_quoi_de_neuf_avant_d_installer(app, client, adm, site, sans_authentik):  # noqa: F811
    jeton = brancher(client, adm, site)
    client.post(f"/api/panel/sites/{site}/ordres", json={"action": "chercher_maj"}, headers={**adm, **X})
    o = [x for x in bat(client, jeton).get_json()["ordres"] if x["action"] == "chercher_maj"][0]
    notes = [{"version": f"2.{i}.0", "titre": "T" * 900, "points": ["é" * 400] * 4} for i in range(12)]
    bat(client, jeton, resultats=[{"ordre": o["id"], "etat": "fini", "resultat":
        {"nombre": 2, "version": "2.0.0", "commits": ["fix: truc"], "notes": notes}}])
    d = client.get(f"/api/panel/sites/{site}/maj", headers=adm).get_json()["dispo"]
    assert d["nombre"] == 2 and len(d["notes"]) == 8 and d["notes"][0]["version"] == "2.0.0" and len(d["notes"][0]["points"][0]) == 300
    tout = client.get("/api/panel/tout", headers=adm).get_json()["sites"]
    assert [s["nom"] for s in tout] == ["Essai"] and tout[0]["notes"]


# ------------------------------------------------------------------ corriger avec Claude
def test_corriger_avec_claude(client, adm, site, db):  # noqa: F811
    from hub.modules import erreurs
    t = time.time()
    erreurs.recevoir(site, [{"t": t - 60, "message": "OSError : disque plein", "chemin": "/x"}])
    db.execute("INSERT INTO ordres (site_id, action, etat, cree_le) VALUES (?, 'mettre_a_jour', 'fini', datetime('now', '-5 minutes'))", (site,))
    db.execute("INSERT INTO ordres (site_id, action, etat, cree_le) VALUES (?, 'mettre_a_jour', 'fini', datetime('now', '-3 hours'))", (site,))
    db.commit()
    detail = ("Traceback\n  GET https://nono:motdepasse9@api.exemple.fr/x\n  Authorization: Bearer abcdef123456\n"
              "  {'password': 'azerty99', 'page': 3}\n  API_KEY=sk-123456789 suite\n  article: chocolat PASSERELLE_CLE=zzzz9999")
    erreurs.recevoir(site, [{"t": t, "message": "KeyError : 'id'", "chemin": "/api/films", "detail": detail, "version": "3.1.0"}])
    e = db.execute("SELECT * FROM erreurs WHERE message LIKE 'KeyError%'").fetchone()
    txt = erreurs._texte_claude(e, "Essai")
    assert "« Essai », version 3.1.0" in txt and "KeyError : 'id'" in txt and "/api/films" in txt
    assert txt.count("Mise à jour") == 1 and "autre erreur : OSError : disque plein" in txt
    for secret in ("motdepasse9", "abcdef123456", "azerty99", "sk-123456789", "zzzz9999"):
        assert secret not in txt, txt
    assert "'page': 3" in txt and "suite" in txt and "article: chocolat" in txt
    html = client.get("/panel/erreurs", headers=adm).get_data(as_text=True)
    assert "Corriger avec Claude" in html
