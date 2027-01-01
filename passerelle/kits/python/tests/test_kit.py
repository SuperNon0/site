"""Kit Python (étape 3) essayé sur le site d'essai : clé du site, réglages, modules, Identité, erreurs,
maintenance, interface commune servie depuis la copie de l'agent."""

from __future__ import annotations

import gzip
import importlib
import json
import sys
import time
from pathlib import Path

import pytest

ICI = Path(__file__).resolve().parent
PASSERELLE = ICI.parent.parent.parent
sys.path.insert(0, str(PASSERELLE / "site-essai" / "python"))
sys.path.insert(0, str(PASSERELLE / "kits" / "python"))
sys.path.insert(0, str(PASSERELLE / "hub" / "hub" / "static" / "kit"))

CLE = "cle-du-site-" + "s" * 40
JETON = "jeton-du-site-" + "j" * 40


def ecrire_site_json(etat: Path, **plus) -> None:
    d = {"format": 1, "site": "essai", "hub": "http://127.0.0.1:9", "jeton": JETON, "cles": [{"valeur": CLE}],
         "modules": {}, "maintenance": {"actif": False, "message": "", "fin": None},
         "groupes": {"admins": "authentik Admins"}}
    d.update(plus)
    (etat / "site.json").write_text(json.dumps(d))
    import passerelle_auth
    passerelle_auth._SITE["lu"] = 0   # relire tout de suite (sinon une fois par seconde)
    passerelle_auth._SITE["mtime"] = None


@pytest.fixture()
def essai(tmp_path, monkeypatch):
    etat = tmp_path / "etat"
    (etat / "commun" / "v1").mkdir(parents=True)
    (etat / "commun" / "v1" / "manifeste.json").write_text('{"empreinte": "abc"}')
    (etat / "commun" / "v1" / "commun.css").write_text(":root{--essai:1}")
    (etat / "commun" / "v1" / "sw.js").write_text("// sw")
    monkeypatch.setenv("PASSERELLE_SITE_JSON", str(etat / "site.json"))
    monkeypatch.setenv("ESSAI_DONNEES", str(tmp_path / "donnees"))
    for k in ("PASSERELLE_CLE", "PASSERELLE_DEV_EMAIL", "ESSAI_TITRE", "ESSAI_IDENTITE", "PASSERELLE_MCP_SECRET",
              "PASSERELLE_MCP_FICHIER", "PASSERELLE_URL_SITE"):
        monkeypatch.delenv(k, raising=False)
    ecrire_site_json(etat)
    sys.modules.pop("app", None)
    app = importlib.import_module("app")
    app.app.config["TESTING"] = True
    return app, etat


def personne(email="noe@exemple.fr", admin=True, cle=CLE):
    return {"X-Passerelle-Cle": cle, "X-Authentik-Email": email, "X-Authentik-Username": email,
            "X-Authentik-Name": email.split("@")[0], "X-Authentik-Groups": "authentik Admins" if admin else "Membres"}


HUB = {"Authorization": f"Bearer {JETON}"}
X = {"X-Site": "1"}


def test_entree_seulement_avec_la_cle_du_site(essai):
    app, etat = essai
    c = app.app.test_client()
    assert c.get("/sante").data == b"ok"                         # adresse locale, ouverte
    assert c.get("/").status_code == 401                          # personne
    assert c.get("/", headers=personne(cle="mauvaise-cle-" + "x" * 30)).status_code == 401
    assert c.get("/", headers=personne()).status_code == 200
    assert c.get("/api/commun/contrat", headers={"Authorization": "Bearer faux" + "x" * 40}).status_code == 401
    # Révocation : site.json sans clé → plus personne.
    ecrire_site_json(etat, cles=[])
    assert c.get("/", headers=personne()).status_code == 401
    # site.json abîmé : fermé aussi.
    (etat / "site.json").write_text("{pas du json")
    import passerelle_auth
    passerelle_auth._SITE["lu"] = 0
    assert c.get("/", headers=personne()).status_code == 401


def test_interface_commune_servie_depuis_la_copie(essai):
    app, etat = essai
    c = app.app.test_client()
    r = c.get("/commun/v1/commun.css")
    assert r.status_code == 200 and b"--essai" in r.data and r.headers["Cache-Control"] == "no-cache"
    assert c.get("/commun/v1/../site.json").status_code == 404
    assert c.get("/commun/v9/commun.css").status_code == 404
    sw = c.get("/sw.js")
    assert sw.status_code == 200 and sw.headers["Service-Worker-Allowed"] == "/"
    m = c.get("/manifest.webmanifest").get_json()
    assert m["display"] == "standalone" and {i["purpose"] for i in m["icons"]} == {"any", "maskable"}
    for f in ("/icone-192.png", "/icone-512.png", "/icone-maskable.png", "/apple-touch-icon.png", "/favicon.ico"):
        assert c.get(f).status_code == 200, f
    # Pas encore de copie : on le dit, sans planter.
    import shutil
    shutil.rmtree(etat / "commun")
    assert c.get("/commun/v1/commun.css").status_code == 503
    assert "Interface commune introuvable" in " ".join(c.get("/statut").get_json()["problemes"])


