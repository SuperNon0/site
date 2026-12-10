# Module « Alertes » (3.3)

`alerter(type, site_id, site, message, **variables)` : envoie la notification BotPanel (nom = le type,
sauf `site_en_panne` / `site_retabli`, dont le nom peut encore venir du `.env` : `BOTPANEL_SLUG_PANNE` / `BOTPANEL_SLUG_RETABLI`) et la
garde dans la table `alertes` (90 jours). Une alerte pas envoyée est renvoyée toutes les 5 minutes pendant
24 h (tâche unique « alertes »). Page `/panel/alertes` avec filtres par type et par site.

Types : `site_en_panne`, `site_retabli`, `site_maj_annulee`, `site_maj_reussie`, `agent_deconnecte`,
`site_erreurs_en_boucle`, `sauvegarde_ratee`. Variables envoyées : `site`, `message`, et selon le cas
`depuis`, `version`, `adresse`, `probleme`. Les notifications sont à créer une fois dans BotPanel par Noë.

Menu : une seule entrée « Journal », avec trois onglets (Actions `/admin/journal`, Alertes `/panel/alertes`, Erreurs `/panel/erreurs`) dessinés par la macro `soeurs` de `_macros.html`.
