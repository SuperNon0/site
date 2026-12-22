# Module « Alertes » (3.3)

`alerter(type, site_id, site, message, **variables)` : envoie la notification BotPanel (nom = le type,
sauf `site_en_panne` / `site_retabli`, dont le nom peut encore venir du `.env` : `BOTPANEL_SLUG_PANNE` / `BOTPANEL_SLUG_RETABLI`) et la
garde dans la table `alertes` (90 jours). Une alerte pas envoyée est renvoyée toutes les 5 minutes pendant
24 h (tâche unique « alertes »), sauf une panne déjà finie. La colonne `raison` dit pourquoi elle n'est pas partie
(« À créer dans BotPanel », « BotPanel n'a pas répondu », « Plus d'actualité »). L'envoi se fait dans un fil à part. Page `/panel/alertes` avec filtres par type et par site.

Types : `site_en_panne`, `site_retabli`, `site_maj_annulee`, `site_maj_reussie`, `agent_deconnecte`, `disque_presque_plein`,
`site_erreurs_en_boucle`, `demande_acces` (nom BotPanel : `BOTPANEL_SLUG_DEMANDE`), `passerelle_en_panne`, `console_ouverte` (module consoles). Variables envoyées : `site`, `message`, et selon le cas
`depuis`, `version`, `adresse`, `probleme`. Les notifications sont à créer une fois dans BotPanel par Noë.

**Règle (17/12/2026)** : jamais d'appel réseau (BotPanel, un site, Authentik) pendant une écriture en cours dans
`hub.db` : faire `commit()` avant. Sinon les battements des agents tombent sur « database is locked » et tous les
agents passent « Déconnecté ». `alerter` enregistre l'alerte et valide d'abord, puis appelle BotPanel.
`disque_presque_plein` : moins de 20 % de disque libre (rempli à plus de 80 %) sur un site (veille des agents) ou sur la Passerelle (lu par le hub lui-même), une fois par jour au plus.

`agent_deconnecte` : après 10 min de silence (`ALERTE_MUET_MIN`, module agents), une fois par silence ; pas en maintenance,
ni si le site est en panne, ni si plus aucun agent ne parle.
`passerelle_en_panne` : envoyée par BotPanel, pas par le hub. Au retour, BotPanel donne le début et la fin à
`POST /api/botpanel/passerelle` (signé) et `panne_passerelle()` ajoute la ligne à l'historique.

Menu : une seule entrée « Journal », avec trois onglets (Actions `/admin/journal`, Alertes `/panel/alertes`, Erreurs `/panel/erreurs`) dessinés par la macro `soeurs` de `_macros.html`.
