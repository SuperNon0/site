"""Logos des sites (Noë, 17/12/2026) : tous dessinés pareil par le hub (../../logos.py).

- Chaque site a son logo dans la base (sites.logo : symbole, touche claire, lettre), choisi dans la fiche du
  site ou dans l'assistant « Nouveau site ». Le hub a le sien (table logo_hub), dans Paramètres → Logo.
- Dans les pages du hub, le logo est un SVG aux couleurs d'Encre : il suit l'accent de celui qui regarde.
- Pour les applis installées (PNG), la couleur est l'accent de Noë : celui de l'admin qui a réglé un logo ou
  son apparence en dernier sur le hub. Il change de couleur, les icônes suivent.
- Chaque site reçoit ses icônes par site.json (« icone ») : le kit les télécharge sur le hub
  (/marque/site-<id>-<taille>.png, ouvert sans connexion) et les sert lui-même. Rien à faire sur les sites.
"""

from __future__ import annotations

import base64
import hashlib
import json
import re
from pathlib import Path

from flask import Response, abort, jsonify, request, send_file

from ... import logos
from ...db import get_db, journaliser
from ...identite import admin, visiteur
from ...outils import cfg, json_err, qui
from .. import Contrat, Section, blueprint

bp = blueprint("logos", __name__)

SCHEMA = """
-- Le logo du hub lui-même, et l'admin dont l'accent colore les icônes des applis installées.
CREATE TABLE IF NOT EXISTS logo_hub (
    cle    TEXT PRIMARY KEY,      -- « logo » (JSON) | « email »
    valeur TEXT NOT NULL
);
-- Icônes faites dans l'atelier de Multi-outils, envoyées par le logiciel (silhouette blanche sur transparent).
CREATE TABLE IF NOT EXISTS logos_perso (
    id     TEXT PRIMARY KEY,      -- [a-z0-9_-], donné par le logiciel
    nom    TEXT NOT NULL,
    png    BLOB NOT NULL,
    sha    TEXT NOT NULL,
    ordre  INTEGER NOT NULL DEFAULT 0
);
"""
LOGO_HUB_DEFAUT = {"symbole": "reglages", "touche": True, "lettre": ""}


def _lire(cle: str) -> str:
    try:
        l = get_db().execute("SELECT valeur FROM logo_hub WHERE cle = ?", (cle,)).fetchone()
    except Exception:  # noqa: BLE001 : base pas encore prête (démarrage, configurer.py)
        return ""
    return l["valeur"] if l else ""


def _ecrire(cle: str, valeur: str) -> None:
    db = get_db()
    db.execute("INSERT INTO logo_hub (cle, valeur) VALUES (?, ?) ON CONFLICT(cle) DO UPDATE SET valeur = excluded.valeur",
               (cle, valeur))
    db.commit()


def _json(texte: str) -> dict | None:
    try:
        d = json.loads(texte or "")
    except ValueError:
        return None
    return d if isinstance(d, dict) else None


# ------------------------------------------------------------------ lire
def logo_hub() -> dict:
    return logos.normaliser(_json(_lire("logo")) or LOGO_HUB_DEFAUT, cfg().NOM_SITE or "Passerelle")


def logo_site(ligne) -> dict:
    """Le logo d'un site (ligne de la table sites). Jamais choisi : la première lettre de son nom."""
    try:
        brut = ligne["logo"]
    except (IndexError, KeyError):
        brut = ""
    return logos.normaliser(_json(brut), ligne["nom"])


def accent() -> str:
    """L'accent qui colore les PNG : celui de Noë (le dernier admin qui a réglé un logo ou son apparence)."""
    email = _lire("email")
    if email:
        try:
            from ..apparence import lire_pour
            a = lire_pour(email)
            if a:
                return logos.accent_ok(a.get("accent"))
        except Exception:  # noqa: BLE001
            pass
    return "lavande"


def noter_admin(email: str) -> None:
    """Cet admin vient de régler quelque chose : son accent colore désormais les icônes."""
    if email and _lire("email") != email.lower():
        _ecrire("email", email.lower())


def dossier() -> Path:
    return Path(cfg().DATA_DIR) / "marque" / "logos"


# ------------------------------------------------------------------ icônes de Multi-outils
def _perso(logo: dict):
    """La ligne de l'icône perso d'un logo (None : symbole ordinaire, ou icône disparue)."""
    if not logos.est_perso(logo.get("symbole")):
        return None
    try:
        return get_db().execute("SELECT * FROM logos_perso WHERE id = ?", (logo["symbole"][6:],)).fetchone()
    except Exception:  # noqa: BLE001
        return None


