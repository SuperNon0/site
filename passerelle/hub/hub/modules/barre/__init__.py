"""Ma barre du bas : chaque personne range elle-même les 4 pages de la barre du téléphone (choisi par Noë le 24/12/2026).

Le hub garde le choix de chaque site (site 0 = le hub lui-même) : il suit la personne sur tous ses appareils. Le dessin du
choix est commun (Commun.choixBarre, commun/v1/rendu.js). Voir LISEZMOI.md."""

from __future__ import annotations

import json
import time

from flask import jsonify, request

from ...db import get_db
from ...identite import connecte, visiteur
from ...outils import json_err, lire_json
from .. import Contrat, Section, blueprint

bp = blueprint("barre", __name__)
MAX = 4         # 4 pages puis « Plus » (Noë, 16/12/2026)

SCHEMA = """
CREATE TABLE IF NOT EXISTS barre (
    email   TEXT NOT NULL,
    site_id INTEGER NOT NULL,               -- 0 = le hub
    pages   TEXT NOT NULL DEFAULT '[]',     -- dans l'ordre ; [] = la barre d'origine
    t       INTEGER NOT NULL DEFAULT 0,     -- moment du choix (ms), le plus récent gagne
    PRIMARY KEY (email, site_id)
);
"""


def lire_pour(email: str, site_id: int) -> dict | None:
    l = get_db().execute("SELECT pages, t FROM barre WHERE email = ? AND site_id = ?", (email.lower(), site_id)).fetchone()
    return {"pages": lire_json(l["pages"], []), "t": l["t"]} if l else None


def enregistrer_pour(email: str, site_id: int, d) -> str:
    """Garde le choix d'une personne pour un site. Rend "" si c'est bon, sinon le message d'erreur."""
    pages = d.get("pages") if isinstance(d, dict) else None
    if not isinstance(pages, list) or len(pages) > MAX or len(set(map(str, pages))) != len(pages) \
            or any(not isinstance(p, str) or not 0 < len(p) <= 200 for p in pages):
        return f"Barre inconnue ({MAX} pages au plus)."
    maintenant = int(time.time() * 1000)
    try:
        t = min(int(d.get("t") or maintenant), maintenant + 60_000)
    except (TypeError, ValueError):
        t = maintenant
    db = get_db()
    db.execute("INSERT INTO barre (email, site_id, pages, t) VALUES (?, ?, ?, ?) ON CONFLICT(email, site_id) DO UPDATE SET "
               "pages = excluded.pages, t = excluded.t WHERE excluded.t >= barre.t",
               (email.lower(), site_id, json.dumps(pages, ensure_ascii=False), t))
    db.commit()
    return ""


def possibles(nav: list) -> list:
    """Les pages du hub qu'on peut mettre dans la barre (pas les liens vers un autre site)."""
    return [n for n in nav if n.page and not n.externe]


def onglets(nav: list, v) -> list:
    """Les pages de la barre du bas du hub pour cette personne : son choix, sinon la barre d'origine."""
    origine = [n for n in nav if n.zone == "principal" and n.onglet][:MAX]
    try:
        choix = (lire_pour(v.email, 0) or {}).get("pages") or []
    except Exception:  # noqa: BLE001 — la barre s'affiche toujours
        choix = []
    par_page = {n.page: n for n in possibles(nav)}
    return [par_page[p] for p in choix if p in par_page] or origine


def _contexte() -> dict:
    from .. import navigation
    v = visiteur()
    nav = navigation(v)
    origine = [n.page for n in nav if n.zone == "principal" and n.onglet][:MAX]
    return {"barre": {"pages": [{"id": n.page, "nom": n.titre, "icone": n.icone} for n in possibles(nav)],
                      "choisies": [n.page for n in onglets(nav, v)], "origine": origine}}


CONTRAT = Contrat(
    id="barre", titre="Ma barre du bas", commun=True, js=True,
    description="Les 4 pages de la barre du téléphone, choisies par chaque personne, sur le hub et sur chaque site.",
    sections=[Section("barre", "Ma barre du bas", "rows", "compte", "barre/section.html", sous="Les 4 pages du téléphone", ordre=12,
                      contexte=_contexte,
                      aide="Touche les pages dans l'ordre où tu les veux dans la barre du téléphone. Le reste va dans « Plus ». "
                           "Chaque site a la même section dans ses Paramètres.")],
    raccourcis=lambda v: [{"titre": "Ma barre du bas", "sous": "Les 4 pages du téléphone", "icone": "rows", "href": "/parametres#barre",
                           "mots": "onglets navigation menu telephone"}],
    schema=SCHEMA,
)


@bp.put("/api/barre")
@connecte
def api_enregistrer():
    err = enregistrer_pour(visiteur().email, 0, request.get_json(silent=True))
    return json_err(err, 422) if err else jsonify({"ok": True})
