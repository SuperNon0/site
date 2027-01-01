# Les décisions de Noë

Ce fichier est **la mémoire du projet** (règle de Noë, 10/12/2026 : « le GitHub, c'est ta mémoire »). Chaque
règle ou décision prise avec Noë s'écrit ici, datée, le jour même, en français simple. Une décision qui change
remplace l'ancienne (on corrige la ligne, on ne garde pas deux versions). Les détails techniques restent dans
leur dossier (`charte/`, `panel/ARCHITECTURE.md`, `kits/`, `hub/hub/static/encre/LISEZMOI.md`) ; ici, on dit
**quoi** et **pourquoi**, et où regarder.

## Le projet

- Ce dépôt est le seul endroit pour la connexion (Authentik), la charte commune et le panel de tous les sites de
  Noë (super-nono.cc). Les sites sont pour Noë et quelques personnes qu'il invite. (6/12)
- Le hub est un **panel** qui gère tous les sites : mises à jour, redémarrage, sauvegardes, retour en arrière,
  maintenance, surveillance. Tout doit très bien marcher sur le hub et les sites d'essai avant de toucher à un vrai
  site ; Ciné passe en dernier. (8/12)
- Les sites gardent chacun leur langage ; le hub leur sert la même interface (`/commun/v1/`), les kits Python et
  Node donnent les mêmes adresses et le même comportement (`kits/cas.json`). (7/12)
- Façon « Odoo » : des modules communs qui produisent des données et se parlent (comptes du site, registre de
  données, événements), pour qu'un futur site spécialisé se branche dessus. (9/12, cahier :
  https://claude.ai/artifact/22jzhYoyaRL414jBkuUvrh)

## Interface et style

- **30/12/2026, Noë : la barre du bas nettement plus transparente**, pour vraiment voir la page qui passe derrière. Un premier
  réglage (29/12, 56 %) se voyait à peine sur FuelLog en sombre. Maintenant : fond à 26 %, flou de 3 px, reflets allégés ; noms et
  icônes en couleur de texte, avec un halo, pour rester lisibles. Réglé une seule fois dans `encre.css`. Hub 1.44.3.
- **30/12/2026, constat : le haut des sites est flou dans « Mes sites » sur iPhone.** Ce flou est ajouté par l'iPhone (iOS 26 et
  suivants) aux applis de l'écran d'accueil, avec `apple-mobile-web-app-status-bar-style: black-translucent` ; rien dans nos fichiers
  ne le fait. Piste : retirer ce réglage et poser une bande pleine en haut, puis remettre l'icône. Pas fait, à décider avec Noë.
- **29/12/2026, Noë : OUI à « Ouvrir sans réseau »** (idée du projet FuelLog) : un site s'ouvre même sans réseau, avec sa dernière
  page d'accueil gardée sur l'appareil. Réglable site par site : fiche du site → Paramètres, **éteint au départ**. Fait par le hub
  seul, rien à changer dans les sites ni dans les kits. La page gardée contient les données de la personne : elle s'efface à la
  déconnexion (ici ou sur un autre site), au changement de compte, et quand la connexion a expiré. Seul l'accueil est gardé.
  Hub 1.44.0, détails : `hub/hub/modules/commun/LISEZMOI.md`.
- **28/12/2026, Noë (page d'idées du hub) : OUI à « Changer de page sans attendre »**, comme dans une appli, sur tous les sites :
  la barre reste, seul le contenu change. Un site à la fois, réglable site par site : fiche du site → Paramètres, **éteint au
  départ**. Fait par le hub seul, sans rien changer dans les sites ni dans les kits ; un seul moteur pour le hub et les sites.
  Au moindre doute (script que le navigateur refuse de relancer, erreur juste après), la page se recharge comme avant.
  Hub 1.43.0, détails : `hub/hub/modules/commun/LISEZMOI.md`.
- **28/12/2026, Noë : OUI à « L'anneau à trois couleurs »** : lavande quand ça va, orange, puis corail quand c'est bas, tout seul
  selon le chiffre (`data-seuils`, `docs/animations.md`). Modèle : « Disque libre » sur la fiche d'un site.
- **27/12/2026, Noë : les nombres et les statistiques bougent aussi**, sur tous les sites, sans rien écrire chez eux (FuelLog
  n'avait aucune animation sur ses chiffres : le bloc existait, mais aucun site ne l'appelait). Posé par `gestes.js`. Hub 1.41.0.
- **27/12/2026, Noë : les menus reviennent comme avant** (« je les trouve vraiment pas beaux ») : fond plein, petite
  fenêtre à côté du bouton sur ordinateur, feuille du bas sur téléphone ; plus de verre teinté ni de bouton qui devient
  le menu. **Et moins d'attente** : vitesse normale au lieu de « calme », blocs dépliés en 0,2 s. L'effet de changement
  de page est coupé dans le logiciel Multi-outils : il cache la page pendant qu'elle charge, et l'effet l'y retenait
  jusqu'à 2 s (surtout BotPanel). Hub 1.40.2.
- **26/12/2026, Noë : les animations sont des blocs de la base commune**, « pour que tous les sites utilisent ce style ». Il
  les a essayées et gardées une par une (41, façon iPhone, sans bibliothèque). La plupart se posent
  seules ; les autres s'appellent par `Anim.…` ou `data-anim`. Mode d'emploi : `docs/animations.md` (hub 1.40.0, Encre 1.7).
- **26/12/2026, Noë : une animation qui manque à un site se demande au projet Hub**, qui la crée et l'ajoute au hub ; le
  site l'utilise ensuite depuis là. Jamais d'animation faite dans un site.
- **24/12/2026, Noë : 10 nouveautés choisies** parmi 29 propositions (hub 1.37.0, agent 1.6.0). Accueil : une phrase
  « Tout va bien, 15 sites en ligne » ou ce qui ne va pas, puis ses préférés et les derniers sites ouverts.
  Téléphone : **chacun range les 4 pages de sa barre du bas**, sur le hub et sur chaque site (`modules/barre/`), et
  **tirer vers le bas actualise** dans une appli installée (posé par le hub partout ; Safari et Android ont déjà le leur).
  Le reste est rangé plus bas : « Mises à jour » et « Notifications ». Ce qu'il n'a pas coché ne se fait pas.
- **L'interface commune marche avec la sécurité de chaque site**, jamais l'inverse : sur Multi Outils, qui refuse les
  styles écrits dans le HTML, la barre des mises à jour réduites restait pleine et le logo était celui de la Passerelle.
  Corrigé dans le hub (1.38.4), aucun site à changer. Règle dans `modules/commun/LISEZMOI.md`. (25/12)
- **Une modification sur le hub change tous les sites, sans prompt par site.** Un site ne redéfinit jamais
  l'interface commune (classes d'Encre, jetons, flou) : il ajoute ses éléments par-dessus, avec ses propres
  classes. Vérification B17. (10/12)