def test_reglages_depuis_le_site_et_depuis_le_hub(essai, monkeypatch):
    app, _ = essai
    c = app.app.test_client()
    k = c.get("/api/commun/contrat", headers=personne()).get_json()
    essai_s = next(s for s in k["sections"] if s["id"] == "essai")
    assert [r["type"] for r in essai_s["reglages"]] == ["texte", "interrupteur", "liste", "secret"]
    assert all(r["aide"] for r in essai_s["reglages"])          # bulle « ? » pour chacun
    assert k["valeurs"]["essai_titre"] == "Bonjour"
    # .env avant le défaut, enregistré avant le .env
    monkeypatch.setenv("ESSAI_TITRE", "Depuis le .env")
    assert app.kit.reglage("essai_titre") == "Depuis le .env"
    # Depuis le site (admin) : X-Site exigé
    assert c.put("/api/commun/reglages", json={"valeurs": {"essai_titre": "Site"}}, headers=personne()).status_code == 403
    r = c.put("/api/commun/reglages", json={"valeurs": {"essai_titre": "Site"}}, headers={**personne(), **X})
    assert r.status_code == 200 and r.get_json()["valeurs"]["essai_titre"] == "Site"
    # Le hub voit la même chose, et ce qu'il écrit se voit sur le site.
    assert c.get("/api/commun/contrat", headers=HUB).get_json()["valeurs"]["essai_titre"] == "Site"
    assert c.put("/api/commun/reglages", json={"valeurs": {"essai_carte": False, "essai_couleur": "rose"}}, headers=HUB).status_code == 200
    v = c.get("/api/commun/contrat", headers=personne()).get_json()["valeurs"]
    assert v["essai_carte"] is False and v["essai_couleur"] == "rose" and v["essai_titre"] == "Site"
    assert b"essai-rose" not in c.get("/", headers=personne()).data   # carte coupée
    # Valeurs refusées
    for mauvais in ({"essai_couleur": "vert"}, {"essai_carte": "oui"}, {"inconnu": 1}, {"essai_titre": "x" * 3000}):
        assert c.put("/api/commun/reglages", json={"valeurs": mauvais}, headers=HUB).status_code == 422, mauvais
    # Un membre ne voit ni ne change les réglages du site
    m = personne("ami@exemple.fr", admin=False)
    km = c.get("/api/commun/contrat", headers=m).get_json()
    assert km["sections"] == [] and km["valeurs"] == {}
    assert c.put("/api/commun/reglages", json={"valeurs": {"essai_titre": "Pirate"}}, headers={**m, **X}).status_code == 403


def test_module_coupe_par_le_hub(essai):
    app, etat = essai
    c = app.app.test_client()
    assert c.get("/api/commun/contrat", headers=HUB).get_json()["modules"]["donnees"]["actif"] is True
    assert c.get("/api/commun/donnees/export", headers=personne()).status_code == 200
    # Mes données fait partie de la base : le hub ne peut pas le couper ; Claude (MCP) oui.
    ecrire_site_json(etat, modules={"donnees": {"actif": False, "options": {}}, "mcp": {"actif": False}})
    k = c.get("/api/commun/contrat", headers=HUB).get_json()
    assert k["modules"]["donnees"]["actif"] is True and k["modules"]["mcp"]["actif"] is False
    assert c.get("/api/commun/donnees/export", headers=personne()).status_code == 200
    # Une option seulement : Mes données sans import
    ecrire_site_json(etat, modules={"donnees": {"actif": True, "options": {"import": False}}})
    r = c.post("/api/commun/donnees/import", json={"donnees": {}, "confirmer": False}, headers={**personne(), **X})
    assert r.status_code == 403


def test_export_puis_import(essai):
    app, _ = essai
    c = app.app.test_client()
    c.put("/api/essai/note", json={"note": "avant"}, headers={**personne(), **X})
    export = json.loads(c.get("/api/commun/donnees/export", headers=personne()).data)
    assert export["format"] == "essai-export/1" and export["donnees"]["notes"]["noe@exemple.fr"] == "avant"
    c.put("/api/essai/note", json={"note": "après"}, headers={**personne(), **X})
    r = c.post("/api/commun/donnees/import", json={"donnees": export, "confirmer": False}, headers={**personne(), **X})
    assert "Remplacer" in r.get_json()["apercu"]
    assert "après" in c.get("/", headers=personne()).data.decode()   # rien changé avant confirmation
    c.post("/api/commun/donnees/import", json={"donnees": export, "confirmer": True}, headers={**personne(), **X})
    assert "avant" in c.get("/", headers=personne()).data.decode()
    autre = {**export, "format": "cine-export/1"}
    assert c.post("/api/commun/donnees/import", json={"donnees": autre}, headers={**personne(), **X}).status_code == 422


