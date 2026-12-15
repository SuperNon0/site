"""Mon compte : qui est connecté, lien vers Authentik (mot de passe, Google, clés d'accès)."""

from __future__ import annotations

from ...outils import cfg
from .. import Contrat, Section


def _raccourcis(_v) -> list[dict]:
    return [{"titre": "Mon compte", "sous": "Mot de passe, Google", "icone": "user", "href": cfg().lien_mon_compte},
            {"titre": "Se déconnecter", "icone": "logout", "href": "/deconnexion"}]


CONTRAT = Contrat(
    id="compte", titre="Mon compte", commun=True,
    description="Le compte (le même pour tous les sites), géré par Authentik.",
    sections=[Section("compte", "Mon compte", "user", "compte", "compte/section.html",
                      aide="Ton compte est le même pour tous les sites. Mot de passe, connexion Google et clés d'accès se règlent dans Authentik.",
                      sous=lambda v: v.email, ordre=20)],
    raccourcis=_raccourcis,
)
