# Module « panel » (panel 1.8, avec 1.5 et 2.3)

- `/panel` : une carte par site (la passerelle d'abord) : agent, en ligne / panne, maintenance, version et date,
  temps de réponse, disque, nouveautés sur GitHub, action en cours ; boutons Mettre à jour,
  Maintenance, et « … » (redémarrer, revenir). « Tout mettre à jour » saute les sites en
  maintenance et ceux dont l'agent est déconnecté ; la page se met à jour toutes les 5 s
  (`/api/panel/cartes`, HTML rendu par le serveur).
- La page n'interroge aucun agent : elle montre tout de suite le dernier état connu (base du hub), avec l'heure du relevé sur
  chaque carte. Agent déconnecté : « Dernier état connu », l'heure de son dernier battement. Le relevé suivant se fait en
  arrière-plan (`surveillance.rafraichir`).
- `/panel/sites/<id>` : la fiche, onglets Résumé (état, disponibilité 30 jours), Paramètres, Journal
  (ordres et leur déroulé en direct, journal du service), Accès, Proxmox, Clé (brancher,
  régénérer, révoquer). Ni Modules, ni Sauvegardes, ni Vérification depuis le 17/12/2026 : un problème trouvé par le
  hub s'affiche dans « À corriger », sur le Résumé.
- Paramètres → Panel des sites : branche suivie (main par défaut, « Branche suivie » pour essayer une branche).
- Jamais de mise à jour automatique : le hub cherche seulement (toutes les 5 min, tout seul).

Menu : une seule entrée « Sites » (`/panel`), avec deux onglets (Panel `/panel`, Adresses `/admin/sites`) dessinés par la macro `soeurs` de `_macros.html`. Le bouton « Ajouter » ouvre le même menu sur les deux.

Depuis le 24/12/2026 : `/api/panel/cartes` et `/resume` acceptent `?vu=<empreinte>` et répondent `{pareil: true}` si rien n'a
changé. « Tout mettre à jour » saute aussi les sites déjà à jour. Un changement sans nouvelle version (kit commun, commit
sans numéro) s'affiche « 1 changement », jamais « version X » quand X est déjà en place (`agents.nouveautes_de`).

Depuis le 28/12/2026 : l'onglet Paramètres d'un site branché commence par l'interrupteur « Changer de page sans attendre »
(`PUT /api/panel/sites/<id>/pages {actif}`, éteint au départ, rangé dans `site_modules`, module `apparence`, option
`pages_sans_attendre`). Dessous, « Ouvrir sans réseau » (`PUT …/hors-ligne`, option `hors_ligne`, 29/12/2026 ; fonctionnement : `modules/commun/LISEZMOI.md`). « Disque libre » a son anneau à trois couleurs : corail
sous le seuil d'alerte du disque, orange jusqu'à 15 points au-dessus.
