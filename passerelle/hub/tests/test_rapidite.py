"""Pages rapides et base jamais bloquée (22/12/2026) : ce qui a été mesuré lent ne doit pas revenir."""

from __future__ import annotations

import re
import sqlite3
import threading
import time
from pathlib import Path

import pytest

from conftest import entetes
from test_agents import bat, brancher, site  # noqa: F401 — fixtures partagées

HUB = Path(__file__).resolve().parent.parent / "hub"


def _occuper(app):
    """Une autre connexion écrit et ne rend pas la main : la base est « locked »."""
    db = sqlite3.connect(Path(app.config["HUB"].DATA_DIR) / "hub.db", timeout=1, isolation_level=None)
    db.execute("BEGIN IMMEDIATE")
    return db


def _agent(app, sid):
    from hub.db import get_db
    with app.app_context():
        return dict(get_db().execute("SELECT * FROM agents WHERE site_id = ?", (sid,)).fetchone())


# ------------------------------------------------------------------ base
def test_une_ecriture_n_attend_pas_le_disque(app):
    from hub.db import get_db
    with app.app_context():
        assert get_db().execute("PRAGMA synchronous").fetchone()[0] == 1       # NORMAL
        assert get_db().execute("PRAGMA journal_mode").fetchone()[0] == "wal"
    # Une connexion reste ouverte : le journal de la base n'est pas effacé et refait à chaque demande.
    assert (Path(app.config["HUB"].DATA_DIR) / "hub.db-wal").exists()


def test_battement_sans_nouveaute_n_ecrit_rien(app, client, adm, site):  # noqa: F811
    jeton = brancher(client, adm, site)
    bat(client, jeton, etat={"version": "1.0"})
    assert _agent(app, site)["connecte"] == 1
    autre = _occuper(app)
    try:
        t0 = time.monotonic()
        assert bat(client, jeton, etat={"version": "1.0"}).status_code == 200    # même base occupée
        assert time.monotonic() - t0 < 1
    finally:
        autre.execute("ROLLBACK")
        autre.close()


def test_battement_quand_la_base_est_occupee(app, client, adm, site, monkeypatch):  # noqa: F811
    """Du neuf à écrire et une base bloquée : réponse courte « réessaie », pas 15 s d'attente ni une erreur du hub."""
    from hub.modules import agents
    vraie = agents.attente_courte
    monkeypatch.setattr(agents, "attente_courte", lambda _s: vraie(0.2))
    jeton = brancher(client, adm, site)
    autre = _occuper(app)
    try:
        assert bat(client, jeton, etat={"version": "2.0"}).status_code == 503
    finally:
        autre.execute("ROLLBACK")
        autre.close()
    from hub.db import get_db
    with app.app_context():
        assert get_db().execute("SELECT COUNT(*) FROM erreurs").fetchone()[0] == 0
    assert bat(client, jeton, etat={"version": "2.0"}).status_code == 200
    assert '"2.0"' in _agent(app, site)["etat"]


def test_battement_garde_l_heure_a_jour(app, client, adm, site):  # noqa: F811
    from hub.db import get_db
    jeton = brancher(client, adm, site)
    bat(client, jeton)
    with app.app_context():
        get_db().execute("UPDATE agents SET vu_le = datetime('now', '-20 seconds')")
        get_db().commit()
    vieux = _agent(app, site)["vu_le"]
    bat(client, jeton)
    assert _agent(app, site)["vu_le"] > vieux


def test_page_sites_n_attend_pas_la_base(app, client, adm, site):  # noqa: F811
    bat(client, brancher(client, adm, site))
    autre = _occuper(app)
    try:
        t0 = time.monotonic()
        assert client.get("/panel", headers=adm).status_code == 200
        assert client.get("/panel/nouveautes", headers=adm).status_code == 200
        assert time.monotonic() - t0 < 2
    finally:
        autre.execute("ROLLBACK")
        autre.close()