def test_identite_une_personne_ou_plusieurs(essai):
    app, etat = essai
    c = app.app.test_client()
    a, b = personne("a@exemple.fr"), personne("b@exemple.fr", admin=False)
    # Plusieurs personnes : chacun sa note, Mon compte possible
    c.put("/api/essai/note", json={"note": "note de A"}, headers={**a, **X})
    c.put("/api/essai/note", json={"note": "note de B"}, headers={**b, **X})
    assert "note de A" in c.get("/", headers=a).data.decode() and "note de B" not in c.get("/", headers=a).data.decode()
    assert "note de B" in c.get("/", headers=b).data.decode()
    k = c.get("/api/commun/contrat", headers=b).get_json()
    assert k["identite"]["mode"] == "plusieurs" and k["moi"]["email"] == "b@exemple.fr" and k["moi"]["admin"] is False
    # Moi seul (choisi dans la fiche du hub) : personne n'est lu, une seule note
    ecrire_site_json(etat, modules={"identite": {"actif": True, "options": {"mode": "seul"}}})
    k = c.get("/api/commun/contrat", headers=a).get_json()
    assert k["identite"]["mode"] == "seul" and k["moi"]["email"] == "" and k["moi"]["seul"] is True
    c.put("/api/essai/note", json={"note": "la note du site"}, headers={**a, **X})
    assert "la note du site" in c.get("/", headers=b).data.decode()
    assert "a@exemple.fr" not in c.get("/", headers=a).data.decode()


def test_erreur_notee_et_statut(essai):
    app, _ = essai
    c = app.app.test_client()
    r = c.post("/api/essai/erreur", json={}, headers={**personne(), **X})
    assert r.status_code == 500 and "journal" in r.get_json()["erreur"]
    e = c.get("/api/commun/erreurs", headers=HUB).get_json()["erreurs"]
    assert e[0]["message"].startswith("RuntimeError") and e[0]["chemin"] == "/api/essai/erreur"
    assert "Traceback" in e[0]["detail"]
    assert c.get("/statut").get_json()["erreurs_1h"] == 1
    assert c.get("/api/commun/erreurs", headers=personne("ami@exemple.fr", admin=False)).status_code == 403
    # Gardée après un redémarrage (fichier)
    sys.modules.pop("app", None)
    app2 = importlib.import_module("app")
    assert app2.kit.erreurs()[0]["chemin"] == "/api/essai/erreur"


def test_maintenance(essai):
    app, etat = essai
    c = app.app.test_client()
    ecrire_site_json(etat, maintenance={"actif": True, "message": "Changement de serveur", "fin": None})
    r = c.get("/", headers=personne("ami@exemple.fr", admin=False))
    assert r.status_code == 503 and "Changement de serveur" in r.data.decode()
    assert c.get("/api/essai/x", headers=personne("ami@exemple.fr", admin=False)).status_code == 503
    assert c.get("/", headers=personne()).status_code == 200                       # l'admin passe
    assert c.get("/api/commun/contrat", headers=HUB).get_json()["maintenance"]["actif"] is True
    assert c.get("/statut").get_json()["maintenance"] is True
    # Maintenance fait partie de la base : le hub ne peut pas la couper
    ecrire_site_json(etat, maintenance={"actif": True, "message": "", "fin": None}, modules={"maintenance": {"actif": False}})
    assert c.get("/", headers=personne("ami@exemple.fr", admin=False)).status_code == 503


def test_relais_vers_la_passerelle(essai, monkeypatch):
    """Apparence et « Mes sites » : le kit relaie avec SON jeton et la personne qu'il a vérifiée."""
    app, _ = essai
    import passerelle_kit
    vus = []

    class Rep:
        status = 200
        def __enter__(self):
            return self
        def __exit__(self, *a):
            return False
        def read(self, n):
            return b'{"ok": true, "sites": [{"nom": "Passerelle"}]}'

    def faux_urlopen(req, timeout):
        vus.append((req.full_url, dict(req.header_items())))
        return Rep()
    monkeypatch.setattr(passerelle_kit.urllib.request, "urlopen", faux_urlopen)
    c = app.app.test_client()
    r = c.get("/api/commun/mes-sites", headers=personne(admin=False))
    assert r.get_json()["sites"][0]["nom"] == "Passerelle"
    url, h = vus[-1]
    assert url == "http://127.0.0.1:9/api/site/v1/mes-sites"
    assert h["Authorization"] == f"Bearer {JETON}" and h["X-passerelle-pour"] == "noe@exemple.fr"
    assert h["X-passerelle-groupes"] == "Membres"
    assert c.get("/api/commun/mes-sites").status_code == 401     # personne : rien ne part
    assert len(vus) == 1


