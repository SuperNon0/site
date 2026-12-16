"""Mode intégré (contrat « hôte » v1) : publié dans l'interface commune, et la page « Hôte d'essai »."""

from conftest import entetes


def test_integre_publie(client, adm):
    js = client.get("/commun/v1/commun.js", headers=adm).get_data(as_text=True)
    # Le début du mode intégré est avant Encre (lu avant l'affichage), le contrat est dans le dessin commun.
    assert js.index("passerelle_integre") < js.index("const Recherche")
    assert "C.hote" in js
    seul = client.get("/commun/v1/integre.js", headers=adm)
    assert seul.status_code == 200 and b"passerelleHote" in seul.data
    css = client.get("/commun/v1/commun.css", headers=adm).get_data(as_text=True)
    assert "html.integre .side" in css
    m = client.get("/commun/v1/manifeste.json", headers=adm).get_json()
    assert "integre.js" in m["fichiers"]


def test_hub_charge_integre_avant_affichage(client, adm):
    html = client.get("/", headers=adm).get_data(as_text=True)
    assert '<script src="/commun/v1/integre.js' in html
    assert 'data-hub-numero="' in html


def test_page_hote_essai(client, adm):
    r = client.get("/hote-essai", headers=adm)
    assert r.status_code == 200
    html = r.get_data(as_text=True)
    assert 'id="hote-cadre"' in html and "/static/m/hote/hote.js" in html


def test_page_hote_essai_admins_seulement(client):
    assert client.get("/hote-essai", headers=entetes("ami@exemple.fr", admin=False)).status_code == 403
