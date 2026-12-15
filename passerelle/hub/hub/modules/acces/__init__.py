"""Accès (panel 2.7) : qui peut ouvrir quel site, et qui est dans quel groupe, sur une seule page.

Tout est écrit dans Authentik (le hub ne garde aucune liste de personnes) :
- l'accès d'un site = les règles de groupe de son application (sites.Synchro._regles) ;
- les membres d'un groupe = POST /core/groups/<uuid>/add_user/ et remove_user/ ;
- un nouveau groupe = POST /core/groups/.
Le groupe des admins ne se change jamais d'ici (comme le blocage des admins dans Membres) : il se
gère dans Authentik. Authentik refuse de toute façon d'ajouter quelqu'un à un groupe « superuser ».
"""

from __future__ import annotations

import re

from flask import jsonify, render_template, request

from ...authentik import AuthentikErreur
from ...db import get_db, journaliser
from ...identite import admin
from ...outils import ak, cfg, json_err, qui
from ...sites import Site, liste_groupes
from .. import Contrat, Nav, blueprint

bp = blueprint("acces", __name__)

CONTRAT = Contrat(
    id="acces", titre="Accès", js=True,
    description="Qui peut ouvrir chaque site, et qui est dans chaque groupe (écrit dans Authentik).",
    nav=[Nav("Personnes", "/panel/acces", "users", "acces", admin=True, ordre=40,
             sous="Accès aux sites, comptes")],
    raccourcis=lambda v: [{"titre": "Accès", "sous": "Qui ouvre quel site", "icone": "key", "href": "/panel/acces",
                           "mots": "acces groupes droits personnes famille"}] if v.admin else [],
)

NOM_GROUPE = re.compile(r"^[\w][\w .'-]{0,59}$")


def _lire() -> dict:
    """Sites, groupes et personnes, tels qu'Authentik les voit."""
    c, client = cfg(), ak()
    users = client.liste("/core/users/", type="internal", include_groups="true", ordering="name")
    groupes = client.liste("/core/groups/", ordering="name", include_users="false")
    personnes = []
    for u in users:
        if u["username"] == "akadmin":
            continue
        noms = [g["name"] for g in u.get("groups_obj") or []]
        personnes.append({"pk": u["pk"], "nom": u.get("name") or u["username"], "email": u.get("email") or "",
                          "actif": u["is_active"], "admin": c.GROUPE_ADMINS in noms or bool(u.get("is_superuser")),
                          "groupes": noms})
    gs = []
    for g in groupes:
        membres = [p for p in personnes if g["name"] in p["groupes"]]
        gs.append({"pk": g["pk"], "nom": g["name"], "admins": g["name"] == c.GROUPE_ADMINS or bool(g.get("is_superuser")),
                   "membres": membres})
    sites = []
    for s in get_db().execute("SELECT * FROM sites WHERE type = 'protege' ORDER BY ordre, nom").fetchall():
        voulus = liste_groupes(s["groupes"])
        ouvrent = [p for p in personnes if p["actif"] and (
            p["admin"] or (s["acces"] != "admins" and (not voulus or any(g in p["groupes"] for g in voulus))))]
        sites.append({"id": s["id"], "nom": s["nom"], "acces": s["acces"], "groupes": voulus,
                      "mode": "admins" if s["acces"] == "admins" else ("groupes" if voulus else "tous"),
                      "ouvrent": ouvrent})
    return {"sites": sites, "groupes": gs, "personnes": personnes}


@bp.get("/panel/acces")
@admin
def page():
    erreur, d = "", {"sites": [], "groupes": [], "personnes": []}
    try:
        d = _lire()
    except AuthentikErreur as exc:
        erreur = str(exc)
    return render_template("acces/page.html", **d, erreur_ak=erreur, groupe_admins=cfg().GROUPE_ADMINS, page="acces", rubrique="acces")


@bp.get("/api/panel/acces")
@admin
def api_lire():
    try:
        return jsonify({"ok": True, **_lire()})
    except AuthentikErreur as exc:
        return json_err(str(exc), 502)


