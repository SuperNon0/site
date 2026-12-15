"""Aide et à propos : les questions fréquentes, et la version."""

from __future__ import annotations

from .. import Contrat, Section
from ..version import version

CONTRAT = Contrat(
    id="aide", titre="Aide et à propos", commun=True,
    description="Questions fréquentes et à propos.",
    sections=[Section("aide", "Aide et à propos", "help", "aide", "aide/section.html",
                      sous="Questions, version", ordre=10, contexte=lambda: {"version": version()})],
    raccourcis=lambda v: [{"titre": "Aide", "sous": "Questions fréquentes", "icone": "help",
                           "mots": "aide question comment", "href": "/parametres#aide"}],
)
