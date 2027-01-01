"""Accueil : la page « / » avec les sites que la personne peut ouvrir, ses préférés et ses derniers ouverts en premier,
et (pour Noë) l'état de tous les sites en une phrase."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from itertools import groupby

from flask import jsonify, render_template, request

from ...db import attente_courte, get_db
from ...identite import connecte, visiteur
from ...outils import json_err
from ...sites import site_visible
from .. import Contrat, Nav, blueprint
from ..statut import surveillance

bp = blueprint("accueil", __name__)

PREFERES_MAX = 12
RECENTS = 4             # une rangée sur le téléphone
RELEVE_VIEUX_MIN = 10   # la surveillance passe toutes les minutes : au-delà, elle ne tourne plus

SCHEMA = """
-- Les sites de chaque personne sur l'accueil : préférés (dans son ordre) et derniers ouverts.
CREATE TABLE IF NOT EXISTS accueil_sites (
    email     TEXT NOT NULL,
    site_id   INTEGER NOT NULL,
    rang      INTEGER,                      -- NULL : pas dans les préférés
    ouvert_le TEXT NOT NULL DEFAULT '',
    PRIMARY KEY (email, site_id)
);
"""

CONTRAT = Contrat(
    id="accueil", titre="Accueil", js=True,
    description="La liste des sites, filtrée selon les groupes de la personne, avec ses préférés en premier.",
    nav=[Nav("Accueil", "/", "home", "accueil", ordre=10, onglet=True)],
    raccourcis=lambda v: [{"titre": "Accueil", "sous": "Tous les sites", "icone": "home", "href": "/"}],
    schema=SCHEMA,
)


def etat_general(sante: dict) -> dict | None:
    """« Tout va bien » ou ce qui ne va pas, en une phrase, avec la page qui l'explique. None : rien n'est surveillé.
    Du plus grave au moins grave : panne, disque du serveur, site lent."""
    from ... import duree_fr
    from ..machines import disques
    from ..maintenance import active as en_maintenance
    noms = {s["id"]: s["nom"] for s in get_db().execute("SELECT id, nom FROM sites WHERE type = 'protege' AND cible != ''")}
    suivis = {i: e for i, e in sante.items() if i in noms and e["etat"]}
    if not suivis:
        return None
    dernier = max(e["releve_le"] for e in suivis.values())
    limite = (datetime.now(timezone.utc) - timedelta(minutes=RELEVE_VIEUX_MIN)).isoformat(timespec="seconds")
    if dernier < limite:
        return {"ton": "warn", "texte": f"Sites pas vérifiés depuis {duree_fr(dernier)}", "href": "/panel"}
    maint = {i for i in suivis if en_maintenance(i)}
    pannes = [i for i, e in suivis.items() if e["etat"] == "panne" and i not in maint]
    if len(pannes) == 1:
        i = pannes[0]
        return {"ton": "err", "texte": f"{noms[i]} ne répond plus depuis {duree_fr(suivis[i]['depuis'])}", "href": f"/panel/sites/{i}"}
    if pannes:
        cites = ", ".join(sorted(noms[i] for i in pannes)[:3]) + ("…" if len(pannes) > 3 else "")
        return {"ton": "err", "texte": f"{len(pannes)} sites ne répondent plus : {cites}", "href": "/panel"}
    malades = [d for d in disques() if d["problemes"]]
    if malades:
        return {"ton": "warn", "texte": "Un disque du serveur est à surveiller" if len(malades) == 1
                else f"{len(malades)} disques du serveur sont à surveiller", "href": "/panel/machines"}
    lents = [i for i, e in suivis.items() if e["lent_depuis"] and i not in maint]
    if len(lents) == 1:
        return {"ton": "warn", "texte": f"{noms[lents[0]]} est lent depuis {duree_fr(suivis[lents[0]]['lent_depuis'])}",
                "href": f"/panel/sites/{lents[0]}"}
    if lents:
        return {"ton": "warn", "texte": f"{len(lents)} sites sont lents", "href": "/panel/machines"}
    n = len(suivis) - len(maint)
    texte = f"Tout va bien, {n} site{'s' if n != 1 else ''} en ligne" if n else "Tout va bien"
    if maint:
        texte += f", {len(maint)} en maintenance"
    return {"ton": "ok", "texte": texte, "href": "/panel"}


def preferes_et_recents(email: str, sites: list) -> tuple[list, list]:
    par_id = {s["id"]: s for s in sites}
    lignes = [l for l in get_db().execute("SELECT * FROM accueil_sites WHERE email = ?", (email.lower(),))
              if l["site_id"] in par_id]         # un site retiré, ou qu'on ne peut plus ouvrir, n'apparaît pas
    preferes = [par_id[l["site_id"]] for l in sorted((l for l in lignes if l["rang"] is not None), key=lambda l: l["rang"])]
    recents = [par_id[l["site_id"]] for l in sorted((l for l in lignes if l["rang"] is None and l["ouvert_le"]),
                                                    key=lambda l: l["ouvert_le"], reverse=True)][:RECENTS]
    return preferes, recents


def _visibles(v) -> list:
    lignes = get_db().execute("SELECT * FROM sites ORDER BY categorie = '', categorie, ordre, nom").fetchall()
    return [s for s in lignes if site_visible(s, v)]


@bp.get("/")
@connecte
def accueil():
    v = visiteur()
    sites = _visibles(v)
    groupes = [(cat, list(items)) for cat, items in groupby(sites, key=lambda s: s["categorie"])]
    sante = surveillance.etats(get_db()) if v.admin else {}
    maj, general, a_partager = [], None, []
    if v.admin:
        try:
            from ..agents import a_mettre_a_jour as _maj
            maj = _maj()
            general = etat_general(sante)
            from ..demandes.logique import sans_sites
            a_partager = [d["prenom"] for d in sans_sites()]
        except Exception:  # noqa: BLE001 — l'accueil s'affiche toujours
            from flask import current_app
            current_app.logger.exception("État des sites sur l'accueil")
    preferes, recents = preferes_et_recents(v.email, sites)
    return render_template("accueil/accueil.html", a_mettre_a_jour=maj, groupes=groupes, nb_sites=len(sites), est_admin=v.admin,
                           page="accueil", sante=sante, general=general, a_partager=a_partager, preferes=preferes, recents=recents)


@bp.put("/api/accueil/preferes")
@connecte
def api_preferes():
    """Les préférés de la personne, dans l'ordre : remplace la liste entière."""
    v = visiteur()
    ids = (request.get_json(silent=True) or {}).get("ids")
    permis = {s["id"] for s in _visibles(v)}
    if not isinstance(ids, list) or any(type(i) is not int or i not in permis for i in ids):
        return json_err("Site inconnu.", 422)
    ids = list(dict.fromkeys(ids))
    if len(ids) > PREFERES_MAX:
        return json_err(f"{PREFERES_MAX} préférés au plus.", 422)
    db, email = get_db(), v.email.lower()
    db.execute("UPDATE accueil_sites SET rang = NULL WHERE email = ?", (email,))
    db.executemany("INSERT INTO accueil_sites (email, site_id, rang) VALUES (?, ?, ?) "
                   "ON CONFLICT(email, site_id) DO UPDATE SET rang = excluded.rang", [(email, i, n) for n, i in enumerate(ids)])
    db.execute("DELETE FROM accueil_sites WHERE site_id NOT IN (SELECT id FROM sites)")
    db.commit()
    return jsonify({"ok": True})


@bp.post("/api/accueil/ouvert")
@connecte
def api_ouvert():
    """Un site vient d'être ouvert depuis l'accueil (« Derniers ouverts »). Jamais bloquant : au pire, pas noté."""
    v = visiteur()
    i = (request.get_json(silent=True) or {}).get("id")
    if type(i) is not int or i not in {s["id"] for s in _visibles(v)}:
        return json_err("Site inconnu.", 422)
    import sqlite3
    with attente_courte(1) as db:
        try:
            db.execute("INSERT INTO accueil_sites (email, site_id, ouvert_le) VALUES (?, ?, ?) "
                       "ON CONFLICT(email, site_id) DO UPDATE SET ouvert_le = excluded.ouvert_le",
                       (v.email.lower(), i, datetime.now(timezone.utc).isoformat(timespec="milliseconds")))
            db.commit()
        except sqlite3.OperationalError:
            db.rollback()
    return jsonify({"ok": True})