@bp.put("/api/panel/acces/sites/<int:site_id>")
@admin
def api_site(site_id):
    """Change qui peut ouvrir un site : {mode: tous | admins | groupes, groupes: [...]}."""
    from ..sites import synchro
    d = request.get_json(silent=True) or {}
    mode = d.get("mode")
    if mode not in ("tous", "admins", "groupes"):
        return json_err("Choisis : tout le monde, les admins seulement, ou certains groupes.", 422)
    groupes = liste_groupes(", ".join(str(g) for g in d.get("groupes") or [])) if mode == "groupes" else []
    groupes = [g for g in groupes if g != cfg().GROUPE_ADMINS]     # les admins entrent toujours
    if mode == "groupes" and not groupes:
        return json_err("Coche au moins un groupe (les admins entrent toujours).", 422)
    if len(groupes) > 10 or any(len(g) > 60 or "|" in g for g in groupes):
        return json_err("Jusqu'à 10 groupes.", 422)
    db = get_db()
    ligne = db.execute("SELECT * FROM sites WHERE id = ? AND type = 'protege'", (site_id,)).fetchone()
    if not ligne:
        return json_err("Ce site n'existe plus.", 404)
    s = Site.depuis_ligne(ligne)
    s.acces, s.groupes = ("admins" if mode == "admins" else "membres"), ", ".join(groupes)
    try:
        prov, slug = synchro().modifier(ligne["ak_provider"], ligne["ak_app_slug"], s)
    except AuthentikErreur as exc:
        return json_err(str(exc), 502)
    db.execute("UPDATE sites SET acces = ?, groupes = ?, ak_provider = ?, ak_app_slug = ? WHERE id = ?",
               (s.acces, s.groupes, prov, slug, site_id))
    db.commit()
    texte = {"tous": "toute personne connectée", "admins": "les admins seulement",
             "groupes": f"{s.groupes} (et les admins)"}[mode]
    journaliser(qui(), f"accès de {ligne['nom']} : {texte}")
    from ..comptes import rafraichir_sans_erreur
    rafraichir_sans_erreur()
    return jsonify({"ok": True, "message": f"« {ligne['nom']} » : {texte}. Authentik l'applique dans la minute."})


def _groupe(pk: str) -> dict:
    if not re.fullmatch(r"[0-9a-fA-F-]{8,40}", pk or ""):
        raise AuthentikErreur("Groupe inconnu.", 404)
    return ak().get(f"/core/groups/{pk}/", include_users="false")


@bp.post("/api/panel/acces/groupes")
@admin
def api_creer_groupe():
    nom = str((request.get_json(silent=True) or {}).get("nom") or "").strip()
    if not NOM_GROUPE.match(nom) or "|" in nom:
        return json_err("Un nom court : lettres, chiffres, espaces (60 caractères au plus).", 422)
    try:
        client = ak()
        if client.groupe(nom):
            return json_err(f"Le groupe « {nom} » existe déjà.", 409)
        g = client.post("/core/groups/", {"name": nom})
    except AuthentikErreur as exc:
        return json_err(str(exc), 502)
    journaliser(qui(), f"a créé le groupe {nom}")
    return jsonify({"ok": True, "pk": g["pk"], "message": f"Groupe « {nom} » créé dans Authentik."})


@bp.post("/api/panel/acces/groupes/<pk>/membres")
@admin
def api_membre(pk):
    """Ajoute ({personne, dans: true}) ou retire ({personne, dans: false}) quelqu'un d'un groupe."""
    d = request.get_json(silent=True) or {}
    try:
        personne = int(d.get("personne"))
    except (TypeError, ValueError):
        return json_err("Choisis une personne.", 422)
    dans = bool(d.get("dans"))
    try:
        client = ak()
        g = _groupe(pk)
        if g["name"] == cfg().GROUPE_ADMINS or g.get("is_superuser"):
            return json_err("Les administrateurs se gèrent dans Authentik.", 400)
        u = client.get(f"/core/users/{personne}/")
        client.post(f"/core/groups/{g['pk']}/{'add_user' if dans else 'remove_user'}/", {"pk": personne})
    except AuthentikErreur as exc:
        return json_err(str(exc), exc.statut if exc.statut in (400, 404) else 502)
    nom = u.get("name") or u["username"]
    journaliser(qui(), f"{'a ajouté' if dans else 'a retiré'} {nom} {'au' if dans else 'du'} groupe {g['name']}")
    from ..comptes import rafraichir_sans_erreur
    rafraichir_sans_erreur()
    return jsonify({"ok": True, "message": f"{nom} {'est maintenant dans' if dans else 'ne fait plus partie de'} "
                                           f"« {g['name']} ». Prend effet à sa prochaine page ouverte."})
