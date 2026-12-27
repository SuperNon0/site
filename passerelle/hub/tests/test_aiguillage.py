"""Aiguillage (27/12/2026) : ce qui porte un jeton ne fait plus travailler Authentik, sans rien ouvrir de plus."""
from pathlib import Path

import pytest

CONF = Path(__file__).resolve().parents[2] / "aiguillage" / "passerelle.conf.template"


@pytest.fixture
def sites(app):
    from hub.db import get_db
    with app.app_context():
        db = get_db()
        db.executemany("INSERT INTO sites (nom, sous_domaine, cible, type, chemins_publics) VALUES (?, ?, ?, ?, ?)", [
            ("BotPanel", "botpanel", "http://192.168.0.5:8080", "protege", "/api/notify\n/api/mcp$\n/mcp"),
            ("PDF", "pdf", "http://192.168.0.6:8080", "protege", ""),
            ("Tout sauf", "sauf", "http://192.168.0.7:8080", "protege", "!/admin"),
            ("Lien", "lien", "https://ailleurs.fr", "lien", ""),
        ])
        db.commit()


def ou(client, app, hote, adresse):
    r = client.get("/api/interne/aiguillage", headers={"Host": f"{hote}.{app.config['HUB'].DOMAINE}", "X-Adresse": adresse})
    return r.status_code, r.headers.get("X-Cible")


@pytest.mark.parametrize("adresse", ["/api/mcp", "/api/mcp?x=1", "/api/notify", "/api/notify/abc", "/mcp"])
def test_adresse_ouverte_va_droit_au_site(client, app, sites, adresse):
    assert ou(client, app, "botpanel", adresse) == (204, "http://192.168.0.5:8080")


@pytest.mark.parametrize("adresse", ["/", "/reglages", "/api/mcp/autre", "/api/notifyx", "/mcp/../reglages", "/mcp/%2e%2e/reglages",
                                     "/mcp//x", "/mcp/.env", "", "mcp", "/mcp\\x", "/mcp;/x"])
def test_le_reste_passe_par_authentik(client, app, sites, adresse):
    assert ou(client, app, "botpanel", adresse) == (403, None)


def test_sites_sans_adresse_ouverte_et_inconnus(client, app, sites):
    for hote in ("pdf", "lien", "inconnu", "botpanel.x"):
        assert ou(client, app, hote, "/api/mcp") == (403, None)
    assert ou(client, app, "sauf", "/api/x")[0] == 204 and ou(client, app, "sauf", "/admin")[0] == 403


def test_pas_ouvert_depuis_internet():
    """L'adresse interne n'est pas dans les adresses ouvertes du hub : Authentik demande la connexion."""
    import re
    from hub.sites import SKIP_HUB
    assert not any(re.search(r, "/api/interne/aiguillage") for r in SKIP_HUB.split("\n"))


def test_reglages_nginx():
    c = CONF.read_text(encoding="utf-8")
    direct = c.split("location @jeton {")[1].split("\n    }")[0]
    for entete in ("Username", "Groups", "Email", "Name", "Uid", "Jwt", "Entitlements"):
        assert f'proxy_set_header X-Authentik-{entete} "";' in direct
    assert c.count('proxy_set_header X-Passerelle-Cle "";') == 2      # partout, et sur le chemin direct
    assert "error_page 401 403 500 = @authentik;" in direct           # le moindre doute : comme avant
    vers = c.split('map "$est_hub$uri" $vers {')[1].split("}")[0]
    assert "sante" not in vers                                        # BotPanel surveille Authentik avec /sante
    assert "server authentik-server:9000 resolve;" in c and "server hub:8000 resolve;" in c
    assert c.count("{") - c.count("${") == c.count("}") - c.count("${")


def test_304_avec_une_etiquette_affaiblie(client):
    """nginx et Cloudflare écrivent « W/ » devant l'étiquette d'un fichier compressé : le navigateur la renvoie ainsi."""
    r = client.get("/commun/v1/rendu.js")
    assert client.get("/commun/v1/rendu.js", headers={"If-None-Match": "W/" + r.headers["ETag"]}).status_code == 304
    assert client.get("/commun/v1/rendu.js", headers={"If-None-Match": '"autre"'}).status_code == 200


def test_journal_sans_bruit():
    from hub import gunicorn_conf as g
    assert "/api/agent/v1/battement" in g.SANS_BRUIT and g.workers == 2 and g.threads == 8
    dockerfile = (Path(__file__).resolve().parents[1] / "Dockerfile").read_text()
    assert '"hub/gunicorn_conf.py"' in dockerfile


# ------------------------------------------------------------------ surveillance : pas trois demandes pour une
def test_site_sans_page_de_statut(monkeypatch):
    from hub.modules.statut import surveillance as S
    vues, codes = [], {"/statut": 404, "/sante": 404, "/": 302}

    class R:
        def __init__(self, c): self.status_code = c
        def json(self): raise ValueError
    monkeypatch.setattr(S, "_SANS_STATUT", {})
    monkeypatch.setattr(S.requests, "get", lambda url, **k: vues.append(url.split(":80")[1]) or R(codes[vues[-1]]))
    assert S.relever("http://10.0.0.9:80")[0] and vues == ["/statut", "/sante", "/"]
    vues.clear()
    assert S.relever("http://10.0.0.9:80")[0] and vues == ["/"]                  # on sait où demander
    vues.clear()
    codes["/"] = 502
    assert not S.relever("http://10.0.0.9:80")[0] and vues == ["/", "/statut", "/sante", "/"]    # panne : tour complet
    S._SANS_STATUT["http://10.0.0.9:80"] = ("/", S.time.monotonic() - S.SANS_STATUT_S - 1)
    vues.clear()
    codes["/"] = 200
    S.relever("http://10.0.0.9:80")
    assert vues[0] == "/statut"                 # une page de statut a pu être ajoutée : on regarde de temps en temps