def url_masque(ligne) -> str:
    return f"{cfg().HUB_URL}/marque/perso-{ligne['id']}.png?v={ligne['sha'][:10]}"


def svg_logo(logo: dict, taille: int | None = None, accent: str | None = None, classe: str = "logo") -> str:
    """logos.svg, avec la silhouette des icônes de Multi-outils."""
    p = _perso(logo)
    return logos.svg(logo, taille, accent, classe, url_masque(p) if p else "")


def empreinte_site(ligne) -> str:
    l = logo_site(ligne)
    p = _perso(l)
    return logos.empreinte(l, accent(), p["sha"][:10] if p else "")


def empreinte_hub() -> str:
    l = logo_hub()
    p = _perso(l)
    return logos.empreinte(l, accent(), p["sha"][:10] if p else "")


def png_logo(logo: dict, nom: str) -> Path:
    p = _perso(logo)
    return logos.fichier(dossier(), logo, accent(), nom, bytes(p["png"]) if p else None)


RE_ID_PERSO = re.compile(r"[a-z0-9_-]{1,40}")
MAX_PERSO = 500


@bp.put("/api/site/v1/logos")
def recevoir_perso():
    """Multi-outils (logiciel PC, jeton de son site.json) envoie TOUTES ses icônes : la liste remplace l'ancienne.
    Corps : {"icones": [{"id": "abc", "nom": "Ciné", "png": "<base64 d'un PNG blanc sur transparent>"}]}."""
    from ..agents import agent_du_jeton, est_logiciel
    a = agent_du_jeton()
    if a is None or a["revoque"]:
        abort(401)
    if not est_logiciel(a["site_id"]):
        return json_err("Seul le logiciel Multi-outils envoie des icônes.", 403)
    d = request.get_json(silent=True) or {}
    icones = d.get("icones")
    if not isinstance(icones, list) or len(icones) > MAX_PERSO:
        return json_err(f"« icones » : une liste de {MAX_PERSO} icônes au plus.", 422)
    propres, vus = [], set()
    for i, ic in enumerate(icones):
        if not isinstance(ic, dict):
            return json_err(f"Icône {i + 1} : illisible.", 422)
        iid = str(ic.get("id") or "").lower()
        if not RE_ID_PERSO.fullmatch(iid) or iid in vus:
            return json_err(f"Icône {i + 1} : identifiant refusé (a-z, 0-9, - et _, 40 au plus, sans doublon).", 422)
        vus.add(iid)
        try:
            png = logos.valider_silhouette(base64.b64decode(str(ic.get("png") or ""), validate=True))
        except Exception as e:  # noqa: BLE001
            return json_err(f"Icône {i + 1} : {e}", 422)
        nom = str(ic.get("nom") or iid).strip()[:60] or iid
        propres.append((iid, nom, png, hashlib.sha256(png).hexdigest(), i))
    db = get_db()
    db.execute("DELETE FROM logos_perso")
    db.executemany("INSERT INTO logos_perso (id, nom, png, sha, ordre) VALUES (?, ?, ?, ?, ?)", propres)
    db.commit()
    return jsonify({"ok": True, "icones": len(propres)})


# ------------------------------------------------------------------ écrire
def enregistrer_site(site_id: int, brut, nom: str) -> dict:
    l = logos.normaliser(brut if isinstance(brut, dict) else _json(str(brut or "")), nom)
    get_db().execute("UPDATE sites SET logo = ? WHERE id = ?", (json.dumps(l, ensure_ascii=False), site_id))
    v = visiteur()
    if v and v.admin:
        noter_admin(v.email)
    return l


@bp.put("/api/logos/hub")
@admin
def api_logo_hub():
    l = logos.normaliser(request.get_json(silent=True) or {}, cfg().NOM_SITE or "Passerelle")
    _ecrire("logo", json.dumps(l, ensure_ascii=False))
    noter_admin(visiteur().email)
    journaliser(qui(), "a changé le logo du hub")
    return jsonify({"ok": True, "logo": l, "svg": svg_logo(l)})


# ------------------------------------------------------------------ logo d'un site pour sa barre (ouvert)
RE_HOTE = re.compile(r"[a-z0-9.-]{1,200}")


