"""Réparer : le hub ne demande que des actions connues et mesurées ; le script ne fait rien au moindre doute."""

from __future__ import annotations

import importlib.util
import json
import os
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
from test_agents import site  # noqa: F401

MAJ = Path(__file__).resolve().parents[2] / "maj"


# ------------------------------------------------------------------ côté hub
@pytest.fixture()
def d(tmp_path):
    p = tmp_path / "reparer"
    p.mkdir()
    (p / "service").touch()
    return p


def _apercu(d, ident="m1", age_min=0, **plus):
    quand = (datetime.now(timezone.utc) - timedelta(minutes=age_min)).isoformat()
    (d / "apercu.json").write_text(json.dumps({
        "id": ident, "quand": quand, "disque": {"total": 100, "libre": 20, "utilise": 80},
        "postes": [{"id": "base", "taille": 5}],
        "actions": [{"id": "images", "utile": True, "gain": 9, "au_plus": True}, {"id": "cache", "utile": False, "gain": 0},
                    {"id": "base", "utile": True, "gain": 7, "bloque": True}, {"id": "inconnue", "utile": True, "gain": 1}],
        **plus}))


def _lancer(client, h, **corps):
    return client.post("/api/reparer/lancer", headers={**h, "X-Hub": "1"}, json=corps)


def test_reserve_aux_admins(client, membre, d):
    h = {**membre, "X-Hub": "1"}
    assert client.get("/api/reparer", headers=h).status_code == 403
    assert client.post("/api/reparer/regarder", headers=h).status_code == 403
    assert _lancer(client, membre, apercu="m1", actions=["images"]).status_code == 403


def test_montre_seulement_ce_qui_est_utile_et_connu(client, adm, d):
    _apercu(d)
    e = client.get("/api/reparer", headers=adm).get_json()
    assert [a["id"] for a in e["apercu"]["actions"]] == ["images", "base"]
    assert all(a["aide"] for a in e["apercu"]["actions"])


def test_lancer_ce_qui_est_montre(client, adm, d):
    _apercu(d)
    assert _lancer(client, adm, apercu="m1", actions=["images"]).status_code == 200
    dem = json.loads((d / "demande").read_text())
    assert dem["quoi"] == "reparer" and dem["actions"] == ["images"]
    assert client.get("/api/reparer", headers=adm).get_json()["phase"] == "menage"
    assert _lancer(client, adm, apercu="m1", actions=["images"]).status_code == 409        # pas deux à la fois
    assert client.post("/api/maj/lancer", headers={**adm, "X-Hub": "1"}).status_code == 409  # ni une mise à jour


@pytest.mark.parametrize("corps, code", [
    ({"apercu": "m1", "actions": ["cache"]}, 422),             # rien à y gagner : pas proposée
    ({"apercu": "m1", "actions": ["base"]}, 422),              # bloquée : pas assez de place
    ({"apercu": "m1", "actions": ["images", "rm -rf /"]}, 422),
    ({"apercu": "m1", "actions": []}, 422),
    ({"apercu": "m1", "actions": "images"}, 422),
    ({"apercu": "vieux", "actions": ["images"]}, 409),
    ({"actions": ["images"]}, 409),
])
def test_refus(client, adm, d, corps, code):
    _apercu(d)
    assert _lancer(client, adm, **corps).status_code == code
    assert not (d / "demande").exists()


def test_mesure_trop_vieille(client, adm, d):
    _apercu(d, age_min=20)
    assert _lancer(client, adm, apercu="m1", actions=["images"]).status_code == 409


def test_pas_pendant_une_mise_a_jour(client, adm, d, monkeypatch):
    from hub.modules import maj
    monkeypatch.setattr(maj, "etat", lambda: {"maj": {"etat": "en_cours"}})
    _apercu(d)
    assert _lancer(client, adm, apercu="m1", actions=["images"]).status_code == 409
    assert not (d / "demande").exists()


def test_sans_service(client, adm):
    e = client.get("/api/reparer", headers=adm).get_json()
    assert e["service"] is False and e["apercu"] is None
    assert client.post("/api/reparer/regarder", headers={**adm, "X-Hub": "1"}).status_code == 409


