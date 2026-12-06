"""Pages communes (modèle de la charte). Les pages propres au site s'ajoutent ici (ou dans un autre blueprint)."""

from __future__ import annotations

from flask import (Blueprint, abort, current_app, jsonify, redirect, render_template, request,
                   send_file, send_from_directory)

import json
import shutil
import time

from . import donnees as D
from . import erreurs as E
from . import maj as M
from . import marque
from . import nouveautes as N
from . import reglages as R
from . import sauvegardes as S
from .notifications import notifier
from .config import Config
from .passerelle_auth import LIEN_DECONNEXION, admin_requis, connexion_requise, utilisateur

bp = Blueprint("site", __name__)
DEMARRE = time.time()


def cfg() -> Config:
    return current_app.config["SITE"]


@bp.app_context_processor
def contexte():
    c = cfg()
    u = utilisateur() if request.endpoint else None
    maj_dispo = None
    if u and u.admin:
        try:
            dispo = M.etat(c).get("dispo") or {}
            if dispo.get("etat") == "nouveau":
                maj_dispo = dispo.get("prochaine") or {}
        except Exception:  # noqa: BLE001 — un bandeau ne doit jamais casser une page
            pass
    return {"cfg": c, "u": u, "maj_dispo": maj_dispo,
            "version": current_app.config["VERSION"], "version_site": current_app.config["VERSION_SITE"],
            "marque_v": marque.empreinte(c.NOM_SITE), "marque_lettre": marque.lettre(c.NOM_SITE),
            "marque_mots": marque.mots(c.NOM_SITE)}


@bp.before_app_request
def garde_api():
    """Les appels qui modifient quelque chose viennent des pages du site (en-tête X-Site)."""
    # /api/mcp a son propre contrôle (jeton OAuth), /api/notify et les webhooks leur signature.
    if request.path.startswith("/api/") and not request.path.startswith("/api/mcp") \
            and request.method not in ("GET", "HEAD", "OPTIONS") and request.headers.get("X-Site") != "1":
        abort(403)


# ============================================ ouverts sans connexion (le hub les laisse passer)
@bp.get("/sante")
def sante():
    return "ok", 200, {"Content-Type": "text/plain; charset=utf-8", "Cache-Control": "no-store"}


@bp.get("/statut")
def statut():
    """État détaillé, relevé par le hub (sur l'adresse locale) : il prévient les admins par
    BotPanel dès qu'un site ne répond plus ou répond « ok: false ». Aucune donnée personnelle."""
    problemes = []
    try:
        R.db().execute("SELECT 1").fetchone()
    except Exception:  # noqa: BLE001
        problemes.append("La base de données ne répond pas.")
    try:
        u = shutil.disk_usage(cfg().DATA_DIR)
        libre = round(100 * u.free / u.total, 1)
        if libre < 5:
            problemes.append(f"Disque presque plein ({libre} % libre).")
    except OSError:
        libre = None
        problemes.append("Le dossier des données est introuvable.")
    recentes = E.nombre_derniere_heure()
    if recentes >= 5:
        problemes.append(f"{recentes} erreurs internes dans la dernière heure.")
    corps = {"ok": not problemes, "site": cfg().NOM_SITE, "version": current_app.config["VERSION_SITE"],
             "fichiers": current_app.config["VERSION"], "depuis_s": int(time.time() - DEMARRE),
             "disque_libre_pct": libre, "erreurs_1h": recentes, "problemes": problemes}
    return jsonify(corps), 200 if not problemes else 503, {"Cache-Control": "no-store"}


@bp.get("/api/version")
@connexion_requise
def api_version():
    """Les pages ouvertes comparent : si les fichiers ont changé, « Recharger »."""
    return jsonify({"ok": True, "fichiers": current_app.config["VERSION"]}), 200, {"Cache-Control": "no-store"}


