# Module « Quoi de neuf » (panel 2.5)

Page `/panel/nouveautes` : les nouveautés de tous les sites et du hub, la plus récente en haut, filtre par
site. « Nouveau » = arrivé depuis ta dernière visite de la page (gardé par personne, table
`nouveautes_visites`).

- Relevé toutes les 30 minutes (et bouton « Actualiser ») : le fichier du hub (`hub/hub/nouveautes.json`, site 0)
  et `GET /api/commun/nouveautes` de chaque site branché (kit, adresse locale + jeton du site).
- Format accepté (charte) : `version`, `date`, `titre`, `resume`, et `points` ou `ajouts` + `corrections`.
- Chaque nouveauté n'est gardée qu'une fois (site, version, titre).

Commun : non (panel). Chaque site montre aussi ses propres nouveautés dans Paramètres → Version (rendu.js).

La page montre les 15 plus récentes (et tout ce qui est « Nouveau ») ; `?tout=1` pour le reste.
