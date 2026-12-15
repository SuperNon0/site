# Module « panel » (panel 1.8, avec 1.5 et 2.3)

- `/panel` : une carte par site (la passerelle d'abord) : agent, en ligne / panne, maintenance, version et date,
  temps de réponse, disque, dernière sauvegarde, nouveautés sur GitHub, action en cours ; boutons Mettre à jour,
  Sauvegarder, Maintenance, et « … » (redémarrer, revenir, chercher). « Tout mettre à jour » saute les sites en
  maintenance et ceux dont l'agent est déconnecté ; « Tout sauvegarder ». La page se met à jour toutes les 5 s
  (`/api/panel/cartes`, HTML rendu par le serveur).
- `/panel/sites/<id>` : la fiche, onglets Résumé (état, disponibilité 30 jours), Paramètres (étape 3), Modules
  (allumer / couper ce que le site sait faire → `site.json`), Sauvegardes (liste, Sauvegarder, Restaurer), Journal
  (ordres et leur déroulé en direct, journal du service), Accès, Vérification (étape 4), Proxmox, Clé (brancher,
  régénérer, révoquer).
- Paramètres → Panel des sites : branche suivie (main par défaut, « Branche suivie » pour essayer une branche) et
  nombre de sauvegardes gardées.
- Jamais de mise à jour automatique : le hub cherche seulement (toutes les 5 min, tout seul).

Menu : une seule entrée « Sites » (`/panel`), avec deux onglets (Panel `/panel`, Adresses `/admin/sites`) dessinés par la macro `soeurs` de `_macros.html`. Le bouton « Ajouter » ouvre le même menu sur les deux.