@bp.get("/manifest.webmanifest")
def manifeste():
    c = cfg()
    v = marque.empreinte(c.NOM_SITE)
    resp = jsonify({
        "name": c.NOM_SITE, "short_name": c.NOM_SITE[:12], "id": "/", "lang": "fr",
        "start_url": "/", "scope": "/", "display": "standalone",
        "background_color": "#0b0f17", "theme_color": "#0b0f17",
        "icons": [
            {"src": f"/icones/icone-192.png?v={v}", "sizes": "192x192", "type": "image/png"},
            {"src": f"/icones/icone-512.png?v={v}", "sizes": "512x512", "type": "image/png"},
            {"src": f"/icones/icone-maskable.png?v={v}", "sizes": "512x512", "type": "image/png",
             "purpose": "maskable"},
        ],
    })
    resp.mimetype = "application/manifest+json"
    resp.headers["Cache-Control"] = "no-cache"
    return resp


@bp.get("/icones/<fichier>.png")
def icone(fichier):
    """Icônes dessinées à partir du nom du site (marque.py). Ouvertes sans connexion."""
    try:
        p = marque.chemin(cfg(), fichier)
    except KeyError:
        abort(404)
    resp = send_file(p, mimetype="image/png")
    resp.headers["Cache-Control"] = "public, max-age=86400"
    return resp


@bp.get("/apple-touch-icon.png")
@bp.get("/apple-touch-icon-precomposed.png")
@bp.get("/favicon.ico")
def icone_racine():
    """L'iPhone cherche l'icône à la racine, sans cookie : 180 px, fond plein."""
    nom = "icone-180" if "apple" in request.path else "icone-192"
    resp = send_file(marque.chemin(cfg(), nom), mimetype="image/png")
    resp.headers["Cache-Control"] = "public, max-age=86400"
    return resp


@bp.get("/sw.js")
def service_worker():
    resp = send_from_directory(current_app.static_folder, "sw.js", mimetype="text/javascript")
    resp.headers["Cache-Control"] = "no-cache"
    return resp


# ============================================================ pages (connexion Authentik)
@bp.get("/")
@connexion_requise
def accueil():
    return render_template("accueil.html", page="accueil")


@bp.get("/parametres")
@connexion_requise
def parametres():
    journal = R.db().execute("SELECT quand, qui, quoi FROM journal ORDER BY id DESC LIMIT 30").fetchall() \
        if utilisateur().admin else []
    admin = utilisateur().admin
    return render_template("parametres.html", page="parametres", champs=R.CHAMPS, journal=journal,
                           maj=M.etat(cfg()) if admin else {}, mcp_lien=f"{_base_publique()}/api/mcp",
                           nouveautes=N.toutes()[:12], erreurs=E.dernieres(20) if admin else [],
                           sauvegardes=S.liste(cfg()) if admin else [], export_possible=bool(D.TABLES))


def _base_publique() -> str:
    from .passerelle_auth import base_site
    return base_site(request.headers)


@bp.get("/reglages")
def ancien_reglages():
    return redirect("/parametres", 301)


@bp.post("/api/parametres")
@admin_requis
def api_parametres():
    valeurs, erreurs = R.valider(request.get_json(silent=True) or {})
    if erreurs:
        return jsonify({"ok": False, "message": "Un réglage n'est pas bon.", "erreurs": erreurs}), 422
    changees = R.enregistrer(valeurs, utilisateur().email)
    return jsonify({"ok": True, "message": "Enregistré." if changees else "Rien n'a changé.",
                    "recharger": "NOM_SITE" in changees})


@bp.post("/api/parametres/remettre-a-zero")
@admin_requis
def api_remise_a_zero():
    R.effacer(utilisateur().email)
    current_app.config["SITE"] = Config()          # valeurs du .env
    return jsonify({"ok": True, "message": "Paramètres remis à zéro."})


@bp.post("/api/notifications/essai")
@admin_requis
def api_notif_essai():
    slug = ((request.get_json(silent=True) or {}).get("slug") or "").strip()
    ok, message = notifier(slug, site=cfg().NOM_SITE, qui=utilisateur().email)
    return jsonify({"ok": ok, "message": message}), 200 if ok else 502


@bp.get("/api/maj")
@admin_requis
def api_maj():
    return jsonify(M.etat(cfg()))


