"""Module « ia » : les sites demandent au hub, le hub demande à Claude. Sans vrai appel : un faux Anthropic répond."""

from __future__ import annotations

import base64
import json
from types import SimpleNamespace as N

import anthropic
import httpx2
import pytest

from test_agents import X, brancher, site  # noqa: F401

CLE_IA = "sk-ant-api03-" + "k" * 40
PNG = base64.b64encode(b"\x89PNG\r\n\x1a\n" + b"\0" * 20).decode()


class Faux:
    """Remplace le client Anthropic : garde les demandes, rend `suivante` (réponse ou erreur)."""

    def __init__(self):
        self.recues, self.cles, self.suivante = [], [], self.reponse("Bonjour")
        self.messages = N(create=self._create)

    def reponse(self, texte, entree=1000, sortie=500, stop="end_turn"):
        return N(content=[N(type="thinking", thinking=""), N(type="text", text=texte)], stop_reason=stop,
                 usage=N(input_tokens=entree, output_tokens=sortie, cache_creation_input_tokens=0, cache_read_input_tokens=None))

    def _create(self, **k):
        self.recues.append(k)
        if isinstance(self.suivante, Exception):
            raise self.suivante
        return self.suivante


@pytest.fixture()
def ia(app, client, adm, monkeypatch):
    from hub.modules import ia as M
    f = Faux()
    monkeypatch.setattr(M, "_client", lambda cle: f.cles.append(cle) or f)
    M._recentes.clear()
    r = client.post("/api/reglages", json={"ANTHROPIC_CLE": CLE_IA}, headers={**adm, **X})
    assert r.status_code == 200, r.get_json()
    return f


def erreur(classe, code, message="non"):
    return classe(message, response=httpx2.Response(code, request=httpx2.Request("POST", "http://x")), body=None)


def poser(client, jeton, **corps):
    return client.post("/api/site/v1/ia", json={"consigne": "Résume.", "texte": "Un texte", **corps},
                       headers={"Authorization": f"Bearer {jeton}"})


def test_un_site_demande(client, adm, site, ia):  # noqa: F811
    jeton = brancher(client, adm, site)
    r = poser(client, jeton, images=[{"type": "image/png", "donnees": PNG}], usage="lire un ticket")
    assert r.status_code == 200 and r.get_json() == {"ok": True, "texte": "Bonjour", "donnees": None}
    k = ia.recues[0]
    assert k["model"] == "claude-haiku-5-5" and k["system"] == "Résume." and ia.cles == [CLE_IA]
    assert [c["type"] for c in k["messages"][0]["content"]] == ["image", "text"]
    page = client.get("/parametres", headers=adm).get_data(as_text=True)
    assert "1 demande · moins de 0,01 $" in page
    assert CLE_IA not in page


def test_reponse_rangee(client, adm, site, ia):  # noqa: F811
    jeton, schema = brancher(client, adm, site), {"type": "object", "properties": {}, "additionalProperties": False}
    ia.suivante = ia.reponse(json.dumps({"total": 12.5}))
    assert poser(client, jeton, schema=schema).get_json()["donnees"] == {"total": 12.5}
    assert ia.recues[0]["output_config"]["format"] == {"type": "json_schema", "schema": schema}


def test_portes_fermees(client, adm, membre, site, ia):  # noqa: F811
    assert client.post("/api/site/v1/ia", json={"consigne": "a", "texte": "b"}).status_code == 401
    assert poser(client, "faux-jeton-" + "z" * 30).status_code == 401
    assert client.put("/api/ia/plafond", json={"plafond": "20"}, headers={**membre, **X}).status_code == 403
    assert client.post("/api/ia/essai", json={}, headers={**membre, **X}).status_code == 403
    assert ia.recues == []


def test_sans_cle(client, adm, site):  # noqa: F811
    r = poser(client, brancher(client, adm, site))
    assert r.status_code == 409 and r.get_json()["raison"] == "non_reglee"


def test_cle_mal_copiee(client, adm):
    r = client.post("/api/reglages", json={"ANTHROPIC_CLE": "abc"}, headers={**adm, **X})
    assert r.status_code == 422 and "sk-ant-" in r.get_json()["erreurs"]["ANTHROPIC_CLE"]


