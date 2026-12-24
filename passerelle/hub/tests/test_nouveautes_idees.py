"""2.5 Quoi de neuf et 3.7 Idées : relevés, « nouveau » depuis la dernière visite, lien avec l'agent."""

from __future__ import annotations

import json
from pathlib import Path

from markupsafe import escape
from test_agents import X, bat, brancher, sans_authentik, site  # noqa: F401


def test_quoi_de_neuf(app, client, adm, membre, site, sans_authentik, monkeypatch):  # noqa: F811
    from hub.modules import commun, nouveautes
    brancher(client, adm, site)
    with app.app_context():
        from hub.db import get_db
        get_db().execute("UPDATE agents SET connecte = 1 WHERE site_id = ?", (site,))
        get_db().commit()
    liste = [{"version": "0.2.0", "date": "2026-12-09", "titre": "Un nouveau bouton", "ajouts": ["Bouton A"],
              "corrections": ["Le menu ne clignote plus"]},
             {"version": "0.1.0", "date": "2026-12-01", "titre": "Premier jour", "points": ["Tout"]}]
    monkeypatch.setattr(commun, "appeler_site", lambda sid, m, chemin, corps=None, delai=6:
                        (200, {"nouveautes": liste}) if chemin == "/api/commun/nouveautes" else (404, {}))
    assert client.get("/panel/nouveautes", headers=membre).status_code == 403
    assert client.post("/api/panel/nouveautes/relever", headers={**adm, **X}).get_json()["ok"]
    html = client.get("/panel/nouveautes?tout=1", headers=adm).data.decode()
    assert "Un nouveau bouton" in html and "Bouton A" in html and "Le menu ne clignote plus" in html and "nv-tag\">Corrigé" in html
    # Celles du hub aussi (les 50 dernières : on cherche la plus récente, pas une vieille qui finit par sortir).
    du_hub = json.loads((Path(nouveautes.__file__).parents[2] / "nouveautes.json").read_text(encoding="utf-8"))[0]["titre"]
    assert "Premier jour" in html and str(escape(du_hub)) in html
    assert "Nouveau</span>" not in html                  # première visite : rien n'est marqué « nouveau »
    with app.app_context():
        get_db().execute("UPDATE nouveautes SET arrivee = datetime('now', '-2 hour')")
        get_db().execute("UPDATE nouveautes_visites SET le = datetime('now', '-1 hour')")
        get_db().commit()
        liste.insert(0, {"version": "0.3.0", "date": "2026-12-10", "titre": "Encore mieux"})
        nouveautes.relever()
        nouveautes.relever()                              # pas de doublon
        assert get_db().execute("SELECT COUNT(*) FROM nouveautes WHERE site_id = ?", (site,)).fetchone()[0] == 3
    html = client.get(f"/panel/nouveautes?site={site}", headers=adm).data.decode()
    assert html.count("Nouveau</span>") == 1 and html.index("Encore mieux") < html.index("Un nouveau bouton")
    assert "L&#39;interface commune" not in html         # filtre par site


def test_idees_par_l_agent(app, client, adm, membre, site):  # noqa: F811
    jeton = brancher(client, adm, site)
    bat(client, jeton)
    assert client.get("/panel/idees", headers=membre).status_code == 403
    r = client.post("/api/panel/idees/relever", headers={**adm, **X}).get_json()
    assert r["demandes"] == 1
    assert client.post("/api/panel/idees/relever", headers={**adm, **X}).get_json()["demandes"] == 0  # déjà demandé
    o = [x for x in bat(client, jeton).get_json()["ordres"] if x["action"] == "lire_idees"]
    assert len(o) == 1
    bat(client, jeton, resultats=[{"ordre": o[0]["id"], "etat": "fini",
                                   "resultat": {"idees": "# Idées\n\n- Mode sombre auto\n- Export PDF\n"}}])
    html = client.get("/panel/idees", headers=adm).data.decode()
    assert "Mode sombre auto" in html and "2 idées" in html and "Copier pour Claude" in html
    assert "Idées notées pour le site « Essai »" in html


def test_quoi_de_neuf_montre_les_plus_recentes(client, adm):
    """200 versions d'un coup : une page de 22 000 pixels sur le téléphone. 15, puis le reste sur demande."""
    from hub.modules import nouveautes
    with client.application.app_context():
        nouveautes.ranger(0, [{"version": f"1.{i}.0", "date": "2026-12-01", "titre": f"Version numéro {i}."} for i in range(40)])
    html = client.get("/panel/nouveautes", headers=adm).data.decode()
    assert html.count('class="nv-e') == 15 and "numéro 39." in html and "Voir les 25 plus anciennes" in html
    html = client.get("/panel/nouveautes?tout=1", headers=adm).data.decode()
    assert html.count('class="nv-e') == 40 and "plus anciennes" not in html