def test_mcp_outil_site(essai, monkeypatch):
    """MCP : 401 qui fait apparaître « Se connecter », guichet ouvert, outil commun « site » + outil du site."""
    app, etat = essai
    import passerelle_auth as pa
    import passerelle_kit
    base = "https://essai.super-nono.cc"
    ecrire_site_json(etat, lien=base)
    c = app.app.test_client()
    r = c.post("/api/mcp", json={"jsonrpc": "2.0", "id": 1, "method": "tools/list"})
    assert r.status_code == 401 and f'resource_metadata="{base}/.well-known/oauth-protected-resource/api/mcp"' \
        in r.headers["WWW-Authenticate"]
    assert c.get("/.well-known/oauth-protected-resource/api/mcp").get_json()["authorization_servers"] == [base]
    assert c.get("/api/mcp/oauth/autoriser").status_code == 401          # derrière Authentik
    jeton = pa.sceller(base, "ra_", {"t": "at", "e": "noe@exemple.fr", "n": "Noë", "a": True, "g": pa.generation(),
                                     "exp": pa._maintenant() + 600})
    A = {"Authorization": f"Bearer {jeton}"}
    def appel(methode, **params):
        return c.post("/api/mcp", json={"jsonrpc": "2.0", "id": 7, "method": methode, "params": params}, headers=A).get_json()
    assert appel("initialize", protocolVersion="2025-06-18")["result"]["serverInfo"]["name"] == "Essai"
    noms = [o["name"] for o in appel("tools/list")["result"]["tools"]]
    assert noms[0] == "site" and "essai_bonjour" in noms
    # verifier : chaque page ouverte en interne
    v = json.loads(appel("tools/call", name="site", arguments={"action": "verifier"})["result"]["content"][0]["text"])
    assert v["bilan"] == "tout est OK", v
    # mettre_a_jour sans accord : refusé ; avec : relayé au hub avec le jeton du site et la personne de Claude
    r = appel("tools/call", name="site", arguments={"action": "mettre_a_jour"})["result"]
    assert r["isError"] and "confirm" in r["content"][0]["text"]
    vus = []

    class Rep:
        status = 200
        def __enter__(self):
            return self
        def __exit__(self, *a):
            return False
        def read(self, n):
            return b'{"ok": true, "message": "Mise \\u00e0 jour demand\\u00e9e"}'

    monkeypatch.setattr(passerelle_kit.urllib.request, "urlopen",
                        lambda req, timeout: vus.append((req.full_url, dict(req.header_items()), req.data)) or Rep())
    r = appel("tools/call", name="site", arguments={"action": "mettre_a_jour", "confirm": "OUI"})["result"]
    assert not r["isError"] and "demandée" in r["content"][0]["text"]
    url, h, corps = vus[-1]
    assert url == "http://127.0.0.1:9/api/site/v1/ordres" and json.loads(corps) == {"action": "mettre_a_jour"}
    assert h["Authorization"] == f"Bearer {JETON}" and h["X-passerelle-pour"] == "noe@exemple.fr"
    assert json.loads(appel("tools/call", name="essai_bonjour", arguments={"nom": "Léa"})["result"]["content"][0]["text"]) \
        == {"message": "Bonjour Léa !"}
    # Module coupé par le hub : plus de MCP du tout
    ecrire_site_json(etat, lien=base, modules={"mcp": {"actif": False}})
    assert c.post("/api/mcp", json={}, headers=A).status_code == 404


