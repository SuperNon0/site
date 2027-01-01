"""Personnes (panel 2.7, refait le 17/12/2026 à la demande de Noë) : qui peut ouvrir quel site, sans groupes ni rôles.

Les sites de Noë sont presque tous pour lui seul ; parfois il en partage un avec quelques personnes (10 au plus).
Donc, pour chaque site, un seul choix :
- « Moi seul » : seuls les administrateurs l'ouvrent (acces = admins). Noë est admin ; il peut en nommer d'autres
  dans Authentik, ils entrent partout ;
- « Moi et ces personnes » : les personnes cochées l'ouvrent aussi.

Pour Authentik, « ces personnes » sont les membres d'un groupe propre au site, que le hub crée et remplit tout seul
(nom « acces-<sous-domaine> », gardé dans sites.groupes). Noë ne voit jamais ce groupe : il coche des prénoms.
Un ancien réglage (« tout le monde », groupes choisis à la main) reste tel quel jusqu'au premier changement, qui le
remplace par la liste des personnes qui l'ouvraient.

Tout est écrit dans Authentik (le hub ne garde aucune liste de personnes).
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
    id="acces", titre="Personnes", js=True,
    description="Qui peut ouvrir chaque site : moi seul, ou moi et quelques personnes (écrit dans Authentik).",
    nav=[Nav("Personnes", "/panel/acces", "users", "acces", admin=True, ordre=40,
             sous="Qui ouvre quel site")],
    raccourcis=lambda v: [{"titre": "Personnes", "sous": "Qui ouvre quel site", "icone": "users", "href": "/panel/acces",
                           "mots": "acces droits personnes partager famille amis"}] if v.admin else [],
)

PREFIXE = "acces-"
MAX_PERSONNES = 10


def nom_groupe(sous_domaine: str) -> str:
    return PREFIXE + re.sub(r"[^a-z0-9-]", "-", (sous_domaine or "site").lower())[:50]


def _mode(s, groupes: list[str]) -> str:
    if s["acces"] == "admins":
        return "seul"
    if len(groupes) == 1 and groupes[0].startswith(PREFIXE):
        return "personnes"
    return "ancien"


def _lire(client=None) -> dict:
    """Sites et personnes, tels qu'Authentik les voit."""
    c, client = cfg(), client or ak()
    users = client.liste("/core/users/", type="internal", include_groups="true", ordering="name")
    personnes = []
    for u in users:
        if u["username"] == "akadmin":
            continue
        noms = [g["name"] for g in u.get("groups_obj") or []]
        personnes.append({"pk": u["pk"], "nom": u.get("name") or u["username"], "email": u.get("email") or "",
                          "actif": u["is_active"], "admin": c.GROUPE_ADMINS in noms or bool(u.get("is_superuser")),
                          "groupes": noms, "sites": []})
    sites = []
    for s in get_db().execute("SELECT * FROM sites WHERE type = 'protege' ORDER BY ordre, nom").fetchall():
        voulus = liste_groupes(s["groupes"])
        ouvrent = [p for p in personnes if p["actif"] and (
            p["admin"] or (s["acces"] != "admins" and (not voulus or any(g in p["groupes"] for g in voulus))))]
        invites = [p for p in ouvrent if not p["admin"]]
        site = {"id": s["id"], "nom": s["nom"], "icone": s["icone"], "mode": _mode(s, voulus), "groupes": voulus,
                "ouvrent": ouvrent, "invites": [p["pk"] for p in invites],
                # Ancien « tout le monde » : n'importe quel compte, même futur, l'ouvre.
                "tout_le_monde": s["acces"] != "admins" and not voulus}
        sites.append(site)
        for p in invites:
            p["sites"].append({"id": s["id"], "nom": s["nom"]})
    personnes.sort(key=lambda p: (not p["admin"], p["nom"].lower()))
    return {"sites": sites, "personnes": personnes}


def _site(site_id: int):
    return get_db().execute("SELECT * FROM sites WHERE id = ? AND type = 'protege'", (site_id,)).fetchone()


def appliquer(site_id: int, pks: list[int], client=None, par: str = "") -> str:
    """Pose l'accès d'un site : personne de cochée = « Moi seul » ; sinon « Moi et ces personnes ». Rend une phrase."""
    from ..sites import synchro
    client = client or ak()
    ligne = _site(site_id)
    if not ligne:
        raise LookupError("Ce site n'existe plus.")
    pks = sorted({int(p) for p in pks})
    if len(pks) > MAX_PERSONNES:
        raise ValueError(f"{MAX_PERSONNES} personnes au plus par site.")
    voulus = liste_groupes(ligne["groupes"])
    nom = voulus[0] if len(voulus) == 1 and voulus[0].startswith(PREFIXE) else nom_groupe(ligne["sous_domaine"])
    g = client.groupe(nom)
    if pks and g is None:
        g = client.post("/core/groups/", {"name": nom})
    if g is not None:
        # Le groupe du site contient exactement les personnes cochées.
        dedans = {u["pk"] for u in client.liste("/core/users/", type="internal", include_groups="true")
                  if any(x.get("name") == nom for x in u.get("groups_obj") or [])}
        for pk in set(pks) - dedans:
            client.post(f"/core/groups/{g['pk']}/add_user/", {"pk": pk})
        for pk in dedans - set(pks):
            client.post(f"/core/groups/{g['pk']}/remove_user/", {"pk": pk})
    s = Site.depuis_ligne(ligne)
    s.acces, s.groupes = ("membres", nom) if pks else ("admins", "")
    prov, slug = synchro().modifier(ligne["ak_provider"], ligne["ak_app_slug"], s)
    db = get_db()
    db.execute("UPDATE sites SET acces = ?, groupes = ?, ak_provider = ?, ak_app_slug = ? WHERE id = ?",
               (s.acces, s.groupes, prov, slug, site_id))
    db.commit()
    texte = f"moi et {len(pks)} personne{'s' if len(pks) > 1 else ''}" if pks else "moi seul"
    journaliser(par or qui(), f"accès de {ligne['nom']} : {texte}")
    return f"« {ligne['nom']} » : {texte}. Authentik l'applique dans la minute."


