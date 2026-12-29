"""Aiguillage : dit au petit nginx d'entrée (../../../../aiguillage/) où envoyer une demande qui porte un jeton.

Authentik cherche dans sa base chaque jeton « Authorization: Bearer … » qu'il voit passer, même sur une adresse
ouverte où il laissera tout passer. Les connecteurs Claude et les logiciels envoient un jeton à chaque demande : ils
le faisaient travailler pour rien, et ralentissaient tous les sites (27/12/2026). Sur les adresses ouvertes d'un
site, nginx envoie donc ces demandes directement au site. Voir LISEZMOI.md."""

from __future__ import annotations

import re

from flask import Response, request

from ...db import get_db
from ...outils import cfg
from ...sites import skip_site
from .. import Contrat, blueprint

bp = blueprint("aiguillage", __name__)

CONTRAT = Contrat(
    id="aiguillage", titre="Aiguillage",
    description="Les demandes des connecteurs Claude et des logiciels vont droit au site, sans faire travailler Authentik.",
)

# Rien d'ambigu : ni « .. », ni « // », ni « %2e ». Une adresse inhabituelle passe par Authentik.
RE_CHEMIN = re.compile(r"^/[A-Za-z0-9._~/-]*$")
RE_CIBLE = re.compile(r"^https?://[A-Za-z0-9.-]+(:[0-9]{1,5})?/?$")


def cible_directe(hote: str, adresse: str) -> str:
    """L'adresse locale du site si ce chemin y est ouvert sans connexion, sinon « » (= passer par Authentik)."""
    chemin = adresse.split("?", 1)[0]
    fin = "." + cfg().DOMAINE.lower()
    hote = hote.lower()
    if not hote.endswith(fin) or not RE_CHEMIN.match(chemin) or "//" in chemin or "/." in chemin.replace("/.well-known/", "/"):
        return ""
    s = get_db().execute("SELECT cible, chemins_publics FROM sites WHERE type = 'protege' AND sous_domaine = ?",
                         (hote[:-len(fin)],)).fetchone()
    if s is None or not s["chemins_publics"].strip() or not RE_CIBLE.match(s["cible"] or ""):
        return ""
    for regle in skip_site(s["chemins_publics"]).split("\n"):
        try:
            if re.search(regle, chemin):
                return s["cible"].rstrip("/")
        except re.error:
            continue        # une règle qu'on ne sait pas lire ici : Authentik décidera
    return ""


@bp.get("/api/interne/aiguillage")
def ou_envoyer():
    """Appelé par nginx seulement, sans identité. Pas dans les adresses ouvertes du hub (SKIP_HUB) : depuis Internet,
    Authentik demande la connexion. Ne rend que l'adresse locale d'un site, jamais une clé."""
    cible = cible_directe(request.host.split(":")[0], request.headers.get("X-Adresse", ""))
    return Response(status=204, headers={"X-Cible": cible}) if cible else Response(status=403)