- Charte Encre pour **tous** les sites, Ciné compris (remplace les anciens « ne change pas le style »). Fonds bleu
  nuit / crème, lavande par défaut, rose à la place de la menthe. (6/12)
- **Aucun vert, nulle part**, jamais par défaut. La couleur « réussi » est bleu ciel depuis Encre 1.6. (10/12)
- **Le verre teinté** (26/12, remplace « pas d'effet verre, un seul flou » du 8 et du 10/12) : un verre foncé de la
  couleur choisie, avec des reflets sombres. Seulement la barre du bas et une petite chose tenue au doigt ;
  jamais un menu (27/12), une carte, une page ou une fenêtre. Fait par le hub, jamais par un site.
- L'apparence (thème, couleur, taille du texte, confort) choisie sur un site vaut pour tous les sites et tous les
  appareils. (6/12)
- **Toute explication va dans une bulle « ? »**, jamais en texte affiché sous un élément. Écrans simples : un
  titre, un état court, un « ? », les boutons rangés dans « ⋯ ». (9/12, règle ferme, répétée)
- Les pages prennent **toute la largeur** de l'écran (Noë a un écran de 2560 px) : pas de largeur maximale fixe.
  (10/12)
- Un site doit **toujours s'afficher**, même sans agent : le kit prend une copie de secours du style sur le hub.
- **16/12/2026, Noë** (« toutes les modifications se feront sur le hub et s'appliqueront de partout ») : l'agent de
  chaque site remplace tout seul le kit copié dans le code du site par celui du hub, à chaque mise à jour du site
  (sauvegarde avant, retour automatique). Plus de prompt pour le kit. Agent 1.4.0, hub 1.20.0.
- **16/12/2026, Noë** : la barre du bas sur téléphone = **4 pages puis « Plus »** (5 cases ; dans l'appli « Mes
  sites » : Mes sites + 3 pages + Plus).
- **16/12/2026, Noë** : dans l'appli « Mes sites » du téléphone, plus de bouton rond par-dessus les sites : le retour à
  l'écran des sites (« Mes sites ») est un onglet de la barre du bas, et les options (page précédente, recharger,
  ouvrir dans le navigateur, fermer) sont dans « Plus ». Le bouton rond ne revient que pour une page sans interface
  commune. Posé par le hub (`rendu.js`), rien à faire dans les sites.
- **16/12/2026, Noë** (MultiOutils fermé à tous après son branchement : « il faudrait que le site fonctionne, même s'il
  n'est pas branché ») : un site reste **ouvert** sans agent, avec un `site.json` illisible ou après « Révoquer ». Le kit
  repasse alors sur `PASSERELLE_CLE` (kits 1.1.1) ; « Révoquer » remet la clé commune dans Authentik (hub 1.18.2). Le
  `.env` de chaque site garde donc toujours `PASSERELLE_CLE`.
  (10/12)
- Paramètres : chaque site a une section « Ajouter à l'écran d'accueil » et tout ce qu'il faut pour s'installer en
  appli (manifeste, icônes ouvertes sans connexion). (règle du projet)

- **Appli « Mes sites » pour l'iPhone** (`/telephone/` du hub) : un écran d'accueil façon iPhone (heure, icônes,
  dock, fond animé), à installer à part. Tous les sites tiennent sur un écran, sans défiler. Les sites s'ouvrent
  **dans** l'appli (une seule connexion, car l'iPhone isole les cookies de chaque appli) et restent chargés pour
  passer vite de l'un à l'autre. Ses réglages (fond, photo, ordre, dock, sites masqués) sont à elle seule. Pas
  d'appli native (ni Mac ni compte Apple payant). Pour ça, le hub, Authentik et les sites acceptent d'être
  affichés dans un cadre, **seulement depuis le domaine** (règle posée par l'aiguillage). (15/12, module
  `telephone`)
- **19/12, Noë : l'appli « Mes sites » doit être rapide d'une page à l'autre.** Sur le hub, l'interface commune
  (`/commun/v1/…?v=`) et les polices sont gardées en cache au lieu d'être revérifiées à chaque page (Hub 1.25.2).
  Une icône s'ouvre au « click », pas au lâcher du doigt : sinon le click de l'iPhone retombait dans le site ouvert
  (icône à gauche du dock → onglet « Mes sites » du panel → l'appli se refermait).
- **19/12, Noë : la languette remplace le bouton rond** de l'appli « Mes sites » (sites sans la barre commune) :
  collée au bord, déplaçable le long des deux côtés ; un appui sort Page précédente, Mes sites, ⋮. Le cadre d'un
  tel site commence sous la barre d'état. Hub 1.26.0.
- **Logos des sites : tous au même style, dessinés par le hub.** Fond = la couleur d'accent (il suit quand elle
  change), petit symbole foncé posé dessus, une seule touche claire. On ne demande jamais de logo : on choisit un
  symbole (ou une lettre) dans la fiche du site ou dans « Nouveau site », et le hub fabrique toutes les images ; les
  sites les reçoivent seuls par `site.json` (kits 1.2.0). Logo du hub : trois réglages. Multi-outils : quatre carrés
  dont un clair ; Ciné : clap de cinéma. (17-18/12, module `logos`, hub 1.23.0)
  Les icônes rangées dans le dossier **« Hub » de l'atelier d'icônes de Multi-outils** sont aussi proposées : le logiciel les envoie au
  hub (seulement leur forme, PUT `/api/site/v1/logos`), le hub remet le fond de l'accent et la couleur foncée. Prompt
  `prompts/multioutils-icones-vers-le-hub.md`. (18/12, hub 1.24.0)
- **18/12/2026 — « Nouveau site » et « Modifier » = la même page** (annule « Nouveau site allégé » du 17/12) : Noë
  préfère tout régler dès la création. Une seule page (`sites/formulaire.html`) : type, nom, description, adresse,
  IP:port, logo, rubrique, ordre, qui peut l'ouvrir, chemins ouverts, protéger seulement certains chemins ; à la
  création d'un site avec agent, en plus le bloc « Le code » (langage, neuf ou existant, dépôt, dossier, service,
  utilisateur, branche) et, à la fin, commande + passerelle.json + prompt. `/admin/sites/nouveau` renvoie à
  `/panel/nouveau`. Si aucun logo n'est choisi : la première lettre du nom sur le fond de l'accent.