@bp.post("/api/maj/verifier")
@admin_requis
def api_maj_verifier():
    M.demander(cfg(), "verif")
    return jsonify({"ok": True})


@bp.post("/api/maj/lancer")
@admin_requis
def api_maj_lancer():
    if not M.etat(cfg())["service"]:
        return jsonify({"ok": False, "message": "Le service de mise à jour n'est pas installé."}), 409
    M.demander(cfg(), "maj")
    R.db().execute("INSERT INTO journal (qui, quoi) VALUES (?, ?)", (utilisateur().email, "Mise à jour lancée"))
    R.db().commit()
    return jsonify({"ok": True, "message": "Mise à jour lancée : le site redémarre dans une minute ou deux."})


@bp.post("/api/maj/revenir")
@admin_requis
def api_maj_revenir():
    e = M.etat(cfg())
    if not e["service"] or not e["precedente"]:
        return jsonify({"ok": False, "message": "Aucune version précédente à remettre."}), 409
    M.demander(cfg(), "retour")
    _journal(f"Retour à la version précédente ({e['precedente'][:7]}) demandé")
    return jsonify({"ok": True, "message": "Retour lancé : le site redémarre dans une minute."})


# ============================================================ Mes données (charte A1, A2)
def _journal(quoi: str) -> None:
    R.db().execute("INSERT INTO journal (qui, quoi) VALUES (?, ?)", (utilisateur().email, quoi))
    R.db().commit()


@bp.get("/api/sauvegardes")
@admin_requis
def api_sauvegardes():
    return jsonify({"ok": True, "sauvegardes": S.liste(cfg())})


@bp.post("/api/sauvegardes")
@admin_requis
def api_sauvegarder():
    if not S.sauvegarder(cfg(), "manuelle"):
        return jsonify({"ok": False, "message": "Pas encore de base à sauvegarder."}), 409
    _journal("Sauvegarde faite à la main")
    return jsonify({"ok": True, "message": "Sauvegarde faite.", "sauvegardes": S.liste(cfg())})


@bp.post("/api/sauvegardes/restaurer")
@admin_requis
def api_restaurer():
    nom = str((request.get_json(silent=True) or {}).get("nom") or "")
    R.fermer()
    try:
        S.restaurer(cfg(), nom)
    except ValueError as e:
        return jsonify({"ok": False, "message": str(e)}), 404
    _journal(f"Sauvegarde remise : {nom}")
    return jsonify({"ok": True, "message": "Sauvegarde remise. L'état d'avant est gardé dans les sauvegardes."})


@bp.get("/api/donnees/export")
@admin_requis
def api_export():
    corps = json.dumps(D.exporter(cfg(), current_app.config["VERSION_SITE"]), ensure_ascii=False, indent=1,
                       default=str)
    return current_app.response_class(corps, mimetype="application/json", headers={
        "Content-Disposition": f'attachment; filename="{D.nom_fichier(cfg())}"', "Cache-Control": "no-store"})


@bp.post("/api/donnees/import")
@admin_requis
def api_import():
    """{fichier: {...}} → aperçu ; {fichier: {...}, confirmer: true} → remplace les données."""
    corps = request.get_json(silent=True) or {}
    try:
        if not corps.get("confirmer"):
            return jsonify({"ok": True, "apercu": D.verifier(cfg(), corps.get("fichier"))})
        D.importer(cfg(), corps.get("fichier"), utilisateur().email)
    except ValueError as e:
        return jsonify({"ok": False, "message": str(e)}), 422
    return jsonify({"ok": True, "message": "Données importées. L'état d'avant est gardé dans les sauvegardes."})


@bp.get("/deconnexion")
def deconnexion():
    return redirect(LIEN_DECONNEXION)


@bp.app_errorhandler(500)
def erreur_interne(e):
    # Flask a déjà inscrit l'erreur dans le journal : erreurs.py la garde pour Claude et /statut.
    return render_template("erreur.html", code=500), 500


@bp.app_errorhandler(401)
@bp.app_errorhandler(403)
@bp.app_errorhandler(404)
def erreur(e):
    return render_template("erreur.html", code=e.code), e.code
