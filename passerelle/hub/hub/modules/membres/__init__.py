"""Membres : la liste des comptes Authentik, bloquer / débloquer. Les groupes et les admins se
gèrent dans Authentik (le hub ne garde aucune liste de personnes)."""

from __future__ import annotations

from flask import jsonify, render_template, request

from ...authentik import AuthentikErreur
from ...db import journaliser
from ...identite import admin
from ...outils import ak, cfg, json_err, qui
from .. import Contrat, Nav, blueprint

bp = blueprint("membres", __name__)

CONTRAT = Contrat(
    id="membres", titre="Membres", js=True,
    description="Les comptes (lus dans Authentik) ; bloquer ou débloquer quelqu'un.",
    nav=[Nav("Membres", "/admin/membres", "users", "membres", admin=True, ordre=40, sous="Comptes et blocages"),
         Nav("Utilisateurs et groupes", lambda: cfg().lien_admin_authentik, "shield", "", admin=True, ordre=10, zone="outils", externe=True,
             sous="Authentik : utilisateurs, groupes, applications")],
    raccourcis=lambda v: [
        {"titre": "Membres", "sous": "Comptes et blocages", "icone": "users", "href": "/admin/membres"},
        {"titre": "Authentik", "sous": "Utilisateurs, groupes", "icone": "shield", "href": cfg().lien_admin_authentik},
    ] if v.admin else [],
)


@bp.get("/admin/membres")
@admin
def liste():
    erreur, membres = "", []
    try:
        users = ak().liste("/core/users/", type="internal", include_groups="true", ordering="name")
        for u in users:
            if u["username"] == "akadmin":
                continue
            noms = [g["name"] for g in u.get("groups_obj") or []]
            membres.append({
                "pk": u["pk"], "nom": u.get("name") or u["username"], "email": u.get("email") or u["username"],
                "actif": u["is_active"], "admin": cfg().GROUPE_ADMINS in noms or u.get("is_superuser"),
                "derniere": (u.get("last_login") or "")[:10],
            })
    except AuthentikErreur as exc:
        erreur = str(exc)
    return render_template("membres/liste.html", membres=membres, erreur_ak=erreur, page="membres")


@bp.post("/api/membres/<int:pk>/actif")
@admin
def api_actif(pk):
    actif = bool((request.get_json(silent=True) or {}).get("actif"))
    try:
        client = ak()
        u = client.get(f"/core/users/{pk}/", include_groups="true")
        noms = [g["name"] for g in u.get("groups_obj") or []]
        if cfg().GROUPE_ADMINS in noms or u.get("is_superuser"):
            return json_err("Les administrateurs se gèrent dans Authentik.", 400)
        client.patch(f"/core/users/{pk}/", {"is_active": actif})
    except AuthentikErreur as exc:
        return json_err(str(exc), 502)
    journaliser(qui(), f"a {'débloqué' if actif else 'bloqué'} {u.get('email') or u['username']}")
    nom = u.get("name") or u["username"]
    return jsonify({"ok": True, "message": f"{nom} est {'de nouveau autorisé' if actif else 'bloqué'}."})
