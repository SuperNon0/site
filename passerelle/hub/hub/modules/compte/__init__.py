"""Mon compte : qui est connecté, lien vers Authentik (mot de passe, Google, clés d'accès)."""

from __future__ import annotations

from ...outils import cfg
from .. import Contrat, Section


def _raccourcis(_v) -> list[dict]:
    return [{"titre": "Mon compte", "sous": "Mot de passe, Google", "icone": "user", "href": cfg().lien_mon_compte},
            {"titre": "Ajouter Face ID ou Windows Hello", "sous": "Se connecter sans rien taper", "icone": "key",
             "mots": "cle d'acces passkey empreinte visage connexion", "href": cfg().lien_cle_d_acces},
            {"titre": "Se déconnecter", "icone": "logout", "href": "/deconnexion"}]


CONTRAT = Contrat(
    id="compte", titre="Mon compte", commun=True,
    description="Le compte (le même pour tous les sites), géré par Authentik.",
    sections=[Section("compte", "Mon compte", "user", "compte", "compte/section.html",
                      aide="Ton compte est le même pour tous les sites. Mot de passe et connexion Google se règlent dans Authentik. "
                           "« Ajouter Face ID ou Windows Hello » : à faire une fois par appareil. Ensuite, sur la page de "
                           "connexion, touche « Face ID ou Windows Hello » : plus rien à taper.",
                      sous=lambda v: v.email, ordre=20)],
    raccourcis=_raccourcis,
)
