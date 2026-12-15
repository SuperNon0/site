"""Téléphone : une appli à part (super-nono.cc/telephone/), à mettre sur l'écran d'accueil de l'iPhone.

Un écran d'accueil façon iPhone avec les icônes des sites. Les sites s'ouvrent DANS l'appli (cadres) :
une seule connexion pour tous (sur iPhone, chaque appli de l'écran d'accueil a ses propres cookies),
et un site déjà ouvert reste chargé quand on passe à un autre. Ses réglages (fond d'écran, ordre des
icônes, dock…) sont à elle seule, gardés par personne. Voir LISEZMOI.md."""

from __future__ import annotations

import json

from flask import Response, current_app, jsonify, redirect, render_template, request, send_file

from ...db import get_db
from ...identite import connecte, visiteur
from ...outils import cfg, json_err
from ...sites import site_visible
from .. import Contrat, Nav, blueprint
from . import icones

bp = blueprint("telephone", __name__)

SCHEMA = """
CREATE TABLE IF NOT EXISTS telephone_reglages (
    email    TEXT PRIMARY KEY,
    donnees  TEXT NOT NULL DEFAULT '{}',
    maj_le   TEXT NOT NULL DEFAULT (datetime('now'))
);
"""

# Une photo de fond (réduite par le téléphone avant l'envoi) + l'ordre des icônes : largement assez.
TAILLE_MAX = 3 * 1024 * 1024

CONTRAT = Contrat(
    id="telephone", titre="Téléphone",
    description="Une appli iPhone à part : écran d'accueil avec les icônes des sites, ouverts dans l'appli.",
    nav=[Nav("Appli téléphone", "/telephone/", "grid", "telephone", ordre=15)],
    raccourcis=lambda v: [{"titre": "Appli téléphone", "sous": "Tes sites façon iPhone", "icone": "grid",
                           "href": "/telephone/"}],
    schema=SCHEMA,
)

# Couleur de chaque icône dessinée (pas de vert, règle de Noë) : la même pour un site, toujours.
TEINTES = ["lavande", "rose", "ambre", "corail", "or", "ciel", "indigo"]


def _sites(v) -> list[dict]:
    """Les sites que la personne peut ouvrir, avec ce qu'il faut pour leur icône."""
    c = cfg()
    lignes = get_db().execute("SELECT * FROM sites ORDER BY categorie = '', categorie, ordre, nom").fetchall()
    try:
        from ..statut import surveillance
        sante = surveillance.etats(get_db()) if v.admin else {}
    except Exception:  # noqa: BLE001 — l'écran s'affiche toujours
        sante = {}
    sites = [{"id": "hub", "nom": c.NOM_SITE or "Passerelle", "url": f"{c.HUB_URL}/", "icone": "home",
              "image": "/apple-touch-icon.png", "cadre": True, "teinte": "lavande", "panne": False}]
    for s in lignes:
        if not site_visible(s, v):
            continue
        url = s["lien"] or (f"https://{s['sous_domaine']}.{c.DOMAINE}/" if s["sous_domaine"] else "")
        if not url:
            continue
        # Un site du domaine s'ouvre dans l'appli (même connexion) ; un simple lien ailleurs s'ouvre à part.
        hote = url.split("//", 1)[-1].split("/", 1)[0].split(":", 1)[0].lower()
        du_domaine = hote == c.DOMAINE or hote.endswith("." + c.DOMAINE)
        image = f"https://{hote}/apple-touch-icon.png" if du_domaine and s["type"] == "protege" else ""
        etat = sante.get(s["id"])
        sites.append({"id": str(s["id"]), "nom": s["nom"], "url": url, "icone": s["icone"] or "compass",
                      "image": image, "cadre": du_domaine, "teinte": TEINTES[s["id"] % len(TEINTES)],
                      "panne": bool(etat and etat["etat"] == "panne")})
    return sites


def _reglages(email: str) -> dict:
    l = get_db().execute("SELECT donnees FROM telephone_reglages WHERE email = ?", (email,)).fetchone()
    try:
        return json.loads(l["donnees"]) if l else {}
    except ValueError:
        return {}


@bp.get("/telephone")
def sans_barre():
    return redirect("/telephone/", 301)


@bp.get("/telephone/")
@connecte
def ecran():
    return render_template("telephone/ecran.html", page="telephone")


@bp.get("/api/telephone/etat")
@connecte
def etat():
    v = visiteur()
    reg = _reglages(v.email)
    # Le téléphone a déjà ces réglages (ou plus récents) : on ne renvoie pas la photo à chaque ouverture.
    deja = request.args.get("t", type=int) or 0
    if deja and (reg.get("t") or 0) <= deja:
        reg = None
    return jsonify({"ok": True, "sites": _sites(v), "reglages": reg,
                    "version": current_app.config["VERSION"]})


@bp.put("/api/telephone/reglages")
@connecte
def sauver():
    brut = request.get_data(cache=False, as_text=True) or ""
    if len(brut) > TAILLE_MAX:
        return json_err("La photo est trop lourde.", 413)
    try:
        donnees = json.loads(brut)
    except ValueError:
        return json_err("Réglages illisibles.")
    if not isinstance(donnees, dict):
        return json_err("Réglages illisibles.")
    db = get_db()
    db.execute("INSERT INTO telephone_reglages (email, donnees, maj_le) VALUES (?, ?, datetime('now')) "
               "ON CONFLICT(email) DO UPDATE SET donnees = excluded.donnees, maj_le = excluded.maj_le",
               (visiteur().email, json.dumps(donnees, ensure_ascii=False)))
    db.commit()
    return jsonify({"ok": True})


# ---- Installation : ouvert sans connexion (règle PWA du projet, SKIP_HUB dans sites.py) ----

@bp.get("/telephone/manifest.webmanifest")
def manifeste():
    v = icones.empreinte()
    resp = jsonify({
        "name": "Mes sites", "short_name": "Mes sites", "description": "Tous tes sites, façon iPhone.",
        "id": "/telephone/", "lang": "fr", "start_url": "/telephone/", "scope": "/telephone/",
        "display": "standalone", "orientation": "portrait",
        "background_color": "#0b0f17", "theme_color": "#0b0f17",
        "icons": [
            {"src": f"/telephone/icone-192.png?v={v}", "sizes": "192x192", "type": "image/png"},
            {"src": f"/telephone/icone-512.png?v={v}", "sizes": "512x512", "type": "image/png"},
            {"src": f"/telephone/icone-maskable.png?v={v}", "sizes": "512x512", "type": "image/png",
             "purpose": "maskable"},
        ],
    })
    resp.mimetype = "application/manifest+json"
    resp.headers["Cache-Control"] = "no-cache"
    return resp


@bp.get("/telephone/icone-<nom>.png")
def icone(nom):
    if nom not in icones.FICHIERS:
        return Response(status=404)
    resp = send_file(icones.chemin(cfg(), nom), mimetype="image/png")
    resp.headers["Cache-Control"] = "public, max-age=86400"
    return resp


@bp.get("/telephone/sw.js")
def service_worker():
    """Garde l'écran sur le téléphone : il s'affiche tout de suite, puis se met à jour en douce."""
    corps = render_template("telephone/sw.js", version=current_app.config["VERSION"])
    resp = Response(corps, mimetype="text/javascript")
    resp.headers["Cache-Control"] = "no-cache"
    return resp
