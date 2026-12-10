# Module « Erreurs » (panel 2.4)

Page `/panel/erreurs` : les dernières erreurs de tous les sites et du hub, regroupées (même message, même
adresse : une seule ligne avec le nombre, la première et la dernière fois). Filtre par site, « Copier pour
Claude » (site, version, adresse, dates, message, détail), « Marquer comme vu », « Tout marquer comme vu ».

- Relevé toutes les minutes : `GET /api/commun/erreurs` de chaque site branché (adresse locale + jeton du site),
  seulement les erreurs plus récentes que la dernière reçue (`erreurs_curseur`).
- Plus de 20 erreurs en 10 minutes sur un site : alerte BotPanel `site_erreurs_en_boucle` (une par heure au plus).
- Les erreurs du hub lui-même (exceptions Flask) sont notées ici (site 0).
- Le journal du service d'un site se lit depuis sa fiche (onglet Journal, action de l'agent).

Commun : non (panel).

Menu : une seule entrée « Journal », avec trois onglets (Actions `/admin/journal`, Alertes `/panel/alertes`, Erreurs `/panel/erreurs`) dessinés par la macro `soeurs` de `_macros.html`.