- **19/12/2026** : le logo d'un site se voit partout où le site apparaît (cartes du panel, Mises à jour, Quoi de neuf).
  Enregistrer un site doit être rapide : le hub ne parle à Authentik que si ce qu'Authentik connaît change (nom,
  adresse, IP:port, chemins, accès ; description et rubrique = l'application seule). Logo, icône, ordre : tout de suite.
- **22/12/2026** : en haut de la barre commune d'un site, le logo **du site** (pas celui de la Passerelle). La page le
  demande au hub (`/commun/v1/logo-site/<hôte>.svg`, ouvert) et le garde en mémoire ; à côté, le nom du site en grand à la place de « Passerelle » (demande acceptée depuis BotPanel) ; un clic ouvre toujours « Mes sites ».

- **22/12/2026, Noë : « que le passage d'une page à l'autre paraisse instantané »** (hub, surtout dans le logiciel
  Multi-outils). Mesuré d'abord : le serveur répond en 5 à 13 ms ; l'attente venait du rechargement complet et surtout de
  l'apparition en cascade (0,3 à 0,5 s). Maintenant `static/naviguer.js` garde le menu et la page, va chercher la suivante
  et ne remplace que le contenu ; au moindre doute (connexion à refaire, droits, erreur, réseau), chargement normal.
  Règles : **aucune page gardée en mémoire** (chaque affichage repasse par le serveur, qui revérifie la personne et ses
  droits ; `no-store` partout) ; l'apparition en cascade ne joue plus qu'à l'ouverture du hub. Page Sites : le dernier
  état connu tout de suite, avec l'heure du relevé, puis mise à jour en arrière-plan. Mode d'emploi pour un module :
  `hub/hub/modules/socle/LISEZMOI.md`. Hub 1.33.0.
- **1/1/2027, Noë : les 16 corrections de la critique du panel** (les 4 importantes et les 12 suivantes ; rapport :
  https://claude.ai/artifact/FVL6QgKx6u13nXGzmBi8XR). Règles à garder : le panel dit d'abord s'il y a un problème (ligne du
  haut), les pannes passent devant avec leur raison et « Redémarrer » ; une carte qui va bien reste courte ; ce qui explique
  un état s'écrit sur la carte, jamais dans un texte au passage de la souris (invisible sur iPhone) ; une page qui ne reçoit
  plus de nouvelles du hub le dit ; pas de bouton quand il n'y a rien à faire ; dans un réglage, le « ? » est à côté du
  `<label>`, jamais dedans. Les 14 finitions ne sont pas demandées. Hub 1.46.0.