def test_registre_qui_voit_quoi(essai):
    """Brique 2 : une donnée se voit par son propriétaire, par la personne qu'elle nomme (champ « compte »),
    par un admin ; pas par les autres. Sans liste de comptes, une adresse suffit."""
    app, etat = essai
    comptes = [{"id": i, "nom": i, "groupes": [], "admin": False} for i in ("lea@exemple.fr", "paul@exemple.fr")]
    ecrire_site_json(etat, comptes=comptes)
    t = app.taches
    with app.app.test_request_context(headers=personne("paul@exemple.fr", admin=False)):
        d = t.ajouter({"titre": "Pain", "pour": "LEA@exemple.fr", "priorite": "haute", "pour_le": "2026-12-10"})
        assert d["proprietaire"] == "paul@exemple.fr" and d["pour"] == "lea@exemple.fr" and d["via"] == "site"
        assert [x["titre"] for x in t.liste()] == ["Pain"]
    with app.app.test_request_context(headers=personne("lea@exemple.fr", admin=False)):
        assert t.lire(d["id"])["titre"] == "Pain"                   # elle est nommée dans « pour »
        assert t.changer(d["id"], {"faite": "oui"})["faite"] is True
    with app.app.test_request_context(headers=personne("zoe@exemple.fr", admin=False)):
        assert t.lire(d["id"]) is None and t.liste() == []
        with pytest.raises(Exception, match="introuvable"):
            t.supprimer(d["id"])
        assert len(t.liste(tous=True)) == 1                         # le code du site peut tout voir s'il le veut
    with app.app.test_request_context(headers=personne()):
        assert t.lire(d["id"]) is not None                          # admin
        assert t.liste(pour="lea@exemple.fr")[0]["id"] == d["id"]
        with pytest.raises(Exception, match="Filtre inconnu"):
            t.liste(couleur="bleu")
        t.supprimer(d["id"])
        assert t.liste() == []
    # Moi seul : tout est à « moi »
    ecrire_site_json(etat, comptes=comptes, modules={"identite": {"actif": True, "options": {"mode": "seul"}}})
    with app.app.test_request_context(headers=personne("paul@exemple.fr", admin=False)):
        d = t.ajouter({"titre": "Lait"})
        assert d["proprietaire"] == "moi" and d["auteur"] == "moi"
    # Hors requête (tâche de fond) : le site
    d = t.ajouter({"titre": "Ménage"})
    assert d["via"] == "site"
    # Sans liste de comptes reçue, une adresse suffit
    ecrire_site_json(etat)
    with app.app.test_request_context(headers=personne()):
        assert t.ajouter({"titre": "X", "pour": "quelquun@exemple.fr"})["pour"] == "quelquun@exemple.fr"


def test_registre_valeurs(essai):
    app, _ = essai
    from passerelle_kit import Champ
    t = app.kit.type_donnees("course", "Courses", {"prix": "nombre", "km": Champ("km", "nombre", requis=True),
                                                   "payee": "oui_non"})
    with pytest.raises(ValueError):
        app.kit.type_donnees("course", "Encore", {"x": "texte"})
    with pytest.raises(ValueError):
        app.kit.type_donnees("autre", "Autre", {"id": "texte"})           # nom réservé
    with pytest.raises(ValueError):
        app.kit.type_donnees("autre", "Autre", {"x": "couleur"})          # type inconnu
    with app.app.test_request_context(headers=personne()):
        d = t.ajouter({"prix": "12,5", "km": "3", "payee": "non"})
        assert d["prix"] == 12.5 and d["km"] == 3 and d["payee"] is False
        for mauvais, message in (({"km": "beaucoup"}, "un nombre"), ({"prix": 1}, "remplir"),
                                 ({"km": 1, "payee": "peut-être"}, "oui ou non"), ({"km": 1, "x": 1}, "Champ inconnu")):
            with pytest.raises(Exception, match=message):
                t.ajouter(mauvais)


def test_evenements_abonnes(essai):
    """Brique 3 : un abonné reçoit la donnée ; une erreur dans un abonné est notée sans casser l'action ;
    une chaîne sans fin s'arrête."""
    app, _ = essai
    kit = app.kit
    t = kit.type_donnees("note", "Notes", {"titre": "texte"})
    recus, tout = [], []
    kit.sur("note.ajoute", lambda d: recus.append(d["titre"]))
    kit.sur("note.*", lambda d, evt: tout.append(evt["nom"]))

    @kit.sur("note.ajoute")
    def casse(_d):
        raise RuntimeError("abonné en panne")
    with app.app.test_request_context(headers=personne()):
        n = t.ajouter({"titre": "Pain"})
        t.changer(n["id"], {"titre": "Pain complet"})
    assert recus == ["Pain"] and tout == ["note.ajoute", "note.change"]
    assert any("abonné en panne" in e["message"] for e in kit.erreurs())
    assert [e["nom"] for e in kit.evenements()[:2]] == ["note.change", "note.ajoute"]
    assert "Pain" not in json.dumps(kit.evenements())          # le journal ne garde pas le contenu
    # Une boucle (un abonné qui réémet son propre événement) s'arrête au bout de 5
    kit.sur("boucle.tour", lambda d: kit.emettre("boucle.tour", d))
    kit.emettre("boucle.tour", {})
    assert sum(1 for e in kit.evenements() if e["nom"] == "boucle.tour") == 6
    with pytest.raises(ValueError):
        kit.sur("pas un nom", lambda d: None)