def test_une_erreur_ne_garde_pas_une_ecriture_a_moitie(app, client, adm):
    from hub.db import get_db

    def casse():
        get_db().execute("INSERT INTO reglages (cle, valeur) VALUES ('A_MOITIE', '1')")
        raise ValueError("cassé")
    app.config["PROPAGATE_EXCEPTIONS"] = False
    app.add_url_rule("/api/essai-casse", view_func=casse)
    assert client.get("/api/essai-casse", headers=adm).status_code == 500
    with app.app_context():
        assert not get_db().execute("SELECT 1 FROM reglages WHERE cle = 'A_MOITIE'").fetchone()
        assert get_db().execute("SELECT COUNT(*) FROM erreurs").fetchone()[0] == 1


# ------------------------------------------------------------------ sites relevés en même temps
class Lent:
    """Répond tout de suite, sauf le site dont l'adresse contient « muet »."""
    def __init__(self, bloque):
        self.bloque = bloque

    def get(self, url, **_k):
        if "muet" in url:
            self.bloque.wait(10)

        class R:
            status_code = 200

            @staticmethod
            def json():
                return {"ok": True}
        return R()


@pytest.fixture()
def trois_sites(app):
    from hub.db import get_db
    with app.app_context():
        db = get_db()
        for nom in ("a", "muet", "z"):
            db.execute("INSERT INTO sites (nom, sous_domaine, cible, lien, type) VALUES (?, ?, ?, '', 'protege')",
                       (nom, nom, f"http://{nom}:80"))
        db.commit()


def test_un_site_muet_ne_bloque_pas_les_autres(app, trois_sites, monkeypatch):
    from hub.db import get_db
    from hub.modules.statut import surveillance as S
    monkeypatch.setattr(S, "DELAI_S", 0.5)
    bloque = threading.Event()
    with app.app_context():
        t0 = time.monotonic()
        S.relever_tout(app, Lent(bloque))
        assert time.monotonic() - t0 < 3
        bloque.set()
        etats = {r["nom"]: r for r in get_db().execute(
            "SELECT s.nom, v.etat, v.echecs, v.detail FROM sites s JOIN surveillance v ON v.site_id = s.id")}
    assert etats["a"]["etat"] == etats["z"]["etat"] == "ok"
    assert etats["muet"]["echecs"] == 1 and "délai" in etats["muet"]["detail"]


def test_releve_rapide_ne_decide_jamais_d_une_panne(app, trois_sites, monkeypatch):
    from hub.db import get_db
    from hub.modules.statut import surveillance as S
    monkeypatch.setattr(S, "RAPIDE_DELAI_S", 0.2)
    bloque = threading.Event()
    with app.app_context():
        db = get_db()
        db.execute("INSERT INTO surveillance (site_id, etat, releve_le) SELECT id, 'ok', '2026-12-22T08:00:00+00:00' FROM sites")
        db.commit()
        assert S.relever_vite(Lent(bloque)) == 2
        bloque.set()
        r = {x["nom"]: x for x in db.execute("SELECT s.nom, v.* FROM sites s JOIN surveillance v ON v.site_id = s.id")}
        assert r["muet"]["etat"] == "ok" and r["muet"]["echecs"] == 0 and r["muet"]["releve_le"].startswith("2026-12-22T08")
        assert r["a"]["releve_le"] > r["muet"]["releve_le"]
        assert S.relever_vite(Lent(bloque)) == 1         # les autres viennent d'être relevés : seul « muet » est redemandé
        assert db.execute("SELECT COUNT(*) FROM alertes").fetchone()[0] == 0


