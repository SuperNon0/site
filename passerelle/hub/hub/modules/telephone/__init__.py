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
from ...outils import cfg, json_err, lire_json
from ... import marque
from ...sites import site_visible
from .. import Contrat, Section, blueprint
from . import icones
from ..logos import empreinte_site, logo_hub, logo_site, svg_logo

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
    # Plus dans le menu de gauche (Noë, 17/12/2026 : sur l'ordinateur, il cliquait dessus sans le vouloir) : l'appli
    # s'ouvre depuis Paramètres → Appli « Mes sites », ou Ctrl K.
    sections=[Section("telephone", "Appli « Mes sites »", "grid", "compte", "telephone/section.html",
                      aide="Une appli à part pour l'iPhone : tes sites en icônes, comme un écran d'accueil, ouverts dans "
                           "l'appli avec une seule connexion. Ouvre-la sur le téléphone, puis Partager → « Sur l'écran "
                           "d'accueil ».", sous="Tes sites façon iPhone", ordre=31)],
    raccourcis=lambda v: [{"titre": "Appli téléphone", "sous": "Tes sites façon iPhone", "icone": "grid",
                           "href": "/telephone/"}],
    schema=SCHEMA,
)

# Couleur de chaque icône dessinée (pas de vert, règle de Noë) : la même pour un site, toujours.
TEINTES = ["lavande", "rose", "ambre", "corail", "or", "ciel", "indigo"]


def _sites(v, details: bool = False) -> list[dict]:
    """Les sites que la personne peut ouvrir, avec ce qu'il faut pour leur icône.

    details=True (liste du lanceur MultiOutils, /api/lanceur/sites) ajoute pour chacun : numero (0 = le hub),
    ordre, etat (ok | panne | maintenance), version, nouvelle_version et agent (branché ou non). Une seule
    source pour l'appli « Mes sites » et le lanceur : jamais deux listes."""
    c = cfg()
    db = get_db()
    lignes = db.execute("SELECT * FROM sites ORDER BY categorie = '', categorie, ordre, nom").fetchall()
    try:
        from ..statut import surveillance
        sante = surveillance.etats(db) if v.admin or details else {}
    except Exception:  # noqa: BLE001 — l'écran s'affiche toujours
        sante = {}
    sites = [{"id": "hub", "nom": c.NOM_SITE or "Passerelle", "url": f"{c.HUB_URL}/", "icone": "home",
              "image": f"/marque/icone-192.png?v={marque.empreinte(c.NOM_SITE)}", "cadre": True, "teinte": "lavande", "panne": False,
              "logo": svg_logo(logo_hub())}]
    rangs = {"hub": 0}
    for s in lignes:
        if not site_visible(s, v):
            continue
        url = s["lien"] or (f"https://{s['sous_domaine']}.{c.DOMAINE}/" if s["sous_domaine"] else "")
        if not url:
            continue
        # Un site du domaine s'ouvre dans l'appli (même connexion) ; un simple lien ailleurs s'ouvre à part.
        hote = url.split("//", 1)[-1].split("/", 1)[0].split(":", 1)[0].lower()
        du_domaine = hote == c.DOMAINE or hote.endswith("." + c.DOMAINE)
        # Le logo dessiné par le hub (module logos) : aussi l'image du lanceur Multi-outils.
        image = f"/marque/site-{s['id']}-192.png?v={empreinte_site(s)}" if s["type"] == "protege" else ""
        etat = sante.get(s["id"])
        sites.append({"id": str(s["id"]), "nom": s["nom"], "url": url, "icone": s["icone"] or "compass",
                      "image": image, "cadre": du_domaine, "teinte": TEINTES[s["id"] % len(TEINTES)],
                      "panne": bool(etat and etat["etat"] == "panne") and v.admin,
                      "logo": svg_logo(logo_site(s)) if s["type"] != "lien" else ""})
        rangs[str(s["id"])] = len(rangs)
    if details:
        _details(sites, rangs, sante)
    return sites


def _details(sites: list[dict], rangs: dict, sante: dict) -> None:
    """Ajoute à chaque site ce que le lanceur affiche : état, version, nouvelle version, agent."""
    from ..maintenance import active as en_maintenance
    from ..version import version as version_hub
    agents = {a["site_id"]: a for a in get_db().execute("SELECT * FROM agents")}
    for s in sites:
        numero = 0 if s["id"] == "hub" else int(s["id"])
        a = agents.get(numero)
        etat_agent = lire_json(a["etat"], {}) if a else {}
        maj = lire_json(a["maj_dispo"], {}) if a else {}
        surv = sante.get(numero)
        if en_maintenance(numero):
            etat = "maintenance"
        elif s["panne"] or (surv is not None and surv["etat"] == "panne"):
            etat = "panne"
        else:
            etat = "ok"
        s.update({
            "numero": numero, "ordre": rangs.get(s["id"], 999), "etat": etat,
            "version": version_hub() if numero == 0 else str(etat_agent.get("version") or ""),
            "nouvelle_version": str(maj.get("version") or "") if int(maj.get("nombre") or 0) > 0 else "",
            # Branché : un agent a déjà donné des nouvelles et n'a pas été coupé.
            "agent": numero == 0 or bool(a and not a["revoque"] and a["vu_le"]),
        })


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
    garde = reg.get("t") or 0      # de quand date ce que le compte garde : le téléphone renvoie le sien s'il est plus récent
    # Le téléphone a déjà ces réglages (ou plus récents) : on ne renvoie pas la photo à chaque ouverture.
    deja = request.args.get("t", type=int) or 0
    if deja and (reg.get("t") or 0) <= deja:
        reg = None
    return jsonify({"ok": True, "sites": _sites(v), "reglages": reg, "garde": garde,
                    "version": current_app.config["VERSION"]})


@bp.put("/api/telephone/reglages")
@connecte
def sauver():
    # Le hub refuse tout envoi de plus de 64 Ko, sauf ici : sans ça la photo n'était jamais gardée sur le compte.
    request.max_content_length = TAILLE_MAX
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
    # Le téléphone n'envoie sa photo que si elle a changé ; sinon son empreinte, et on garde celle du compte.
    pareille = donnees.pop("photo_pareille", None)
    if pareille:
        avant = _reglages(visiteur().email)
        if not avant.get("photo") or avant.get("photo_empreinte") != pareille:
            return json_err("Renvoie la photo.", 409)
        donnees["photo"], donnees["photo_empreinte"] = avant["photo"], pareille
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