def test_plafond(app, client, adm, site, ia):  # noqa: F811
    jeton = brancher(client, adm, site)
    ia.suivante = ia.reponse("cher", entree=0, sortie=4_200_000)          # 2,10 $
    assert poser(client, jeton).status_code == 200
    assert poser(client, jeton).status_code == 200                       # 4,20 $ : encore sous 5 $
    assert client.put("/api/ia/plafond", json={"plafond": "2"}, headers={**adm, **X}).status_code == 200
    r = poser(client, jeton)
    assert r.status_code == 402 and r.get_json()["raison"] == "plafond" and len(ia.recues) == 2
    assert client.put("/api/ia/plafond", json={"plafond": "999"}, headers={**adm, **X}).status_code == 422
    from hub.modules import ia as M
    with app.app_context():                                              # un autre mois repart de zéro
        assert M.depense("2020-01") == 0 and round(M.depense(), 2) == 4.2


def test_prix():
    from hub.modules.ia import cout
    assert cout(100_000, 1_000_000) == pytest.approx(0.51)
    assert cout(100_001, 0) == pytest.approx(0.05, abs=1e-4)


def test_trop_de_demandes(client, adm, site, ia):  # noqa: F811
    jeton = brancher(client, adm, site)
    codes = [poser(client, jeton).status_code for _ in range(21)]
    assert codes == [200] * 20 + [429]


@pytest.mark.parametrize("corps", [
    {"consigne": " "}, {"texte": ""}, {"texte": "x" * 100_001}, {"schema": "non"},
    {"images": [{"type": "image/png", "donnees": "pas du base64"}]},
    {"images": [{"type": "image/jpeg", "donnees": PNG}]},                 # le type annoncé ment
    {"images": [{"type": "image/svg+xml", "donnees": PNG}]}, {"images": ["x"]},
    {"images": [{"type": "image/png", "donnees": PNG}] * 6}])
def test_demande_mal_faite(client, adm, site, ia, corps):  # noqa: F811
    r = poser(client, brancher(client, adm, site), **corps)
    assert r.status_code == 422 and r.get_json()["raison"] == "demande" and ia.recues == []


def test_grosse_photo_acceptee(client, adm, site, ia):  # noqa: F811
    """La limite habituelle du hub est de 64 Ko : ici, une photo de 3 Mo passe, mais seulement avec le jeton d'un site."""
    grosse = base64.b64encode(b"\xff\xd8\xff" + b"\0" * 3_000_000).decode()
    assert poser(client, brancher(client, adm, site), images=[{"type": "image/jpeg", "donnees": grosse}]).status_code == 200


def test_anthropic_ne_repond_pas_bien(app, client, adm, site, ia):  # noqa: F811
    jeton = brancher(client, adm, site)
    for exc, statut, raison in [
            (erreur(anthropic.AuthenticationError, 401), 502, "cle"),
            (erreur(anthropic.RateLimitError, 429), 429, "occupee"),
            (erreur(anthropic.BadRequestError, 400, "Your credit balance is too low"), 502, "credit"),
            (erreur(anthropic.InternalServerError, 500), 502, "erreur"),
            (anthropic.APITimeoutError(request=httpx2.Request("POST", "http://x")), 502, "erreur")]:
        ia.suivante = exc
        r = poser(client, jeton)
        assert (r.status_code, r.get_json()["raison"]) == (statut, raison)
    from hub.modules import ia as M
    with app.app_context():
        assert M.depense() == 0
    # Payé même quand la réponse ne sert pas
    for stop, raison in (("refusal", "refus"), ("max_tokens", "incomplete")):
        ia.suivante = ia.reponse("", stop=stop)
        assert poser(client, jeton).get_json()["raison"] == raison
    with app.app_context():
        assert M.depense() > 0


def test_essai_depuis_le_hub(client, adm, ia):
    r = client.post("/api/ia/essai", json={}, headers={**adm, **X})
    assert r.status_code == 200 and r.get_json()["message"] == "Bonjour"
    assert "Essais depuis le hub" in client.get("/parametres", headers=adm).get_data(as_text=True)