@bp.get("/commun/v1/logo-site/<hote>.svg")
def logo_pour_barre(hote: str):
    """Le logo du site ouvert, en haut de sa barre commune (Noë, 22/12/2026) : demandé par commun/v1/demarrage.js
    avec le nom d'hôte de la page (botpanel.super-nono.cc). SVG aux couleurs d'Encre : il suit l'accent de la page.
    Sous /commun/v1/ : déjà ouvert sans connexion dans Authentik (rien de secret, comme les PNG des logos)."""
    hote = hote.lower()
    domaine = "." + (cfg().DOMAINE or "").lower()
    if not RE_HOTE.fullmatch(hote) or not hote.endswith(domaine):
        abort(404)
    ligne = get_db().execute("SELECT * FROM sites WHERE sous_domaine = ? AND type = 'protege'",
                             (hote[: -len(domaine)],)).fetchone()
    if not ligne:
        abort(404)
    r = Response(svg_logo(logo_site(ligne)), mimetype="image/svg+xml")
    r.headers["Access-Control-Allow-Origin"] = "*"
    r.headers["Cache-Control"] = "public, max-age=300"
    return r


# ------------------------------------------------------------------ images (ouvertes sans connexion)
RE_IMAGE = re.compile(r"site-(\d+)-(192|512|maskable|180)")


def image_site(fichier: str):
    """/marque/site-<id>-<taille>.png (passe par la route /marque/ du module Écran d'accueil, déjà ouverte)."""
    m = RE_IMAGE.fullmatch(fichier)
    if not m:
        return None
    ligne = get_db().execute("SELECT * FROM sites WHERE id = ?", (int(m.group(1)),)).fetchone()
    if not ligne:
        abort(404)
    p = png_logo(logo_site(ligne), m.group(2))
    r = send_file(p, mimetype="image/png")
    r.headers["Cache-Control"] = "public, max-age=3600"
    return r


def _site_json(site_id: int) -> dict:
    if not site_id:
        return {}
    ligne = get_db().execute("SELECT * FROM sites WHERE id = ?", (site_id,)).fetchone()
    if not ligne:
        return {}
    e = empreinte_site(ligne)
    base = f"{cfg().HUB_URL}/marque/site-{site_id}"
    return {"icone": {"empreinte": e, "fichiers": {
        "icone-192.png": f"{base}-192.png?v={e}", "icone-512.png": f"{base}-512.png?v={e}",
        "icone-maskable.png": f"{base}-maskable.png?v={e}", "apple-touch-icon.png": f"{base}-180.png?v={e}"}}}


# ------------------------------------------------------------------ pour les gabarits
def choix() -> list[dict]:
    """Les symboles proposés, avec leurs formes (le navigateur dessine l'aperçu : static/logos.js)."""
    out = [{"id": k, "nom": v[0], "icone": v[1], "formes": v[2]} for k, v in logos.SYMBOLES.items()]
    try:
        for l in get_db().execute("SELECT id, nom, sha FROM logos_perso ORDER BY ordre, nom"):
            out.append({"id": f"perso:{l['id']}", "nom": l["nom"], "icone": "sparkle", "formes": [],
                        "masque": url_masque(l), "perso": True})
    except Exception:  # noqa: BLE001
        pass
    return out


def image_perso(fichier: str):
    """/marque/perso-<id>.png : la silhouette d'une icône de Multi-outils (rien de secret, ouverte)."""
    m = re.fullmatch(r"perso-([a-z0-9_-]{1,40})", fichier)
    if not m:
        return None
    l = get_db().execute("SELECT png FROM logos_perso WHERE id = ?", (m.group(1),)).fetchone()
    if not l:
        abort(404)
    r = Response(bytes(l["png"]), mimetype="image/png")
    r.headers["Cache-Control"] = "public, max-age=86400"
    r.headers["Access-Control-Allow-Origin"] = "*"
    return r


@bp.app_context_processor
def _contexte():
    return {"logo_svg": svg_logo, "logo_de": logo_site, "logo_hub": logo_hub, "logos_choix": choix}


CONTRAT = Contrat(
    id="logos", titre="Logos", js=True,
    description="Les logos de tous les sites, dessinés pareil par le hub (fond de l'accent, petit symbole).",
    sections=[Section("logo", "Logo du hub", "palette", "site", "logos/section.html", admin=True, ordre=15,
                      sous="Son petit symbole",
                      aide="Tous les logos sont dessinés pareil : le fond prend ta couleur d'accent, un petit symbole "
                           "foncé est posé dessus, avec une seule touche claire. Les logos des autres sites se "
                           "choisissent dans leur fiche (Sites → Modifier).")],
    schema=SCHEMA, site_json=_site_json,
)