def test_jamais_coince(client, adm, d):
    """Demande jamais prise, ou ménage coupé : on le dit et on peut relancer."""
    _apercu(d)
    _lancer(client, adm, apercu="m1", actions=["images"])
    vieux = time.time() - 300
    os.utime(d / "demande", (vieux, vieux))
    e = client.get("/api/reparer", headers=adm).get_json()
    assert e["phase"] == "" and "ne répond pas" in e["message"]
    (d / "demande").unlink()
    (d / "etat.json").write_text(json.dumps({"etat": "en_cours", "battement": vieux, "etapes": [],
                                             "debut": datetime.now(timezone.utc).isoformat()}))
    (d / "voulu.json").unlink()
    e = client.get("/api/reparer", headers=adm).get_json()
    assert e["phase"] == "" and e["menage"]["etat"] == "echec"


def test_section_et_page(client, adm, membre):
    assert b"data-rp" in client.get("/parametres", headers=adm).data
    assert b"data-rp" not in client.get("/parametres", headers=membre).data


# ------------------------------------------------------------------ côté LXC (maj/reparer.py)
@pytest.fixture()
def R(tmp_path, monkeypatch):
    spec = importlib.util.spec_from_file_location("reparer_script", MAJ / "reparer.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    (tmp_path / "data/hub/reparer").mkdir(parents=True)
    monkeypatch.setattr(m, "ICI", tmp_path)
    monkeypatch.setattr(m, "DOSSIER", tmp_path / "data/hub/reparer")
    monkeypatch.setattr(m, "VERROU", tmp_path / "verrou")
    monkeypatch.setattr(m, "ATTENTE_SANTE", 0)
    monkeypatch.setattr(m.signal, "signal", lambda *a: None)
    m.sante, m.faits = [], []
    monkeypatch.setattr(m, "problemes", lambda: list(m.sante))
    for a in list(m.ACTIONS):
        m.ACTIONS[a] = (lambda: {"gain": 0}, lambda a=a: m.faits.append(a), 1)
    return m


def _etat(R):
    return json.loads((R.DOSSIER / "etat.json").read_text())


def test_memes_actions_des_deux_cotes(R):
    from hub.modules.reparer import ACTIONS
    assert set(ACTIONS) == set(R.ACTIONS)


def test_liste_fermee_et_ordre(R):
    R.reparer("x", ["base", "rm -rf /", 3, "images"])
    assert R.faits == ["images", "base"]          # la base, qui demande de la place, en dernier
    assert _etat(R)["etat"] == "fini"


def test_arret_au_premier_probleme(R):
    R.ACTIONS["images"] = (None, lambda: R.sante.append("worker est arrêté"), 1)
    R.reparer("x", ["images", "base"])
    e = _etat(R)
    assert R.faits == [] and e["etat"] == "echec" and e["problemes"] == ["worker est arrêté"]
    assert e["etapes"][1]["etat"] == "attente"


def test_un_probleme_deja_la_ne_bloque_pas(R):
    R.sante.append("worker ne va pas bien")
    R.reparer("x", ["images"])
    assert R.faits == ["images"] and _etat(R)["problemes"] == ["worker ne va pas bien"]


def test_rien_pendant_une_mise_a_jour(R):
    import fcntl
    with open(R.VERROU, "w") as v:
        fcntl.flock(v, fcntl.LOCK_EX)
        R.reparer("x", ["images"])
    assert R.faits == [] and _etat(R)["etat"] == "refuse"


def test_images_gardees_si_un_service_n_a_pas_de_conteneur(R, monkeypatch):
    cmds = []

    def lancer(*c, **_k):
        cmds.append(c)
        return "hub\nworker\n" if "config" in c else '{"Service": "hub", "State": "running"}\n'
    monkeypatch.setattr(R, "lancer", lancer)
    with pytest.raises(R.Refus):
        R.f_images()
    assert not any("prune" in c for c in cmds)


def test_base_pas_assez_de_place(R, monkeypatch):
    def lancer(*_c, **_k):
        e = RuntimeError("place")
        e.code = 3
        raise e
    monkeypatch.setattr(R, "lancer", lancer)
    with pytest.raises(R.Refus):
        R.f_base()


def test_ne_suit_jamais_un_lien(R, tmp_path):
    cible = tmp_path / "cible"
    cible.write_text("secret")
    for n in ("etat.json", "demande"):
        (R.DOSSIER / n).symlink_to(cible)
    assert R.prendre_demande() is None
    R.ecrire("etat.json", {"a": 1})
    assert cible.read_text() == "secret" and not (R.DOSSIER / "etat.json").is_symlink()


def test_octets(R):
    assert R.octets("1.2GB (30%)") == 1_200_000_000 and R.octets("0B") == 0 and R.octets("12.5kB") == 12500


def test_cache_compte_seulement_ce_qui_partira(R, monkeypatch):
    def c(jours, **plus):
        q = (datetime.now(timezone.utc) - timedelta(days=jours)).strftime("%Y-%m-%d %H:%M:%S.123456 +0000 UTC")
        return {"InUse": "false", "Shared": "false", "LastUsedAt": q, "CreatedAt": q, "Size": "1GB", **plus}
    monkeypatch.setattr(R, "lancer", lambda *a, **k: json.dumps([c(5), c(1), c(5, Shared="true"), c(5, InUse="true")]))
    assert R.m_cache()["gain"] == 1_000_000_000


# ------------------------------------------------------------------ par Claude (connecteur du hub)
@pytest.fixture()
def claude(app, client, monkeypatch):
    from hub.modules import mcp
    from test_mcp import _jeton
    monkeypatch.setattr(mcp, "ATTENTE_MESURE_S", 0)
    h = {"Authorization": f"Bearer {_jeton(app)}"}

    def outil(**args):
        r = client.post("/api/mcp", headers=h, json={"jsonrpc": "2.0", "id": 1, "method": "tools/call",
                                                     "params": {"name": "sites", "arguments": args}}).get_json()["result"]
        t = r["content"][0]["text"]
        return r["isError"], (json.loads(t) if t.startswith("{") else t)
    return outil


def test_claude_montre_puis_repare(claude, app, d):
    _apercu(d)
    err, e = claude(action="disque")
    assert not err and e["mesure"] == "m1" and [x["id"] for x in e["peut_partir"]] == ["images", "base"]
    assert "pas_encore" in e["peut_partir"][1] and not (d / "demande").exists()      # regarder ne change rien
    err, t = claude(action="reparer", site="passerelle", mesure="m1", choix=["images"], confirm="OUI")
    assert not err and "lancé" in t
    dem = json.loads((d / "demande").read_text())
    assert dem["quoi"] == "reparer" and dem["actions"] == ["images"]
    with app.app_context():
        from hub.db import get_db
        assert get_db().execute("SELECT 1 FROM journal WHERE qui LIKE 'Claude (%' AND quoi LIKE 'Réparer%'").fetchone()


@pytest.mark.parametrize("args", [
    {"confirm": "OUI"},                                                   # sans avoir montré
    {"mesure": "m1", "confirm": "OUI"},                                   # sans dire quoi
    {"mesure": "m1", "choix": ["images"]},                                # sans accord
    {"mesure": "vieille", "choix": ["images"], "confirm": "OUI"},
    {"mesure": "m1", "choix": ["base"], "confirm": "OUI"},                # pas assez de place
    {"mesure": "m1", "choix": ["images", "volumes"], "confirm": "OUI"},
    {"mesure": "m1", "choix": "images", "confirm": "OUI"},
])
def test_claude_refus(claude, d, args):
    _apercu(d)
    err, _t = claude(action="reparer", **args)
    assert err and not (d / "demande").exists()


def test_claude_mesure_d_abord_et_dit_ou_ca_en_est(claude, d):
    err, e = claude(action="disque")                      # aucune mesure : il la demande
    assert not err and "Mesure en cours" in e["en_cours"]
    assert json.loads((d / "demande").read_text())["quoi"] == "regarder"
    (d / "demande").unlink()
    _apercu(d, ident=json.loads((d / "voulu.json").read_text())["id"])
    (d / "etat.json").write_text(json.dumps({
        "etat": "fini", "fin": datetime.now(timezone.utc).isoformat(), "problemes": [], "avant": {"libre": 0},
        "apres": {"libre": 2 * 1024 ** 3}, "etapes": [{"id": "images", "etat": "fait"}]}))
    err, e = claude(action="disque")
    assert not err and e["menage"]["etat"] == "fini" and e["menage"]["place_rendue"] == "2,0 Go" and e["mesure"]


def test_claude_sans_service(claude):
    err, t = claude(action="disque")
    assert err and "mise à jour" in t


def test_claude_pas_pour_un_autre_site(claude, d, site):  # noqa: F811
    _apercu(d)
    err, t = claude(action="reparer", site="Essai", mesure="m1", choix=["images"], confirm="OUI")
    assert err and "Passerelle" in t and not (d / "demande").exists()


def test_une_mesure_ratee_se_dit(claude, client, adm, d):
    _apercu(d, actions=[{"id": "images", "utile": False, "gain": 0, "erreur": "Docker ne répond pas"}])
    e = client.get("/api/reparer", headers=adm).get_json()
    assert e["apercu"]["actions"] == [] and len(e["apercu"]["pas_mesure"]) == 1
    assert claude(action="disque")[1]["pas_pu_regarder"] == e["apercu"]["pas_mesure"]