- **1/1/2027, Noë : « Tout, les 30 points »** de la critique du reste du hub (rapport :
  https://claude.ai/artifact/RQFJ7jcnjsU36kX5cTjnpH ; il a ajouté les skills `apple-design` et `gestures` pour les gestes). Hub 1.48.0. À retenir :
  - **accepter une personne demande quels sites partager** (un site est à Noë seul par défaut : sans ça, elle arrivait sur une page vide).
    Le choix est gardé avec la demande et posé quand le compte existe ; accepté depuis Discord, le hub le redemande ;
  - un filtre de plus de 5 choix est un menu déroulant, pas une rangée de pastilles ; le mot est « Actualiser », jamais « Relever » ;
  - la question « Quitter la page ? » se pose dans la page (l'iPhone n'affiche pas celle du navigateur) ;
  - gestes : ce qui se glisse suit le doigt sans retard, part à sa vitesse, et se rattrape en route ; survol seulement à la souris
    (`@media (hover: hover)`), « appuyé » visible dès que le doigt se pose.

## Versions

- Toujours **X.Y.Z**. Grosse mise à jour +0.1.0 (ou +0.2.0 si très grosse), petite correction +0.0.1. Chaque
  changement poussé fait monter la version ; Noë veut toujours voir la version monter. Un site passe en 1.0.0
  quand Noë le valide. (10/12, détails dans `CLAUDE.md`)

## Modules

- **24/12/2026, Noë : pas de « bibliothèque de modules »** pour le moment. Son idée reste des modules qu'on ajoute et qui
  communiquent entre eux, surtout pour un nouveau projet ; ce qui est déjà prêt pour un nouveau site (barre, style,
  Claude, BotPanel) lui suffit. Ne pas la reproposer.
- Les modules **de base** sont toujours là, sans interrupteur : Paramètres, Apparence, Identité, Mon compte, Écran
  d'accueil, Mes données, Mise à jour, Version, Journal, Statut, Aide, Maintenance. (9/12)
- Seuls les modules utiles à certains sites sont **à la carte** : Claude (MCP), BotPanel ; « Moi seul » /
  « Plusieurs personnes » se règle par site. Les autres modules à la carte se décident **avec** Noë. (9/12)
- **16/12/2026, Noë** : c'est **Noë qui choisit** les modules à la carte, pas le site. Tout **nouveau** site déclare donc
  tous les modules à la carte (dans `Kit(modules=…)` et `passerelle.json`) ; le hub les montre tous dans l'onglet
  Modules, et l'assistant « Nouveau site » coupe au départ ceux qui ne sont pas cochés. Les sites déjà faits
  (MultiOutils…) restent comme ils sont. L'onglet Modules montre « Qui utilise ce site » tel que le site le vit.

- **17/12/2026, Noë** : la page « Brancher un projet » (`/admin/brancher`, choix « Brancher un ancien projet (clé
  commune) » du menu Ajouter) est **supprimée** : elle ne sert plus, on ajoute un site par « Nouveau site » ou
  « Site protégé ». La clé commune `PASSERELLE_CLE` **reste** (le hub, et les sites sans agent comme FuelLog ou Jeux,
  s'en servent encore) : elle se lit dans le `.env` de la passerelle. Le kit reste servi sous `/static/kit/`. Hub 1.21.2.

## Mises à jour

- **Lire avant d'installer** : « Mettre à jour » (hub, panel, sites, « Tout mettre à jour ») montre d'abord le vrai
  « Quoi de neuf » des versions qui arrivent, lu par l'agent dans `nouveautes.json` ; sans ce texte, les titres des
  changements. (24/12)
- **Un seul endroit** pour mettre à jour la Passerelle : Paramètres → Mise à jour. Le panel sert aux autres
  sites. (9/12)
- Un site se met à jour depuis ses propres Paramètres **et** depuis le panel ; la fenêtre de mise à jour se réduit
  en petite pastille en bas à gauche. (9/12)
- Les mises à jour sont cherchées toutes seules, toutes les 5 minutes. Pas de mise à jour la nuit. (8/12, 9/12)
- **17/12, Noë : on peut supprimer une sauvegarde** depuis la fiche du site (onglet Sauvegardes, bouton
  « Supprimer » avec confirmation ; effacée pour de bon). Action `supprimer_sauvegarde` de l'agent (1.5.0), refusée
  pendant une sauvegarde ou une restauration. Hub 1.21.0.
- **17/12 : l'empreinte de l'agent se lit sur le commit exact du hub**, plus sur sa branche. Sinon, dès qu'une
  nouvelle version de l'agent arrive sur `main`, le hub pas encore mis à jour sert l'ancien programme et
  l'installeur le refuse (« Agent refusé », vu sur le PC pour MultiOutils). `maj/apres-git.sh` note
  `data/hub/commit-du-code`. Hub 1.25.1.
- **19/12, Noë : la fenêtre d'avancement d'une mise à jour revient quand on ferme puis relance l'appli** (iPhone).
  Les suivis sont gardés sur l'appareil (localStorage, 30 min au plus), plus seulement le temps de l'onglet. Hub 1.25.2.
- **21/12 : le disque de la Passerelle ne doit plus se remplir** (erreur 502, disque plein à 93 % ; Noë l'a passé
  à 26 Go). Coupables : le journal Docker d'un conteneur (3,5 Go) et la base d'Authentik (3,8 Go), pas les
  sauvegardes. Règles : journaux de chaque conteneur limités à 3 × 10 Mo (`compose.yml`, `x-journal`) ; Authentik
  garde ses événements 30 jours (`configurer.py`) et ses tâches finies 3 jours (`AUTHENTIK_WORKER__TASK_EXPIRATION`) ;
  ménage de la base chaque dimanche à 4 h (`maj/nettoyer-base.sh --leger`, service `passerelle-menage`) ; à la main,
  `maj/nettoyer-base.sh` rend aussi la place au disque (VACUUM FULL). Alerte BotPanel « Disque presque plein » dès
  80 % de remplissage, pour chaque site et pour la Passerelle lue par le hub lui-même. Hub 1.26.1.
- **22/12, Noë : un bouton « Réparer »**, « mais il faut que ça fasse les bons trucs et que ça casse pas les choses ».
  Paramètres → Réparer : il montre la place et ce qui peut partir, puis agit seulement après confirmation. Liste
  fermée de quatre ménages (anciennes images, cache de fabrication, fichiers temporaires du système, vieilles traces
  d'Authentik avec sauvegarde vérifiée avant) ; jamais les comptes, réglages, sites, volumes ni les
  données du hub ; jamais pendant une mise à jour ; arrêt au premier problème. Une nouvelle action s'essaie en vrai avant
  d'entrer dans la liste. Détails : `hub/hub/modules/reparer/LISEZMOI.md`. Pas de résumé hebdomadaire sur Discord
  (refusé le même jour). Hub 1.28.0.
  **Même jour, Noë : Claude peut aussi lancer « Réparer »** (connecteur du hub, outil `sites`) : action `disque` pour
  montrer, puis `reparer` avec le numéro de cette mesure, les lignes choisies et `confirm="OUI"` après son accord. Hub 1.29.0.
- **22/12 : ce qui s'installe dans le LXC passe par `maj/apres-git.sh`**, pas seulement par `mettre-a-jour.sh` : une mise
  à jour lancée depuis le hub passe par l'agent, qui ne lance que `apres-git.sh`. Sinon un nouveau service (le ménage
  du dimanche de la 1.26.1) n'arrive jamais.
- **22/12, Noë : le logiciel Multi-outils se met à jour depuis ses propres Paramètres**, sans passer par la Passerelle
  (« je voudrais directement aller dans paramètres, mise à jour et mettre à jour directement à partir de là »). La page
  marche avec ou sans agent, et quand la Passerelle est arrêtée : la nouvelle version vient de GitHub. Remplace le M7 du
  cahier du lanceur, qui renvoyait vers la page du hub. Le bouton du hub reste, en plus. Logiciel 0.24.1.

- **22/12 : la base du hub ne se bloque plus** (« database is locked », 499 fois sur le battement des agents). Cause : chaque
  battement (un par agent toutes les 5 s) écrivait dans la base et attendait le disque en gardant la base fermée aux
  autres ; disque saturé (sauvegarde du matin, mise à jour) = file d'attente de plus de 15 s. Règles : `synchronous=NORMAL`,
  une connexion gardée ouverte par processus, un battement sans nouveauté n'écrit rien (« vu à » toutes les 15 s au plus),
  base occupée = réponse 503 courte et l'agent revient 5 s après. Les sites sont relevés tous en même temps, avec un
  délai maximum. Hub 1.33.0.

## Notifications (BotPanel)

- **24/12/2026, Noë : « Mes alertes »** (Paramètres → Administration) : durée de panne avant l'alerte, place libre du
  disque, site lent, silence la nuit. Sans réglage, rien ne change (2 min, 20 %). La nuit, seul ce qui n'est pas grave
  attend le matin ; un site en panne (et son retour), une demande d'accès et une console ouverte passent toujours.
- **24/12/2026, Noë : bien choisir le forum de chaque notification.** Urgence : seulement ce qu'il doit vraiment regarder
  (site à terre). Moyenne : il y a un problème. Passif : comme un journal, autant de messages qu'on veut. Appliqué aux
  notifications du hub (1.37.2) : urgence = site en panne, Passerelle tombée, `disque_urgence` (moins de 10 % de place, ou
  disque du serveur en mauvais état) ; moyenne = disque presque plein, disque qui fatigue, site lent, erreurs en boucle, mise
  à jour ratée, agent muet, demande d'accès ; passif = site rétabli, mise à jour faite, console ouverte.
- **24/12/2026, Noë : c'est le projet BotPanel qui crée les notifications du hub.** Claude lui envoie la fiche complète
  (format `botpanel-notification/1`, variables, exemples) ; Noë n'a plus à les copier. Le hub et les sites, eux, n'en
  créent toujours pas.
- Deux alertes de plus : `site_lent` (bien plus lent que d'habitude depuis 10 minutes ;
  si 3 sites ou plus le sont ensemble, une seule alerte pour le serveur) et `disque_fatigue` (usure ou erreurs d'un disque
  de Proxmox). Processeur, mémoire et disques se voient dans Sites → Machines (`modules/machines/`). (24/12)
- **« Corriger avec Claude »** sur une erreur copie un message tout écrit (site, version, erreur, ce qui s'est passé juste
  avant), sans mot de passe ni jeton ; Noë le colle dans le projet du site. (24/12)
- **Seul le hub parle à BotPanel**, avec une seule clé. Les sites envoient au hub, qui relaie ; les boutons
  Discord reviennent au hub (webhook signé), qui relaie au bon site. (10/12)
- **Le hub et les sites ne créent jamais de notification dans BotPanel** : Noë les crée lui-même. Paramètres →
  Notifications (hub) et Paramètres → BotPanel (sites) montrent pour chacune « Exemple » : aperçu façon Discord,
  nom, titre, message, champs, boutons, variables à copier. (10/12)
- **La Passerelle tombe : c'est BotPanel qui prévient** (`passerelle_en_panne`, `passerelle_retablie`), car en panne elle
  ne peut rien envoyer. Noë veut cette alerte au même endroit que les autres : modèles dans Paramètres → Notifications,
  panne rangée dans Journal → Alertes. BotPanel ouvre l'adresse publique chaque minute et prévient après 5 minutes.
  Prompt : `prompts/botpanel-surveille-la-passerelle.md`. Limite : si le serveur Proxmox entier s'arrête, BotPanel
  s'arrête aussi et personne ne prévient. (22/12)
- **« Agent sans nouvelles » : seulement après 10 minutes de silence**, et jamais si le site est déjà signalé en panne.
  Avant (1 minute), jusqu'à 9 fausses alertes chaque matin pendant la sauvegarde Proxmox. (22/12)
- Une alerte pas partie dit pourquoi dans Journal → Alertes, et repart pendant 24 h. `disque_presque_plein` n'avait
  jamais été créée dans BotPanel : aucune alerte de disque n'est arrivée avant la panne du 21/12. (22/12)
- **Pas de résumé de la semaine** sur Discord : Noë fait les mises à jour lui-même et sait où il en est. (22/12)
- **« Copier pour BotPanel »** : le hub copie une notification entière (format `botpanel-notification/1`, BotPanel 2.2.0) et
  Noë la colle dans BotPanel → Notifications → « Coller une config ». Remplace « Copier la fiche », sur le hub et tous les
  sites. Les messages du hub vont tout seuls dans le bon forum « passerelle » (haute, moyenne, info) ; pour un site, Noë
  choisit le salon. (22/12)
- **Toutes les notifications du hub sont dans BotPanel**, « Disque presque plein » et « Console ouverte » comprises : Claude
  les a créées avec son connecteur BotPanel, à la demande de Noë. Le hub et les sites n'en créent toujours pas. (23/12)
- Les notifications sont pour Noë seul (pas de choix par personne). Heures écrites à l'heure de Paris, lisibles
  (« aujourd'hui à 15 h 41 »), jamais en UTC brut. (6/12, 10/12)
- Quand un site existant rejoint le panel, ses notifications déjà créées dans BotPanel sont **renommées et mises à
  jour**, pas recréées ; le site garde les mêmes variables. (10/12)

## Comptes et Claude

- Authentik gère les personnes, les groupes et les droits ; les sites ne gardent aucune liste d'admins à eux.
  Trois façons d'entrer, chacune seule : mot de passe, Google, clé d'accès. (4/12, 9/12)
- **Face ID (téléphone) ou Windows Hello (PC) suffit pour se connecter**, sans e-mail ni mot de passe. Chaque appareil
  s'ajoute une fois dans Paramètres → Mon compte ; le visage, le doigt ou le code est toujours exigé. (22/12)
- Un site « Plusieurs personnes » donne à chacune **ses** données (ex. Ciné : chaque personne a sa
  bibliothèque). (10/12)
- Claude (MCP) : un connecteur par site, un seul lien `/api/mcp`, outils communs courts (crédits). (6/12, 8/12)
- **24/12, Noë : Claude peut ajouter un site et modifier les sites existants** par le connecteur du hub (outil `sites`,
  actions `reglages`, `creer`, `modifier`). Beaucoup de ses sites n'ont **pas besoin d'agent** : c'est le type par
  défaut, et Claude n'en réclame pas. Toujours en deux temps : montrer ce qui change, puis faire après son oui. Une
  adresse ouverte sans connexion est signalée comme un risque. Supprimer un site reste dans le hub. Hub 1.38.0.
- Claude peut **mettre à jour le hub lui-même et les sites** par le connecteur du hub (outil `sites`, hub =
  numéro 0), et forcer la mise à jour d'un agent (`maj_agent`). Toujours après l'accord de Noë (`confirm="OUI"`).
  Les agents se mettent à jour seuls après le hub. (15/12)
- **26/12, Noë : une seule IA pour les petites fonctions de tous les sites** (lire une photo, trier un texte). On reste
  chez **Anthropic** (« on reste sur Anthropic », après comparaison avec une IA locale, Google et les IA chinoises) et
  **c'est le hub qui reçoit les demandes de tous les sites** : une seule clé, dans Paramètres → Intelligence artificielle.
  Choix de Claude, faciles à changer : modèle Claude Haiku 5.5 (le moins cher), plafond de 5 $ par mois. Un site n'a
  jamais la clé et garde toujours une façon de faire à la main. Le développement reste avec Claude Code. RecipeLog
  n'est pas concerné. Hub 1.39.0, kits 1.4.0, `modules/ia/LISEZMOI.md`.

## Consoles

- **22/12/2026, Noë** : il ne veut plus passer par Proxmox pour ouvrir la console d'une machine. Une page
  « Consoles » liste ses conteneurs ; il en touche un et sa console s'ouvre, **de partout** (hub, téléphone,
  Multi-outils), avec sa **clé d'accès redemandée à chaque ouverture** (Face ID, Windows Hello). Hub 1.30.0,
  `consoles/LISEZMOI.md`.
- Le service est **à part du hub** : son propre conteneur, son propre accès limité à Proxmox, ses propres clés d'accès.
  C'est la seule page de Noë **sans agent ni interface commune** : sinon, du code venu du hub tournerait dans la
  console. Elle reprend quand même Encre et l'apparence partagée. Pas de console de Proxmox lui-même.
- **25/12/2026, Noë : un bouton par machine, un appui et il est dedans**, sans mot de passe, comme `pct enter`. Le compte
  Proxmox limité est remplacé par une clé SSH qui ne peut lancer que « liste » et « entrer <numéro> »
  (`consoles/acces-proxmox.sh`). Consoles 0.2.0. La clé d'accès reste demandée à chaque ouverture : c'est la seule
  barrière. Choix de Claude : le Shell de Proxmox n'est pas dans la page (il donnerait aussi les machines virtuelles et
  les sauvegardes) ; à ajouter si Noë le demande. Une coupure (autre appli, réseau) laisse la commande en cours continuer.
- À n'installer qu'**après la correction** des failles de la relecture du 22/12 (un site piraté pouvait agir dans le hub).

## Façon de travailler

- **27/12/2026, Noë : « surtout partir sur de l'optimisation, éviter des pertes de données un peu de partout pour rien ».**
  Relecture complète du hub, des kits, de l'agent et des fichiers communs (hub 1.42.0, kits 1.5.0, agent 1.7.0) :
  - **Un jeton ne passe plus par Authentik** (choix de Claude) : Authentik 2026.8 cherche dans sa base chaque jeton « Bearer »
    qu'il voit, même sur une adresse ouverte, sans retenir la réponse. Les agents et Claude lui en envoyaient plus de 100 000
    par jour, et tous les sites attendaient. L'aiguillage les envoie droit au hub ou au site, **sans identité**, seulement sur
    les adresses déjà ouvertes ; au moindre doute, Authentik comme avant (`modules/aiguillage/LISEZMOI.md`).
  - **Tout se compresse dans l'aiguillage**, une fois pour tous les sites ; un site n'a rien à faire.
  - **Battement des agents : 15 s au calme, 5 s quand on regarde le panel** (avant : toujours 5 s).
  - **La sauvegarde d'avant mise à jour copie les bases SQLite proprement** : l'ancienne pouvait être illisible si le site
    écrivait au même moment (prouvé par un essai).
  - **Rien ne se perd en route** : notification gardée si BotPanel ou le hub ne répond pas, export sans limite, journaux où
    plusieurs processus ajoutent sans s'effacer.
  - **Une clé réglable dans Paramètres est du type `secret`** (kits 1.5.0) : enregistrée, elle ne ressort plus du site. En
    `texte`, elle revenait en clair dans la page des admins et dans la Passerelle (signalé par le projet Ciné).
  - **Le panel ne dit plus « à jour » quand il ne sait pas** (29/12, hub 1.43.1, agent 1.7.1) : si la recherche de mise à jour
    d'un site rate depuis plus de 30 minutes, il affiche « pas vérifié » et la raison. FuelLog, copié de GitHub avec une seule
    branche, ratait chaque recherche depuis son passage sur `main` sans que rien ne le dise ; l'agent sait maintenant le faire.
  - Le code installé d'un site qui n'est plus dans l'histoire de GitHub (fusion en un seul commit) ne bloque plus sa mise à
    jour : il reste dans la branche `avant-passerelle`.
- **27/12/2026, Noë : pages de propositions à cocher** : toujours un **commentaire enregistré par proposition**, et une
  **petite démonstration** dans la page quand c'est un peu compliqué. Une page par projet.
- **27/12/2026, Noë : « Serveurs de jeux, je pense on va le fermer »** : aucune nouveauté dessus.
- Le travail du panel se fait sur une branche à part ; on fusionne **seulement quand Noë dit « fusionne »**. (8/12)
- Le panel est fusionné dans `main` le 15/12, une fois BotPanel et Ciné passés dessus. Le hub, les agents et les
  sites suivent `main` ; une autre branche ne sert qu'à essayer un nouveau travail. (15/12)
- Claude ne met pas les autres sites à jour lui-même : il donne à Noë **un prompt très détaillé par site**, prêt à
  coller (dans `prompts/`). Le prompt n'explique pas la copie de test du site : Noë la fait lui-même. (6/12, 8/12)
- Avant d'écrire un prompt de site, Claude le vérifie contre le dépôt du site sur GitHub et contre un site déjà
  passé (BotPanel). (10/12)
- Explications à Noë : très simples, courtes, sans jargon. Captures en version ordinateur (et téléphone quand le
  changement est sur téléphone). (9/12, 10/12)
- **Projets futurs** : une grosse idée validée mais pas encore lancée a son cahier dans `futur/`, sa branche
  `future/…` et une ligne dans la section « Projets futurs » du README. Le README est toujours tenu à jour. (15/12)

- **24/12/2026, Noë : relire encore le hub, corriger, le rendre plus fluide (hub 1.35.0)**, puis choisir les nouveautés dans
  une page à cocher faite pour son téléphone. Aucune nouveauté n'est développée avant qu'il l'ait cochée. Règles gardées :
  une page du hub n'attend jamais Authentik pour s'afficher ; ce qui se relit tout seul ne renvoie rien si rien n'a
  changé ; une version n'est annoncée que si elle est différente de celle en place.

## Projets futurs

- **MultiOutils, le lanceur de tous les sites** (15/12) : le logiciel PC ouvre les sites dans sa fenêtre, comme
  s'ils en faisaient partie : une seule barre à gauche (les menus du site se déplient sous son nom), mode intégré
  dans `/commun/v1/` (sert aussi au panel téléphone), connexion une fois gardée 1 mois, seulement les sites avec un
  agent connecté. Le logiciel marche **comme un site, avec son propre agent** (Windows) qui copie le style et
  l'apparence du hub. Logiciel et sites ne font **qu'une seule chose** : mêmes Paramètres, mêmes mots, mêmes
  emplacements. Un seul PC pour l'instant. Cahier : `futur/multioutils-lanceur/` (coupé en deux : `partie-hub.md` à faire ici, `partie-multioutils.md` à coller dans le projet MultiOutils). Partie hub
  **en cours** (15/12, branche de travail) : mode intégré fait pour tous les sites (hub 1.11.0, contrat dans
  `hub/hub/modules/commun/LISEZMOI.md`, page « Hôte d'essai » `/hote-essai` pour l'essayer) ; liste des sites pour le logiciel (hub 1.12.0, `/api/lanceur/sites`, module
  `lanceur` : seulement les sites avec un agent branché, le hub en premier ; 401 en JSON quand la connexion a
  expiré) ; logiciel PC dans le panel (hub 1.13.0, agent 1.3.0 : agent Windows, genre « logiciel » dans
  `passerelle.json`, fiche à part sans adresse ni Authentik ni sauvegarde, éteint ≠ panne donc aucune alerte,
  « Mettre à jour » demande au logiciel de se mettre à jour lui-même, apparence de Noë dans `site.json`, nouveautés
  et erreurs envoyées avec le battement ; un logiciel n'apparaît ni sur l'accueil ni dans « Mes sites »). La barre
  de l'appli « Mes sites » avec les menus du site : à montrer à Noë sur son vrai téléphone.
  Touches communes (hub 1.14.0, charte 22) : Ctrl , = Paramètres, Échap ferme, partout pareil. Recherche Ctrl K
  dans les sites (`kit.recherche`) faite puis **retirée** le 15/12 à la demande de Noë (il ne s'en servirait pas,
  hub 1.16.1) : Ctrl K reste seulement sur le hub.
  Mêmes mots et même bas de barre (hub 1.15.0, charte 23) : lexique fixé, bas de barre commun (la personne,
  Paramètres, Aide, Se déconnecter), réglages d'un site dans la section à son nom. **16/12, Noë (redit, ferme)** : une
  chose commune se règle dans le hub et arrive seule sur tous les sites ; jamais de prompt pour la recoder site par
  site (chaque développeur ferait à sa façon). Le bas de barre est donc posé par le hub lui-même (hub 1.17.0).
  Pages regroupées (hub 1.16.0) : Sites → Mises à jour (`/panel/mises-a-jour`), le logiciel dans Quoi de neuf et
  Erreurs. Partie hub finie ; aucun prompt de site nécessaire.
- **16/12/2026, Noë : toute la barre est posée par le hub** (« chaque barre de navigation est posée par le hub, et
  c'est chaque site qui dit ce qu'on met sur cette barre » ; « il faut qu'il soit aussi sur le hub »). Le site déclare
  seulement ses pages (`kit.menu`, deux kits, clé `menus` du contrat) ; l'interface commune (`Commun.barre`) dessine
  menu de gauche, barre du haut, onglets + « Plus », bas de barre, le même dessin que le hub (hub 1.18.0, charte 24,
  Vérification G4, mode d'emploi `docs/barre-commune.md`). Un ancien site sans pages déclarées garde sa barre (seul le
  bas change). Noë veut une très bonne documentation : chaque fonction commune a son mode d'emploi dans `docs/` et
  le README y renvoie. Prompts « une seule fois » pour BotPanel, Ciné et MultiOutils (déclarer les pages, retirer
  leur barre) : demandés par Noë, c'est la dernière fois qu'on touche à leur barre.
- **17/12/2026, agents tous « Déconnecté » (hub 1.21.1)** : cause = le hub appelait BotPanel (et les sites, dans la
  surveillance) **au milieu d'une écriture** dans `hub.db` ; les battements des agents attendaient 10 s puis
  échouaient (« database is locked »), et 20 s sans nouvelles suffisaient pour « Déconnecté » + alerte. Règle : jamais
  d'appel réseau avec une écriture en cours (commit avant). « Déconnecté » après 1 min sans nouvelles. Le disque de la
  Passerelle était à 6 % : alerte BotPanel « Disque presque plein » (< 10 %, une par jour, à créer par Noë dans
  BotPanel : `disque_presque_plein`), et ménage des anciennes images Docker à chaque mise à jour de la Passerelle.
- **22/12/2026, mise à jour ratée et hub coupé (hub 1.33.2, agent 1.5.2)** : l'installation de la 1.32.0 a dépassé
  20 minutes sur une machine très chargée (environ 13 min de sauvegarde avant), l'agent est revenu à la 1.26.0 et la page
  « Oups » s'est affichée. Cause de la panne : l'agent remplaçait `data/hub` par un autre dossier, alors qu'un conteneur
  Docker reste attaché à l'ancien. Règles : **on remet le contenu d'un dossier, jamais le dossier lui-même** ; le site
  est arrêté pendant qu'on remet ses données ; 60 minutes pour une installation, et une commande trop longue s'arrête
  avec tout ce qu'elle a lancé. Pourquoi la machine était si chargée n'est pas encore établi (base d'Authentik très
  grosse, sauvegarde Proxmox en même temps ?).
- **22/12/2026, version affichée après une mise à jour à la main (hub 1.34.1, agent 1.5.3)** : la Passerelle, mise à jour
  dans Proxmox, restait affichée en 1.26.0 dans le panel, parce que l'agent ne regardait que ses propres mises à jour.
  L'installation note maintenant elle-même le commit en place (`commit_en_place` dans `passerelle.json`).
- **23/12/2026, commande de mise à jour lancée plusieurs fois (hub 1.34.2)** : `mettre-a-jour.sh` a un verrou ; lancé deux
  fois, le deuxième passage s'arrête tout de suite et le dit. L'installation elle-même en avait déjà un.
- **22/12/2026, Noë : « pourquoi ils ont tous des problèmes ? » (hub 1.33.3)** : presque tous étaient faux. Règles :
  la charte ne compte que pour un site **branché** (PDF, Proxmox, PalWorld… ne sont pas des projets de Noë) ; un
  problème nouveau est **revu 10 min plus tard avant de s'afficher**, un problème corrigé part dans l'heure ; un site qui
  ne répond pas est une panne, pas un problème de charte. Jeux ne lit aucune identité, exprès : la connexion et le
  pare-feu Proxmox le protègent.
- **22/12/2026, Noë : corriger « toute la liste » de la relecture (hub 1.31.0, agent 1.5.1, kits 1.2.1).** Ce qui en reste
  comme règle :
  - **Ce qu'un site envoie n'est jamais du code pour le hub** : son contrat est nettoyé (`commun.nettoyer_contrat`), et
    les noms d'icônes n'ont que des lettres, chiffres et tirets (`Encre.ic`).
  - **La clé d'un site ne s'enlève qu'en dernier** : nouvelle clé posée, site modifié, puis ancienne clé retirée. Un site
    passé « sans agent » reçoit d'abord un dernier `site.json` avec la clé commune.
  - **Les groupes d'une personne viennent d'Authentik** (copie du hub), pas de ce que dit le site.
  - **Le formulaire de demande d'accès répond pareil à tout le monde** : il ne dit plus « tu as déjà un compte » ni
    « refusé ». La vraie réponse est sur le lien de suivi et dans l'e-mail.
  - **Chaque conteneur n'a que ses secrets** (`compose.yml`). Le hub garde `AUTHENTIK_BOOTSTRAP_TOKEN` : « Réappliquer »
    et les Connexions en ont besoin.
  - **Une sauvegarde ratée n'est jamais gardée** et ne chasse jamais une bonne (`mettre-a-jour.sh`).
  - Le JS des modules part en un seul fichier (`/static/modules.js`).
  - Gardé exprès : le dessin de la barre existe en deux endroits (`_base.html` pour que le hub s'affiche tout de suite,
    `Commun.barre` pour les sites) ; les sites sans agent partagent la clé commune, donc le pare-feu Proxmox (seule la
    Passerelle peut les joindre) reste obligatoire. Pillow : la faille CVE-2026-137940 touche `ImageMath`, que le hub
    n'utilise pas ; pas encore de version corrigée.
- **17/12/2026, Noë : grande relecture du hub (hub 1.22.0).**
  - **Personnes** : chaque site est « Moi seul » (par défaut) ou « Moi et ces personnes » (cases à cocher, parmi les
    personnes déjà inscrites, 10 au plus). Plus de groupes ni de rôles dans le hub : Noë est admin, les autres sont de
    simples utilisateurs ; un autre admin se règle dans Authentik. Le hub tient un groupe Authentik `acces-<site>`
    tout seul. Page « Personnes » : une carte par personne et ses sites ; « Membres » renvoie à cette page.
  - **Sauvegardes retirées** du panel (Sauvegarder, Tout sauvegarder, onglet, Restaurer) : Proxmox Backup Server et
    GitHub s'en chargent. Le hub efface les anciennes sauvegardes des agents pour libérer la place (une seule
    gardée, celle d'avant une mise à jour) ; « Revenir » reste.
  - **Vérification** : faite seule par le hub (rythme : 22/12, hub 1.33.3) ; seuls les problèmes se voient (pastille « N
    problème(s) » sur la carte, liste « À corriger » sur la fiche). Plus de page Vérification.
  - **Plus d'onglet Modules** : les choix (un ou plusieurs comptes, Claude, BotPanel, pages, réglages, données) sont
    des questions posées par Claude à la création du site ; guide `docs/modules-nouveau-site.md`. Un site annonce ses
    modules dans `passerelle.json` ; le panel n'a plus d'interrupteur.
  - **Type d'un site modifiable** sans le recréer : Avec un agent / Protégé, sans agent / Simple lien (Modifier).
    Passer « sans agent » ou « lien » débranche l'agent proprement.
  - **Un seul logiciel PC** : « Logiciel PC » retiré de Nouveau site, remplacé par « Connecter Multi-outils » dans
    Paramètres → Administration. Le lien « Appli téléphone » quitte la barre du PC : Paramètres → Mon compte.
  - ~~**Nouveau site allégé**~~ : annulé le 18/12/2026, voir « Logos » plus haut (« Nouveau site » = « Modifier »).
  - **Barres de défilement** jolies (fines, couleur d'accent) dans Encre, donc sur tous les sites ; jamais une zone
    qui défile dans une page qui défile (journaux et détails s'allongent avec la page).
  - « Clé commune » dans Accès : un site passe à sa propre clé dès que son kit parle au hub avec le jeton de
    `site.json` (plus besoin du module Identité).
  - Corrigés : bande noire en bas d'un site ouvert dans l'appli téléphone (correctif 1.20.1 jamais fusionné, repris),
    rafraîchissement du panel sans clignotement (seules les cartes changées sont redessinées), « Retour » revient à la
    page d'avant, les onglets n'empilent plus l'historique, alertes en rafale quand le hub lui-même a calé.