def test_botpanel_declarations(essai, monkeypatch):
    app, _ = essai
    kit = app.kit
    t = kit.type_donnees("note", "Notes", {"titre": "texte", "pour": "compte"})
    envois = []
    monkeypatch.setattr(kit, "_appeler_hub", lambda m, c, corps=None, u=None, delai=4: envois.append((c, corps)) or (200, {}))
    kit.notification("note_ajoutee", "Nouvelle note", {"titre": "Titre", "pour": "Pour qui"}, sur="note.ajoute",
                     boutons=[("Faite", "note_faite")])

    @kit.action("note_faite", "Marquer faite", {"id": "Numéro"})
    def _faite(d, qui):
        return f"ok {d['id']} {qui}"
    with pytest.raises(ValueError):
        kit.notification("note_ajoutee", "Encore")
    with pytest.raises(ValueError):
        kit.notifier("inconnue")
    with app.app.test_request_context(headers=personne()):
        t.ajouter({"titre": "Pain", "pour": "moi"})
    for _ in range(50):                       # l'envoi part en arrière-plan
        if envois:
            break
        time.sleep(0.02)
    assert envois and envois[0][0] == "/api/site/v1/botpanel/notifier"
    assert envois[0][1]["slug"].endswith("_note_ajoutee") and envois[0][1]["vars"]["titre"] == "Pain"
    n = next(x for x in kit.fiches_botpanel()["notifications"] if x["court"] == "note_ajoutee")
    assert n["boutons"][0]["donnees"] == {"id": "{var:id}"}
    assert "Titre : {var:titre}" in n["message"]


def test_menus_de_la_barre_commune(essai):
    """Charte 24 : le site déclare ses pages, le hub dessine la barre. Les erreurs sont dites tout de suite."""
    app, _ = essai
    kit = app.kit
    with pytest.raises(ValueError):
        kit.menu("Réglages", "/parametres")            # déjà en bas de la barre
    assert kit.menu("Aide", "/aide", icone="help").page == "aide"   # sa page d'aide : ouverte par le bouton du bas
    with pytest.raises(ValueError):
        kit.menu("Ailleurs", "//exemple.fr")           # adresse ni du site ni https
    with pytest.raises(ValueError):
        kit.menu("Encore", "/exemple")                 # adresse déjà déclarée
    m = kit.menu("Secret", "/secret/x", icone="lock", admin=True)
    assert m.page == "secret"
    c = app.app.test_client()
    membre = c.get("/api/commun/contrat", headers=personne("ami@exemple.fr", admin=False)).get_json()
    admin = c.get("/api/commun/contrat", headers=personne()).get_json()
    assert "Secret" not in [x["nom"] for x in membre["menus"]]
    assert {"nom": "Secret", "adresse": "/secret/x", "icone": "lock", "page": "secret"} in admin["menus"]


def test_nouvelle_interface_jamais_l_ancien_style(essai):
    """L'agent remplace la copie : la page change d'adresse, et l'ancienne adresse n'est plus gardée."""
    app, etat = essai
    c, v1 = app.app.test_client(), etat / "commun" / "v1"
    gz = {"Accept-Encoding": "gzip"}
    page = c.get("/", headers=personne())
    assert 'href="/commun/v1/commun.css?v=abc"' in page.text and "ETag" not in page.headers
    avant = c.get("/commun/v1/commun.css?v=abc", headers=gz)
    assert "immutable" in avant.headers["Cache-Control"]
    assert c.get("/commun/v1/commun.css", headers={**gz, "If-None-Match": avant.headers["ETag"]}).status_code == 304
    (v1 / "commun.css").write_text(":root{--essai:2}")
    (v1 / "manifeste.json").write_text('{"empreinte": "abd"}')
    assert 'href="/commun/v1/commun.css?v=abd"' in c.get("/", headers=personne()).text
    apres = c.get("/commun/v1/commun.css?v=abc", headers={**gz, "If-None-Match": avant.headers["ETag"]})
    assert apres.status_code == 200 and gzip.decompress(apres.data) == b":root{--essai:2}"
    assert apres.headers["Cache-Control"] == "no-cache"
    # Sans manifeste lisible : pages comme avant, rien n'est gardé.
    (v1 / "manifeste.json").write_text("{cassé")
    assert 'href="/commun/v1/commun.css"' in c.get("/", headers=personne()).text
    assert c.get("/commun/v1/commun.css?v=abd").headers["Cache-Control"] == "no-cache"


def test_page_que_le_navigateur_garde_sans_empreinte(essai):
    app, _ = essai
    html = '<link rel="stylesheet" href="/commun/v1/commun.css">'
    app.app.add_url_rule("/gardee", "gardee", lambda: (html, 200, {"Cache-Control": "max-age=600"}))
    assert app.app.test_client().get("/gardee", headers=personne()).text == html