def test_carte_dit_l_heure_du_releve(app, client, adm, site):  # noqa: F811
    from hub.db import get_db
    bat(client, brancher(client, adm, site), etat={"version": "1.0"})
    with app.app_context():
        get_db().execute("INSERT INTO surveillance (site_id, etat, releve_le, ms) VALUES (?, 'ok', '2026-12-08T10:00:00+00:00', 12)", (site,))
        get_db().commit()
    html = client.get("/api/panel/cartes", headers=adm).get_json()["html"]
    assert re.search(r"Relevé : <time>8 déc\. .*à 11 h 00</time>", html)
    with app.app_context():       # agent muet : ce que montre la carte date de son dernier battement
        get_db().execute("UPDATE agents SET connecte = 0, vu_le = '2026-12-07 09:30:00'")
        get_db().commit()
    html = client.get("/api/panel/cartes", headers=adm).get_json()["html"]
    assert re.search(r"Dernier état connu : <time>7 déc\. .*à 10 h 30</time>", html)


def test_demandes_n_attend_pas_authentik(app, client, adm, monkeypatch):
    from hub.modules.demandes import logique
    monkeypatch.setattr(logique, "ak", lambda *_a: pytest.fail("la page ne doit pas appeler Authentik"))
    from hub.db import get_db
    with app.app_context():
        get_db().execute("INSERT INTO demandes (email, prenom, nom, statut, jeton_suivi) VALUES ('a@b.fr', 'A', 'B', 'acceptee', 'j')")
        get_db().commit()
    assert client.get("/admin/demandes", headers=adm).status_code == 200


# ------------------------------------------------------------------ changer de page sans recharger
def test_aucune_page_n_est_gardee(client, adm):
    for p in ("/", "/panel", "/parametres", "/panel/nouveautes"):
        r = client.get(p, headers=adm)
        assert r.status_code == 200 and r.headers["Cache-Control"] == "no-store", p
        assert "/static/naviguer.js" in r.get_data(as_text=True)


def test_droits_verifies_a_chaque_page(client, adm):
    """Une page demandée par naviguer.js est une demande comme une autre : mêmes contrôles."""
    assert client.get("/panel", headers=adm).status_code == 200
    assert client.get("/panel", headers=entetes("ami@exemple.fr", admin=False)).status_code == 403
    assert client.get("/panel", headers=entetes(cle="fausse")).status_code in (401, 403)


def test_modules_suivent_le_changement_de_page():
    """Ce qui est posé hors de la page dans Hub.pret doublerait à chaque changement de page : Hub.ecouter / Hub.chaque.
    Et on ne recharge plus toute la page après une action : Hub.recharger / Hub.aller."""
    for f in HUB.glob("modules/*/static/*.js"):
        if f.stem in ("telephone", "hote"):       # pages à part, toujours chargées en entier
            continue
        texte = f.read_text(encoding="utf-8")
        assert "location.reload()" not in texte and not re.search(r"location\.href = ", texte), f.name
        assert "setInterval(" not in texte, f.name
        if texte.lstrip().split("*/", 1)[-1].lstrip().startswith("Hub.pret("):
            assert not re.search(r"(document|window)\.addEventListener|^\s*addEventListener", texte, re.M), f.name


def test_icones_demandees_en_meme_temps(app):
    """Après une mise à jour, l'ordinateur et le téléphone demandent la même icône au même moment, et elle n'est pas encore
    dessinée : l'une des deux demandes finissait en erreur 500 (27/12/2026)."""
    import shutil
    from concurrent.futures import ThreadPoolExecutor
    from pathlib import Path

    from hub import marque
    from hub.modules.telephone import icones
    cfg = app.config["HUB"]
    for dessiner, nom in ((marque.chemin, "icone-192"), (icones.chemin, "192")):
        for dossier in ("marque", "telephone"):
            shutil.rmtree(Path(cfg.DATA_DIR) / dossier, ignore_errors=True)
        with ThreadPoolExecutor(8) as fils:
            chemins = list(fils.map(lambda _: dessiner(cfg, nom), range(8)))
        assert all(Path(p).stat().st_size > 300 for p in chemins)
