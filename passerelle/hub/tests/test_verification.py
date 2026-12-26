"""B17 : un site ne redéfinit pas les éléments communs d'Encre (sinon un changement du hub ne s'y voit pas)."""
from hub.modules.verification import surcharges


def test_barre_redefinie_reperee():
    css = "@media (max-width: 999px) { .tabbar { left: 0; border-radius: 0 } .tabbar .tab { max-width: 120px } }"
    assert surcharges(css) == [".tabbar", ".tab"]


def test_jetons_et_flou_maison_reperes():
    assert surcharges(":root { --accent: #f00; --accent2: var(--ok) } .savebar { backdrop-filter: blur(4px) }") == \
        ["--accent", "flou maison (backdrop-filter)"]


def test_classe_a_soi_permise():
    css = "/* .tabbar { } */ .feuille.bp-aide .feuille-c { min-width: 0 } .tab-x { } .bp-carte .titre { }"
    assert surcharges(css) == []


def test_etat_d_encre_reste_une_redefinition():
    assert surcharges(".tab.on .ti { background: red }") == [".tab"]


# ------------------------------------------------------------------ ce qui s'affiche sur les cartes (22/12/2026)
def _site(app, nom, branche=True):
    from hub.db import get_db
    with app.app_context():
        db = get_db()
        sid = db.execute("INSERT INTO sites (nom, sous_domaine, type, cible, lien) VALUES (?, ?, 'protege', "
                         "'http://10.0.0.9:80', ?)", (nom, nom.lower(), f"https://{nom.lower()}.exemple.fr")).lastrowid
        if branche:
            db.execute("INSERT INTO agents (site_id, jeton, cle, vu_le, connecte) VALUES (?, ?, 'k', datetime('now'), 1)",
                       (sid, "j" + nom))
        db.commit()
    return sid


def _points(**ko):
    from hub.modules.verification import POINTS
    return [{"id": p[0], "ref": p[1], "titre": p[2], "ok": p[0] not in ko, "phrase": ko.get(p[0], "")} for p in POINTS]


def _vieillir(heures):
    from hub.db import get_db
    get_db().execute("UPDATE verifications SET le = datetime('now', ?)", (f"-{heures} hours",))
    get_db().commit()


def test_une_panne_ne_laisse_pas_de_faux_probleme(app, monkeypatch):
    from hub.modules import verification as v
    sid = _site(app, "Cine")
    etat = {"res": _points(statut="hub injoignable"), "n": 0}

    def tout(_self):
        etat["n"] += 1
        return [dict(r) for r in etat["res"]]
    monkeypatch.setattr(v.Verif, "tout", tout)
    with app.app_context():
        nb = lambda: len(v.problemes_du_site(sid)["problemes"])  # noqa: E731
        v.verifier_en_retard()
        assert nb() == 0                      # vu une fois : à confirmer
        etat["res"] = _points()
        v.verifier_en_retard()
        assert nb() == 0 and etat["n"] == 2   # la panne est passée : rien ne reste
        v.verifier_en_retard()
        assert etat["n"] == 2                 # tout va bien : plus rien avant demain
        _vieillir(25)
        etat["res"] = _points(sw="absent")
        v.verifier_en_retard()
        v.verifier_en_retard()
        assert nb() == 1                      # un vrai problème s'affiche au second passage
        v.verifier_en_retard()
        assert etat["n"] == 4
        etat["res"] = _points()
        _vieillir(2)
        v.verifier_en_retard()
        assert nb() == 0                      # corrigé : parti dans l'heure


def test_rien_juste_apres_un_demarrage(app, monkeypatch):
    from hub.modules import agents, verification as v
    _site(app, "Cine")
    monkeypatch.setattr(agents, "_DEMARRE", agents.time.monotonic())
    monkeypatch.setattr(v.Verif, "tout", lambda _s: (_ for _ in ()).throw(AssertionError("trop tôt")))
    with app.app_context():
        v.verifier_en_retard()
        assert v.get_db().execute("SELECT COUNT(*) FROM verifications").fetchone()[0] == 0


def test_un_site_sans_agent_n_a_pas_de_probleme(app, client, adm):
    from hub.modules import verification as v
    sid = _site(app, "PDF", branche=False)
    with app.app_context():
        v.get_db().execute("INSERT INTO verifications (site_id, resultats) VALUES (?, ?)",
                           (sid, v.json.dumps(_points(agent="Aucun agent"))))
        v.get_db().commit()
        assert v.problemes_du_site(sid) is None and v.sites_a_verifier() == []
    page = client.get("/panel", headers=adm).get_data(as_text=True)
    assert "PDF" in page and "pn-pb" not in page


class _Rep:
    def __init__(self, code=200, texte="", **entetes):
        self.status_code, self.text = code, texte
        self.headers = {"Content-Type": "text/html", **entetes}


def test_accueil_qui_renvoie_ailleurs(app, monkeypatch):
    """BotPanel : « / » renvoie vers /dashboard, c'est là que l'icône iPhone est posée par l'interface commune."""
    from hub.modules import verification as v
    sid = _site(app, "BotPanel")
    pages = {"/": _Rep(307, Location="/dashboard"),
             "/dashboard": _Rep(200, '<head><script src="/commun/v1/commun.js?v=2"></script></head>')}
    monkeypatch.setattr(v.Verif, "get", lambda self, chemin, entetes=None, base=None: pages[chemin])
    monkeypatch.setattr(v.Verif, "_png", lambda self, src: (180, 180, False))
    with app.test_request_context():
        assert v.Verif(sid).apple()["ok"] is True
        assert v.Verif(sid).surcharge()["ok"] is True


def test_faux_entetes(app, monkeypatch):
    from hub.modules import verification as v
    sid = _site(app, "FuelLog")
    codes = {"/": 401, "/api/commun/contrat": 404}
    monkeypatch.setattr(v.Verif, "get", lambda self, chemin, entetes=None, base=None: _Rep(codes[chemin]))
    with app.app_context():
        assert v.Verif(sid).entetes()["ok"] is True      # adresse absente : rien n'est ouvert
        for chemin, code in (("/", 200), ("/", 404), ("/api/commun/contrat", 200)):
            avant, codes[chemin] = codes[chemin], code
            assert v.Verif(sid).entetes()["ok"] is False
            codes[chemin] = avant


def test_site_sans_agent_pas_un_probleme(app):
    from hub.db import get_db
    from hub.modules import verification as v
    sid = _site(app, "Pdf", branche=False)
    with app.app_context():
        assert v.Verif(sid).agent_()["ok"] is False
        get_db().execute("UPDATE sites SET sans_agent = 1 WHERE id = ?", (sid,))
        assert v.Verif(sid).agent_()["ok"] is None


def test_animation_commune_refaite():
    """Un site ne redéfinit pas un bloc d'animation du hub ; une classe à lui posée dessus reste permise."""
    assert surcharges(".an-capsule { background: red } .an-sw.on::before { top: 0 }") == [".an-capsule", ".an-sw"]
    assert surcharges(".an-capsule.cine-minuteur { top: 0 } .cine-an .x { top: 0 }") == []
