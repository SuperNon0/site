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

import json
import re
from pathlib import Path

from flask import abort, jsonify, request, send_file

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


def empreinte_site(ligne) -> str:
    return logos.empreinte(logo_site(ligne), accent())


def empreinte_hub() -> str:
    return logos.empreinte(logo_hub(), accent())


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
    return jsonify({"ok": True, "logo": l, "svg": logos.svg(l)})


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
    p = logos.fichier(dossier(), logo_site(ligne), accent(), m.group(2))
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
    return [{"id": k, "nom": v[0], "icone": v[1], "formes": v[2]} for k, v in logos.SYMBOLES.items()]


@bp.app_context_processor
def _contexte():
    return {"logo_svg": logos.svg, "logo_de": logo_site, "logo_hub": logo_hub, "logos_choix": choix}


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