def ajouter(pk: int, sites: list[int], client) -> None:
    """Ouvre ces sites à une personne sans rien changer pour les autres (demande acceptée). Un site déjà ouvert à tous,
    ou qui n'existe plus, est laissé."""
    connus = {s["id"]: s for s in _lire(client)["sites"]}
    for i in sites:
        s = connus.get(i)
        if s and not s["tout_le_monde"] and pk not in s["invites"]:
            appliquer(i, sorted({*s["invites"], pk}), client, par="panel")      # lancé aussi sans personne connectée


@bp.get("/panel/acces")
@admin
def page():
    return render_template("acces/page.html", page="acces", rubrique="acces", lien_authentik=cfg().lien_admin_authentik)


@bp.get("/api/panel/acces/liste")
@admin
def api_liste():
    """Les cartes de la page Personnes, demandées une fois la page affichée : elle n'attend plus Authentik."""
    erreur, d = "", {"sites": [], "personnes": []}
    try:
        d = _lire()
    except AuthentikErreur as exc:
        erreur = str(exc)
    return jsonify({"ok": True, "n": len(d["personnes"]) if not erreur else "",
                    "html": render_template("acces/_liste.html", **d, erreur_ak=erreur)})


@bp.get("/api/panel/acces")
@admin
def api_lire():
    try:
        return jsonify({"ok": True, **_lire()})
    except AuthentikErreur as exc:
        return json_err(str(exc), 502)


def _entiers(valeurs) -> list[int] | None:
    try:
        return [int(x) for x in valeurs or []]
    except (TypeError, ValueError):
        return None


@bp.put("/api/panel/acces/sites/<int:site_id>")
@admin
def api_site(site_id):
    """Qui ouvre un site : {personnes: [pk, …]} (liste vide = « Moi seul »)."""
    d = request.get_json(silent=True) or {}
    pks = _entiers(d.get("personnes"))
    if pks is None:
        return json_err("Liste de personnes invalide.", 422)
    try:
        message = appliquer(site_id, pks)
        from ..demandes.logique import deja_choisis, sans_sites
        if pks and sans_sites():                 # une personne acceptée dont on attendait les sites : c'est fait
            deja_choisis([p["email"] for p in _lire()["personnes"] if p["pk"] in pks])
    except LookupError as exc:
        return json_err(str(exc), 404)
    except ValueError as exc:
        return json_err(str(exc), 422)
    except AuthentikErreur as exc:
        return json_err(str(exc), 502)
    from ..comptes import rafraichir_sans_erreur
    rafraichir_sans_erreur()
    return jsonify({"ok": True, "message": message})


@bp.put("/api/panel/acces/personnes/<int:pk>")
@admin
def api_personne(pk):
    """Les sites qu'une personne peut ouvrir : {sites: [id, …]}. Les autres sites ne changent pas pour les autres."""
    d = request.get_json(silent=True) or {}
    voulus = _entiers(d.get("sites"))
    if voulus is None:
        return json_err("Liste de sites invalide.", 422)
    try:
        lu = _lire()
        p = next((x for x in lu["personnes"] if x["pk"] == pk), None)
        if p is None:
            return json_err("Personne inconnue.", 404)
        if p["admin"]:
            return json_err("Un administrateur ouvre déjà tous les sites (cela se règle dans Authentik).", 400)
        client = ak()
        changes = 0
        for s in lu["sites"]:
            avant = set(s["invites"])
            apres = (avant | {pk}) if s["id"] in voulus else (avant - {pk})
            if apres != avant:
                appliquer(s["id"], sorted(apres), client)
                changes += 1
    except ValueError as exc:
        return json_err(str(exc), 422)
    except AuthentikErreur as exc:
        return json_err(str(exc), 502)
    from ..comptes import rafraichir_sans_erreur
    from ..demandes.logique import deja_choisis
    rafraichir_sans_erreur()
    deja_choisis([p["email"]])
    return jsonify({"ok": True, "message": f"{p['nom']} : {len(voulus)} site{'s' if len(voulus) > 1 else ''}."
                    if changes else "Rien n'a changé."})