def test_verifier_voit_les_pages_fastapi(essai):
    """Kit monté dans FastAPI (BotPanel) : l'action verifier ouvre aussi les pages du site, pas seulement celles du kit."""
    pytest.importorskip("fastapi")
    uvicorn = pytest.importorskip("uvicorn")
    a2wsgi = pytest.importorskip("a2wsgi")
    import socket
    import threading
    import urllib.request

    from fastapi import FastAPI
    app, _ = essai
    kit = app.kit
    kit.parcours = ["/statut", "/page-fastapi", "/page-absente"]
    kit.app.add_url_rule("/essai-verifier", "essai_verifier", lambda: kit._parcourir())
    api = FastAPI()
    api.get("/page-fastapi")(lambda: "ok")
    api.mount("/", a2wsgi.WSGIMiddleware(app.app))
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    serveur = uvicorn.Server(uvicorn.Config(api, log_level="error"))
    fil = threading.Thread(target=serveur.run, kwargs={"sockets": [s]}, daemon=True)
    fil.start()
    try:
        for _i in range(100):
            if serveur.started:
                break
            time.sleep(0.05)
        r = urllib.request.Request(f"http://127.0.0.1:{s.getsockname()[1]}/essai-verifier", headers=personne())
        d = json.loads(urllib.request.urlopen(r, timeout=20).read())
    finally:
        serveur.should_exit = True
        fil.join(5)
    assert [p["statut"] for p in d["pages"]][:3] == [200, 200, 404], d


def test_site_qui_compresse_deja_lui_meme(essai):
    """Un site avec sa propre compression (Ciné) : une seule compression, et ses pages portent quand même l'empreinte."""
    app, _ = essai

    @app.app.after_request
    def compresser(r):
        if "gzip" in r.headers.get("Content-Encoding", ""):
            return r
        r.direct_passthrough = False
        r.set_data(gzip.compress(r.get_data()))
        r.headers["Content-Encoding"] = "gzip"
        r.headers["Cache-Control"] = "public, max-age=600"
        return r
    c, gz = app.app.test_client(), {"Accept-Encoding": "gzip"}
    css = c.get("/commun/v1/commun.css?v=abc", headers=gz)
    assert css.headers["Content-Encoding"] == "gzip" and gzip.decompress(css.data) == b":root{--essai:1}"
    page = c.get("/", headers={**personne(), **gz})
    assert "/commun/v1/commun.css?v=abc" in gzip.decompress(page.data).decode()
    assert page.headers["Cache-Control"] == "no-cache"


def test_ia_par_le_hub(essai, monkeypatch):
    app, _ = essai
    kit = app.kit
    appels, rendu = [], [(200, {"ok": True, "texte": "{}", "donnees": {"total": 3}})]
    monkeypatch.setattr(kit, "_appeler_hub",
                        lambda m, c, corps=None, u=None, delai=4: appels.append((m, c, corps, delai)) or rendu[0])
    r = kit.ia("Lis.", images=[b"\xff\xd8\xff1", b"RIFF0000WEBP"], schema={"type": "object"}, usage="ticket")
    assert r == {"ok": True, "texte": "{}", "donnees": {"total": 3}, "raison": "", "message": ""}
    m, chemin, corps, delai = appels[0]
    assert (m, chemin) == ("POST", "/api/site/v1/ia") and delai == 100 and corps["usage"] == "ticket"
    assert [i["type"] for i in corps["images"]] == ["image/jpeg", "image/webp"]
    rendu[0] = (402, {"ok": False, "raison": "plafond", "message": "Plafond atteint."})
    r = kit.ia("Lis.", "texte")
    assert not r["ok"] and r["raison"] == "plafond" and r["message"] == "Plafond atteint."
    rendu[0] = (502, {"ok": False, "erreur": "La Passerelle ne répond pas."})
    assert kit.ia("Lis.", "texte")["message"] == "La Passerelle ne répond pas."
    with pytest.raises(ValueError):
        kit.ia("Lis.", images=[b"%PDF-1.7"])


# ---------------------------------------------------------------- kit 1.5.0 : ne rien perdre
def test_export_complet_au_dela_de_5000_lignes(essai):
    """Avant 1.5.0, l'export s'arrêtait à 5000 lignes, et l'import efface tout avant de remettre : le reste était perdu."""
    app, _ = essai
    kit = app.kit
    t = kit.type_donnees("mesure", "Mesures", {"n": "nombre"})
    with kit._registre() as db:
        db.executemany("INSERT INTO registre (type, proprietaire, auteur, via, cree, modifie, valeurs) "
                       "VALUES ('mesure', 'moi', 'moi', 'site', 'x', 'x', ?)", [(json.dumps({"n": i}),) for i in range(5200)])
    assert [d["n"] for d in t.tout()] == list(range(5200))
    assert len(t.liste(tous=True)) == 200 and t.liste(tous=True, limite=1)[0]["n"] == 5199
    kit._importer_registre(json.loads(json.dumps(kit._exporter_registre())), True)
    assert len(t.tout()) == 5200


