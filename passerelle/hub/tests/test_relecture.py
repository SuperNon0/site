"""Relecture du 22/12/2026 : ce qui a été corrigé, pour que ça ne revienne pas."""

from __future__ import annotations

import re
import time

from test_agents import X, bat, brancher, sans_authentik  # noqa: F401

SITE = {"type": "protege", "nom": "Essai", "sous_domaine": "essai", "cible": "192.168.0.50:8000",
        "acces": "admins", "icone": "compass"}


def _site_branche(client, adm):
    """Un site avec son agent et sa propre clé posée dans Authentik."""
    from hub.db import get_db
    sid = client.post("/api/sites", json=SITE, headers={**adm, **X}).get_json()["id"]
    jeton = brancher(client, adm, sid)
    bat(client, jeton)
    with client.application.app_context():
        get_db().execute("UPDATE agents SET cle_active = 1 WHERE site_id = ?", (sid,))
        get_db().commit()
    return sid, jeton


def _agents(client, sid):
    from hub.db import get_db
    with client.application.app_context():
        return [dict(r) for r in get_db().execute("SELECT * FROM agents WHERE site_id = ?", (sid,))]


def test_sans_agent_remet_la_cle_commune(client, adm, faux_authentik, sans_authentik):
    """Le site reçoit un dernier site.json avec la clé commune : sans lui, il refuserait tout le monde."""
    sid, jeton = _site_branche(client, adm)
    r = client.put(f"/api/sites/{sid}", json={**SITE, "type": "seul"}, headers={**adm, **X})
    assert r.status_code == 200, r.get_json()
    assert _agents(client, sid)[0]["revoque"] == 1
    corps = client.get("/api/agent/v1/config", headers={"Authorization": f"Bearer {jeton}"}).get_json()
    commune = client.application.config["HUB"].PASSERELLE_CLE
    assert commune in [c["valeur"] for c in corps["cles"]]
    assert _agents(client, sid) == []      # la coupure est remise, il n'y a plus rien à garder
    assert client.get("/api/agent/v1/config", headers={"Authorization": f"Bearer {jeton}"}).status_code == 401


def test_simple_lien_apres_un_agent(client, adm, faux_authentik, sans_authentik, monkeypatch):
    """« Simple lien » efface le site d'Authentik : on n'essaie plus de modifier ce qui vient d'être effacé."""
    from hub.modules import agents

    def interdit(*a, **k):
        raise AssertionError("révoqué après la suppression")
    sid, _ = _site_branche(client, adm)
    monkeypatch.setattr(agents, "revoquer", interdit)
    r = client.put(f"/api/sites/{sid}", json={"type": "lien", "nom": "Essai", "lien": "https://exemple.fr"},
                   headers={**adm, **X})
    assert r.status_code == 200, r.get_json()
    assert ("supprimer", "site-essai") in faux_authentik and _agents(client, sid) == []


def test_changer_de_sous_domaine_garde_la_cle_en_cas_de_panne(client, adm, faux_authentik, sans_authentik, monkeypatch):
    from hub import sites
    from hub.authentik import AuthentikErreur
    from hub.modules import agents
    fait = []
    monkeypatch.setattr(agents, "assurer_mapping_cle", lambda _ak, nom, *a: fait.append(("pose", nom)))
    monkeypatch.setattr(agents, "retirer_mapping_cle", lambda _ak, nom, *a: fait.append(("retire", nom)))
    sid, _ = _site_branche(client, adm)
    fait.clear()

    def panne(*a, **k):
        raise AuthentikErreur("Authentik ne répond pas", 0)
    vraie = sites.Synchro.modifier
    monkeypatch.setattr(sites.Synchro, "modifier", panne)
    neuf = {**SITE, "sous_domaine": "essai2"}
    assert client.put(f"/api/sites/{sid}", json=neuf, headers={**adm, **X}).status_code == 502
    assert fait == [("pose", "essai2")]       # l'ancienne clé est toujours là
    monkeypatch.setattr(sites.Synchro, "modifier", vraie)
    assert client.put(f"/api/sites/{sid}", json=neuf, headers={**adm, **X}).status_code == 200
    assert fait[-1] == ("retire", "essai")


def test_contrat_d_un_site_nettoye():
    """Un site piraté ne peut rien faire exécuter dans le hub par son contrat."""
    from hub.modules.commun import nettoyer_contrat
    d = nettoyer_contrat({"ok": True, "sections": [
        {"id": 'a"><img src=x onerror=alert(1)>', "titre": "Titre <b>", "icone": '"/></svg><script>', "charger": "x",
         "html": "<script>1</script>", "reglages": [{"cle": "c"}, "faux"]}, "rien"]})
    (s,) = d["sections"]
    assert re.fullmatch(r"[\w-]+", s["id"]) and re.fullmatch(r"[\w-]*", s["icone"])
    assert "charger" not in s and "html" not in s and s["reglages"] == [{"cle": "c"}]


