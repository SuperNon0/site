# Module « panel » (panel 1.8, avec 1.5 et 2.3)

- `/panel` : en haut, le résumé (« Tout va bien », ou qui est en panne, à surveiller, en maintenance) et « Tout mettre à
  jour (n) » s'il y a du nouveau ; dessous, une carte par site, les problèmes d'abord (`rang` : 0 panne, 1 à surveiller,
  2 à installer ou en cours, 3 tout va bien ; à rang égal, la passerelle puis l'ordre habituel). Une carte qui va bien :
  nom, état, version. Ce qui ne va pas s'écrit en toutes lettres (macro `causes`), pas dans un `title`.
  Le reste est dans « ⋯ » (maintenance, redémarrer, réinstaller, revenir, modifier).
  « Tout mettre à jour » saute les sites en maintenance et ceux dont l'agent est déconnecté.
- `/panel` et `/panel/mises-a-jour` se mettent à jour toutes les 5 s (`data-pn-rafraichir` : `/api/panel/cartes`,
  `/api/panel/mises-a-jour`, HTML rendu par le serveur). Trois essais ratés : bandeau « Plus de nouvelles du hub depuis… »
  et états grisés, jusqu'à la prochaine réponse.
- La page n'interroge aucun agent : elle montre tout de suite le dernier état connu (base du hub). L'heure du plus vieux
  relevé est écrite une fois, dans le résumé. Agent déconnecté : « Dernier état connu » sur sa carte, l'heure de son dernier
  battement. Le relevé suivant se fait en arrière-plan (`surveillance.rafraichir`).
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