def test_journal_partage_entre_processus(essai, tmp_path):
    import passerelle_kit as pk
    f = tmp_path / "j.jsonl"
    a, b = pk._Journal(f, 20_000), pk._Journal(f, 20_000)
    for i in range(20):                       # deux processus qui notent à tour de rôle : rien ne s'efface
        (a if i % 2 else b).ajouter({"n": i})
    assert [x["n"] for x in a.lignes()] == [x["n"] for x in b.lignes()] == list(range(20))
    with open(f, "a", encoding="utf-8") as g:
        g.write("ligne abîmée\n[1]\n")
    b.ajouter({"n": 20, "long": "é" * 9000})
    b.ajouter({"n": 21})                      # le fichier est devenu gros : raccourci, sans rien perdre des 200 dernières
    assert [x["n"] for x in a.lignes()] == list(range(22))
    for i in range(400):
        a.ajouter({"n": i})
    assert len(b.lignes()) == 200 and b.lignes()[-1]["n"] == 399


def test_erreurs_depuis(essai):
    app, _ = essai
    c, kit = app.app.test_client(), app.kit
    for i in range(3):
        kit.noter_erreur(f"erreur {i}")
        time.sleep(0.002)
    l = c.get("/api/commun/erreurs", headers=HUB).get_json()["erreurs"]
    assert [e["message"] for e in l] == ["erreur 2", "erreur 1", "erreur 0"]
    suite = lambda d: [e["message"] for e in c.get(f"/api/commun/erreurs?depuis={d}", headers=HUB).get_json()["erreurs"]]  # noqa: E731
    assert suite(repr(l[1]['t'])) == ["erreur 2"] and suite(l[0]["t"] + 1) == [] and len(suite("n'importe")) == 3


def test_notification_renvoyee_quand_le_hub_revient(essai, monkeypatch):
    import passerelle_kit as pk
    app, _ = essai
    kit, recus, reponses = app.kit, [], [(502, {}), (503, {}), (200, {})]
    kit.notification("alerte", "Alerte", {"quoi": "Quoi"})
    monkeypatch.setattr(pk, "ATTENTES_NOTIFICATION", (0.01, 0.01, 0.01))
    monkeypatch.setattr(kit, "_appeler_hub", lambda m, c, corps=None, u=None, delai=4: recus.append(corps) or reponses.pop(0))
    assert kit.notifier("alerte", quoi="x") is True
    for _ in range(100):
        if not reponses:
            break
        time.sleep(0.01)
    assert len(recus) == 3 and len({r["cle"] for r in recus}) == 1      # la même, reconnue par le hub
    reponses[:] = [(502, {"erreur": "non"})]
    assert kit.notifier("alerte", attendre=True, quoi="y") == (False, "non") and len(recus) == 4


def test_version_et_reglages_relus_quand_le_fichier_change(essai):
    app, _ = essai
    kit = app.kit
    v = kit.version()
    assert v and kit.version() == v
    f = kit.dossier / "nv.json"
    f.write_text('[{"version": "9.9.9"}]')
    kit.fichier_nouveautes = f
    assert kit.version() == "9.9.9"
    f.write_text('[{"version": "9.10.0"}]')
    assert kit.version() == "9.10.0"
    f.write_text("abîmé")
    assert kit.version() == ""
    kit._reglages_enregistres()["truc"] = 1            # une copie : la mémoire du kit ne change pas
    assert "truc" not in kit._reglages_enregistres()


def test_kit_node_ne_perd_rien(tmp_path):
    """Les mêmes règles côté Node (tests/ne_rien_perdre.mjs)."""
    import shutil
    import subprocess
    if not shutil.which("node"):
        pytest.skip("node absent")
    r = subprocess.run(["node", "--no-warnings", str(Path(__file__).with_name("ne_rien_perdre.mjs")), str(tmp_path)],
                       capture_output=True, text=True, timeout=60)
    assert r.returncode == 0 and "tout est bon" in r.stdout, r.stdout + r.stderr


def test_kit_node_sans_express(tmp_path):
    """Un site node:http nu, avec une partie ouverte qui n'atteint jamais le kit (tests/sans_express.mjs)."""
    import shutil
    import subprocess
    if not shutil.which("node"):
        pytest.skip("node absent")
    r = subprocess.run(["node", "--no-warnings", str(Path(__file__).with_name("sans_express.mjs")), str(tmp_path)],
                       capture_output=True, text=True, timeout=60)
    assert r.returncode == 0 and "tout est bon" in r.stdout, r.stdout + r.stderr