def test_les_groupes_viennent_d_authentik(client, adm, faux_authentik, sans_authentik):
    """Un site ne peut pas dire « cette personne est administratrice » : le hub regarde sa copie d'Authentik."""
    import json
    from hub.db import get_db
    sid, jeton = _site_branche(client, adm)
    tete = {"Authorization": f"Bearer {jeton}", "X-Passerelle-Pour": "ami@exemple.fr",
            "X-Passerelle-Groupes": "authentik Admins"}
    with client.application.app_context():
        get_db().execute("INSERT INTO site_comptes (site_id, comptes) VALUES (?, ?)", (sid, json.dumps(
            [{"id": "ami@exemple.fr", "nom": "Ami", "email": "ami@exemple.fr", "groupes": ["Membres"], "admin": False}])))
        get_db().commit()
    assert client.post("/api/site/v1/ordres", json={"action": "revenir"}, headers=tete).status_code == 403


def test_demande_publique_repond_pareil(client, monkeypatch):
    """Le formulaire public ne dit pas qui a un compte ou une demande refusée."""
    from hub.db import get_db
    from hub.modules import demandes
    monkeypatch.setattr(demandes.D, "compte_existe", lambda e: e == "compte@exemple.fr")
    monkeypatch.setattr(demandes.D, "notifier", lambda *a, **k: None)
    monkeypatch.setattr(demandes.D, "envoyer", lambda *a, **k: None)
    with client.application.app_context():
        jeton = demandes._serialiseur().dumps("ok")
        get_db().execute("INSERT INTO demandes (email, prenom, nom, jeton_suivi, statut) VALUES "
                         "('refus@exemple.fr', 'A', 'B', 'suivi', 'refusee')")
        get_db().commit()
    vrai = time.time
    monkeypatch.setattr(demandes.time, "time", lambda: vrai() + 10)
    pages = {client.post("/demande", data={"email": e, "prenom": "A", "nom": "B", "jeton": jeton})
             .get_data(as_text=True).replace(e, "…")
             for e in ("compte@exemple.fr", "refus@exemple.fr", "neuf@exemple.fr")}
    assert len(pages) == 1 and "Demande envoyée" in pages.pop()
    assert "Accès refusé" in client.get("/demande/suivi/suivi").get_data(as_text=True)


def test_code_claude_une_seule_fois_entre_processus(tmp_path, monkeypatch):
    """Deux processus du hub : le code servi par l'un est refusé par l'autre (petit fichier partagé)."""
    from hub.modules.mcp import pa
    monkeypatch.setenv("PASSERELLE_MCP_FICHIER", str(tmp_path / "mcp-oauth.json"))
    assert pa._code_deja_servi("abc", int(time.time()) + 60) is False
    pa._codes_utilises.clear()             # « l'autre processus » n'a pas la même mémoire
    assert pa._code_deja_servi("abc", int(time.time()) + 60) is True


def test_le_hub_ne_recoit_pas_les_secrets_des_autres():
    from pathlib import Path
    texte = (Path(__file__).resolve().parents[2] / "compose.yml").read_text(encoding="utf-8")
    hub = texte.split("\n  hub:\n")[1].split("\n  aiguillage:\n")[0]
    for cle in ("PG_PASS", "CLOUDFLARE_TUNNEL_TOKEN", "AUTHENTIK_SECRET_KEY", "AUTHENTIK_BOOTSTRAP_PASSWORD"):
        assert f'{cle}: ""' in hub


def test_idees_mises_en_page():
    from hub.modules.idees import en_html
    h = str(en_html("# Idées\n\n- [x] **Fait** <b>\n- À `faire`\n  la suite\n\nUn texte\nsur deux lignes <script>"))
    assert h == ('<h3>Idées</h3><ul><li class=fait><b>Fait</b> &lt;b&gt;</li><li>À <span class="mono-p">faire</span> la suite</li>'
                 "</ul><p>Un texte sur deux lignes &lt;script&gt;</p>")


def test_duree_des_pannes():
    from hub import minutes_fr
    assert [minutes_fr(m) for m in (0, 45, 120, 125, 1500)] == ["0 min", "45 min", "2 h", "2 h 05", "1 j 1 h"]


def test_ce_que_les_sites_affichent_est_dans_le_style_commun():
    """La barre des sites pose « .hub-pastille » et « .hub-n » : leur style doit partir avec Encre, pas rester sur le hub."""
    from pathlib import Path
    encre = (Path(__file__).resolve().parents[1] / "hub/static/encre/encre.css").read_text(encoding="utf-8")
    assert ".hub-pastille {" in encre and ".hub-n {" in encre


def test_service_worker_ne_touche_que_ses_caches(client):
    assert 'startsWith("hub-")' in client.get("/sw.js").get_data(as_text=True)
