# La charte des sites de Noë

Ce que **tout site** de Noë sur super-nono.cc doit avoir, et **comment ça doit marcher**.
Elle vaut pour les nouveaux projets et pour chaque site existant au moment de sa mise à jour
(hub, BotPanel, FuelLog, Ciné, Jeux, MultiOutils, RecipeLog).

Ce n'est pas un site à installer. C'est un référentiel :

| Fichier | Pour quoi |
|---|---|
| `CHARTE.md` (ce fichier) | Ce que chaque site doit avoir, fonction par fonction |
| `CLAUDE-charte.md` | Les règles que Claude suit, à copier dans le `CLAUDE.md` de chaque site |
| `VERIFICATION.md` | La liste point par point, quand Noë dit « vérifie le site X » |
| `modeles/` | Les morceaux de code de référence (Python / Flask) à recopier ou à adapter |

Les morceaux de `modeles/` marchent ensemble (on peut les lancer pour essayer), mais un site
ne « part » pas de ce dossier : il en reprend les fichiers communs tels quels, et adapte le
reste à sa propre techno (FastAPI, Node, Next.js…) en gardant les mêmes adresses, le même
HTML et le même comportement.

Décisions de Noë : 6 décembre 2026 (thème, Paramètres, fonctions communes, surveillance)
et, après l'étude du code des sites, les 14 fonctions de la partie « Données, versions,
confort » ci-dessous.

---

## 1. Apparence : la charte graphique « Encre »

- Le kit `passerelle/hub/hub/static/encre/` (version 1.4) est copié **tel quel** dans
  `static/encre/` de chaque site. Il ne se retouche jamais dans un site.
- Fonds bleu nuit (sombre) ou crème (clair), titres en DM Serif Display, accent **lavande** par
  défaut partout. 5 couleurs : or, ambre, corail, rose, lavande. **Jamais de vert**.
  Le verre teinté (barre du bas) est fait par le hub : **jamais de verre ni de flou fait par un site**.
- **L'apparence est partagée** : une couleur ou un thème choisi sur un site s'applique à tous
  les sites et à tous les appareils (cookie du domaine + compte au hub).
- Toutes les couleurs passent par les jetons d'`encre.css`. Les briques (boutons, cartes, listes,
  feuilles) sont celles du kit, avec les mêmes noms ; la barre entière est posée par le hub (voir 24).
- Tout le texte visible en français simple. Icônes au trait du sprite, jamais d'emoji.

- **Règle ferme de Noë (10/12/2026) : un site ne redéfinit JAMAIS l'interface commune.** Une modification faite
  sur le hub doit changer tous les sites, sans prompt par site. Le style commun (Encre, servi par `/commun/v1/`) est
  la base de chaque page ; le site ajoute **par-dessus**, jamais à la place :
  - aucune règle CSS sur une classe commune seule (`.tabbar`, `.tab`, `.side`, `.side-it`, `.top`, `.pages`,
    `.feuille`, `.voile`, `.toasts`, `.toast`, `.q`, et les autres briques : `.btn`, `.carte`, `.liste-r`…) ;
  - aucun jeton d'Encre redéfini (`--bg`, `--card`, `--pop`, `--line`, `--text`, `--accent`, `--ok`, `--prog`,
    `--danger`, `--warn`, `--glass`, `--tab-h`, `--tt`, polices…) ;
  - aucun flou : celui de la barre du bas est réglé par Encre (pas de `backdrop-filter` dans un site) ;
  - aucune animation faite maison (voir ci-dessous).
  Le site écrit ses propres composants avec ses propres classes (un préfixe à lui), avec les jetons d'Encre. Pour une
  variante d'un élément commun : une classe à soi posée sur l'élément (`.feuille.bp-aide`), jamais une règle sur la
  classe commune seule. S'il manque quelque chose dans Encre, on le demande à Noë : c'est ajouté au hub, pour tous.
  Contrôlé tout seul par le hub : Vérification, point **B17**.

- **Animations** : elles sont toutes dans le hub (`Anim.…`, `data-anim`), la plupart se posent seules. Le site n'en écrit aucune (ni `@keyframes`, ni bibliothèque). S'il en manque une, il la **demande au projet Hub**, qui l'ajoute pour tous les sites (Noë, 26/12/2026). Mode d'emploi : `passerelle/docs/animations.md`.

Modèle : `modeles/appli/templates/_base.html`, `_head.html`.

## 2. Connexion : Authentik

- Pas de page de connexion, pas de mot de passe dans le site : la passerelle connecte avant.
- L'identité se lit seulement avec le kit `passerelle_auth` (`utilisateur()`), qui vérifie
  `X-Passerelle-Cle`. Ce contrôle ne s'affaiblit jamais.
- **Aucun compte, rôle ni liste d'admins dans le site** : les groupes viennent d'Authentik
  (« authentik Admins » = admin). Qui entre se règle dans le hub. Pas de section « Comptes »
  ni de suspension dans le site : c'est Authentik.
- Machines (scripts, Home Assistant, BotPanel) : jeton `SERVICE_JETONS` en `Bearer`.

Modèle : `modeles/appli/passerelle_auth.py` (lien vers le kit du hub).

## 3. Page Paramètres

Une seule page `/parametres`, mêmes groupes et même ordre partout :

1. **Mon compte** : Apparence, Mon compte (lien vers Authentik), Ajouter à l'écran d'accueil.
2. **Une section au nom du site** (ou du logiciel) : ses réglages propres, toujours ici, au 2e rang.
3. **Administration** (admins) : Notifications, Claude (MCP), **Mes données**, Mise à jour, Journal.
4. **Version et nouveautés**, Aide et à propos, Se déconnecter.

Règles :
- Tout ce qui n'est pas un secret, un port ou un dossier **se change ici**, jamais en ligne de
  commande. Un réglage enregistré passe avant le `.env`. **Aucune mise à jour ne recrée ni
  n'écrase le `.env`**, et aucune ne redemande une valeur déjà donnée.
- **Chaque réglage tient en une phrase** ; l'explication est derrière une bulle **« ? »**.
- La zone sensible est en rouge, en bas, avec confirmation.

Modèle : `modeles/appli/templates/parametres.html`, `reglages.py`, `static/commun.js`.

## 4. Appli sur l'écran d'accueil

Manifeste complet, icônes 192, 512 et 512 « maskable », `apple-touch-icon` 180 px sans
transparence, favicon, service worker minimal (réseau d'abord). Tous ouverts sans connexion
(le hub les laisse passer). Section « Ajouter à l'écran d'accueil » pas à pas dans Paramètres.
Logo et icônes **dessinés par le hub**, tous au même style (fond de la couleur d'accent, petit symbole, une
touche claire ; module `logos` du hub) : le kit les prend sur le hub (`site.json` → `icone`) et les sert lui-même.
Les icônes de `static/icones/` du site ne servent que sans agent. Un site ne dessine jamais son propre logo.

Modèle : `modeles/appli/routes.py` (manifeste, icônes), `marque.py`, `static/sw.js`.

## 5. Notifications : BotPanel

- Le site n'envoie jamais rien sur Discord ni à BotPanel lui-même : `kit.notifier("nom", var=valeur)`
  passe par le hub, seul branché à BotPanel (une seule clé), qui met en forme (joli, le même style
  partout) et envoie. Le site n'a ni adresse ni clé BotPanel à régler.
- Les notifications sont pour Noë seul : pas de choix par personne.
- Notifications communes à créer une fois dans BotPanel : `site_en_panne`, `site_retabli` (le
  hub), `site_maj_annulee` (une mise à jour qui ne démarrait pas, voir 9).

Modèle : `modeles/appli/notifications.py`.

## 6. Claude : MCP

- **Un seul lien** : `https://<site>.super-nono.cc/api/mcp`. Dans Claude, « Se connecter » suffit
  (connexion OAuth automatique avec le compte Authentik). Bouton « Déconnecter Claude ».
- **Un seul outil commun, `site`**, pour économiser les crédits : `etat`, `journal` (avec les
  erreurs récentes), `verifier` (ouvre chaque page), `mettre_a_jour`, `revenir`. Les deux
  derniers demandent `confirm="OUI"`.
- Les outils propres au site sont **peu nombreux**, avec des descriptions courtes : regrouper par
  action plutôt que multiplier les outils.

Modèle : `modeles/appli/mcp.py`.

## 7. Surveillance par le hub

`/sante` (« ok ») et `/statut` (base, disque, erreurs de la dernière heure, problèmes du site)
sont ouverts sur l'adresse locale. Le hub les relève et prévient Noë par BotPanel si un site
tombe ou se rétablit.

Modèle : `/statut` dans `modeles/appli/routes.py` ; côté hub, `passerelle/hub/hub/modules/statut/` (`/statut` du hub et `surveillance.py`).

---

## Données, versions, confort (les 14 fonctions retenues le 6 décembre 2026)

Chacune existait déjà dans au moins deux sites ; la charte garde la meilleure façon de faire.

### 8. Sauvegardes automatiques (A1)
Vu dans FuelLog, MultiOutils, BotPanel, RecipeLog.
- Copie datée de la base dans `data/sauvegardes/` **avant chaque mise à jour, migration et import**,
  les **10 dernières** gardées.
- Paramètres → Mes données : date de la dernière, « Sauvegarder maintenant », « Remettre »
  (l'état actuel est sauvegardé juste avant).
- Les migrations s'ajoutent à la fin de `MIGRATIONS` et ne se modifient plus une fois publiées.

Modèle : `modeles/appli/sauvegardes.py`, `reglages.py` (`MIGRATIONS`).

### 9. Mise à jour sûre, avec retour en arrière (A3)
Vu dans RecipeLog (retour automatique) et BotPanel (`rollback_site`).
- Un seul système : Paramètres → Mise à jour dépose une demande, le service `<site>-maj`
  lance `mettre-a-jour.sh` (sauvegarde, `git pull`, dépendances, redémarrage).
- **Si le site ne répond pas sur `/sante` en 90 secondes, il revient tout seul** à l'ancienne
  version et à la base d'avant, puis prévient Noë par BotPanel (`site_maj_annulee`).
- Bouton **« Revenir à la version précédente »** (et action `revenir` pour Claude).
- Vérification des nouveautés toutes les 6 heures.

Modèle : `modeles/mettre-a-jour.sh`, `maj/agent.sh`, `maj/installer-service.sh`, `appli/maj.py`.

### 10. Mes données : tout exporter, tout importer (A2)
Vu dans FuelLog, BotPanel, Ciné, RecipeLog (quatre formats différents).
- Un seul format : `{"format": "<site>-export/1", "site", "version", "exporte_le", "donnees": {table: [...]}}`.
- « Importer » montre un aperçu table par table, demande confirmation, sauvegarde avant.
- Le CSV reste au choix de chaque site, en plus.

Modèle : `modeles/appli/donnees.py` (le site liste ses tables dans `TABLES`).

### 11. Version et nouveautés (A4)
Vu dans RecipeLog (journal des versions), Ciné (`VERSION`), BotPanel (`/info`).
- `nouveautes.json` à la racine, écrit en français simple, du point de vue de Noë.
- Règle de numéro : **un ajout** (même petit) = nouvelle entrée en tête, version suivante
  (1.4 → 1.5) ; **une correction** = une ligne dans « corrections », version inchangée ; le premier
  chiffre ne change que si Noë le demande.
- Page Paramètres → Version et nouveautés ; le bandeau « Nouvelle version disponible » montre le
  résumé de la prochaine version.

Modèle : `modeles/nouveautes.json`, `appli/nouveautes.py`.

### 12. Rechargement sans rien perdre (A5)
Vu dans RecipeLog (AppGuard), Jeux, hub.
Une page ouverte pendant une mise à jour se recharge **toute seule** si rien n'est en cours ;
si une fenêtre est ouverte, un champ en cours ou une saisie pas enregistrée, un message
« Recharger » s'affiche à la place.

Modèle : `modeles/appli/static/commun.js` (`nouvelleVersion`).

### 13. Aide « ? » (A6)
Vu dans BotPanel et RecipeLog. Bouton `<button class="q" data-t="Titre" data-d="Explication">?</button>`
(Encre) : bulle sur ordinateur, feuille qui monte du bas sur téléphone, fermée seulement par
sa croix, en retouchant le « ? », ou avec la fiche où elle est. Chaque nouvelle fonction a son « ? ».

### 14. Fenêtres (A7)
Vu dans les 6 sites. Jamais `alert()`, `confirm()`, `prompt()` : `Encre.confirmer`,
`Encre.demander`, `Encre.feuille`. Une fenêtre ne se ferme que par **sa croix, ses boutons ou
le bouton retour du téléphone**, jamais par un clic à côté ni par Échap.

### 15. Erreurs lisibles par Claude (A8)
Vu dans BotPanel (`list_errors`) et Ciné. Les 50 dernières erreurs restent en mémoire : Paramètres
→ Journal, action `journal` de l'outil `site`, nombre dans `/statut` (le hub prévient si ça s'emballe).

Modèle : `modeles/appli/erreurs.py`.

### 16. Vérification complète par Claude (A9)
Vu dans Ciné (`verifier_site`). L'action `verifier` ouvre chaque page et API en lecture du site
(liste `PARCOURS`), chronomètre, et dit ce qui échoue. Elle complète `VERIFICATION.md`.

### 17. États vides et chargements (A10)
Vu dans BotPanel et RecipeLog. Liste vide : `.vide` (icône, phrase, bouton) ; chargement :
squelettes `.sk`. Jamais une page blanche.

### 18. Saisies jamais perdues (A11)
Vu dans BotPanel et RecipeLog. Toute page qui modifie quelque chose : `Encre.saisie.suivre(form,
{ enregistrer })` donne la barre Annuler / Enregistrer, **Ctrl+S**, et l'alerte avant de quitter
sans enregistrer.

### 19. Réglages dans l'interface (A12)
Voir 3 : un réglage en base passe avant le `.env` ; aucune mise à jour ne touche le `.env`.

### 20. Installation Proxmox en une commande (A13)
Vu dans le hub, Ciné, Jeux, RecipeLog. Chaque site a `deploy/proxmox.sh` : crée le LXC, installe,
pose le service de mise à jour et **le pare-feu** (seules la passerelle et BotPanel atteignent le port).

Modèle : `modeles/deploy/proxmox.sh`, `deploy/installer.sh`.

### 21. Idées pour plus tard (A14)
Vu dans BotPanel. Dès que Noë parle d'une idée « pour plus tard », Claude la note dans
`docs/IDEES.md` ; quand elle est faite, elle passe dans `nouveautes.json`.

Modèle : `modeles/docs/IDEES.md`.

### 22. Les mêmes touches partout (lanceur MultiOutils, 15/12/2026)
Les mêmes touches sur le hub, chaque site et le logiciel MultiOutils (données par Encre et l'interface commune,
rien à coder dans un site) :

| Touche | Ce qu'elle fait |
|---|---|
| **Ctrl ,** (⌘ ,) | ouvre les Paramètres |
| **Échap** | ferme la bulle « ? », le menu ou la recherche ouverte (jamais une fenêtre à croix, voir 14) |
| **Ctrl S** | enregistre (voir 18) |
| **Ctrl K** (⌘ K) | la recherche du hub (ses pages et tes sites) ; pas de recherche dans les sites (choix de Noë, 15/12) |

Quand un site est affiché dans une appli (mode intégré), Ctrl K et Ctrl , vont à l'appli.

### 23. Les mêmes mots et le même bas de barre (lanceur MultiOutils, 15/12/2026)
Le hub, chaque site et le logiciel MultiOutils ne font qu'**une seule chose** : on ne cherche jamais une
fonction d'un côté et de l'autre. Les mots fixés, avec leur icône (celles d'Encre) :

| Mot | Icône | Jamais |
|---|---|---|
| Paramètres | `gear` | Réglages, Options, Préférences |
| Apparence | `palette` | Thème, Style |
| Mon compte | `user` | Profil |
| Mes données | `layers` | Export, Sauvegarde (pour la page) |
| Mise à jour | `download` | Update, Upgrade |
| Quoi de neuf | `sparkle` | Changelog, Nouveautés (comme titre de page) |
| Journal d'erreurs | `clock` | Logs |
| Aide | `help` | FAQ, Support |
| Se déconnecter | `logout` | Déconnexion, Logout |
| Rechercher | `search` | Chercher… (bouton) |

**Bas de la barre de gauche**, dans cet ordre : la personne (initiale et nom), **Paramètres**, **Aide** (les touches
communes et le « ? »), **Se déconnecter** (de tous les sites). **C'est le hub qui le pose sur chaque site**, par
l'interface commune, sans rien changer dans le site : un ancien pied (`.side-foot`) est remplacé, sinon un pied est
ajouté ; les liens Paramètres et Aide de la liste des pages passent en bas. Un nouveau site peut écrire
`<div class="side-foot" data-commun-pied></div>` à la fin de `.side`, sans obligation.
Le logiciel reprend le même dessin.

### 24. Toute la barre posée par le hub (Noë, 16/12/2026)
**Le site donne la liste de ses pages, le hub dessine toute la barre** : menu de gauche (logo, nom du site, pages,
groupes, bas de barre), barre du haut et onglets flottants du téléphone, feuille « Plus ». Le même dessin que le
hub, partout. Le site ne dessine plus aucune barre.

- Déclarer ses pages, dans l'ordre : `kit.menu("Films", "/films", icone="film")` (Python) ou
  `kit.menu({ nom: "Films", adresse: "/films", icone: "film" })` (Node). Options : `groupe`, `onglet`, `page`,
  `admin`. Jamais Paramètres ni Se déconnecter (déjà en bas) ; une page d'aide à soi se déclare (`/aide`) et le bouton Aide du bas l'ouvre.
- Chaque page garde seulement le squelette `<body data-page="…"><div class="app"><div class="main"><main class="pages">…`.
- Nombre sur un menu : `pastille=` dans `kit.menu`, ou `Commun.pastille("messages", 3)` ; groupe qui change
  (ex. « Mes listes ») : `Commun.groupe(nom, menus, { bouton })`. Site à une page : adresses `"/#page"`.

Mode d'emploi complet, avec exemples : [`docs/barre-commune.md`](../docs/barre-commune.md).

---

## Ce qui a été écarté (et pourquoi)

- Comptes locaux, rôles, suspension, « voir en tant que » : Authentik gère les personnes et les groupes.
- Pages de connexion, mot de passe oublié, Cloudflare Access, clé MCP dans l'adresse : remplacés
  par Authentik et la connexion OAuth.
- Assistant de premier lancement qui écrit le `.env` : remplacé par `installer.sh` et Paramètres.
- Notifications Discord en direct : tout passe par BotPanel.
- Bouton « Tout effacer » : trop risqué ; seulement après un export, si un site en a vraiment besoin.
- Support / demandes : les sites sont pour Noë seul.

## Quand la charte change

**Une chose commune (barre, menus, bas de barre, style, Paramètres communs…) se change dans le hub et arrive
seule sur tous les sites** (interface commune `/commun/v1/`, copiée par l'agent ou par le kit). Jamais de prompt
par site pour ça (règle ferme de Noë, 16/12/2026).

Un prompt par site seulement pour ce que le hub ne peut vraiment pas faire (une fois, pour qu'un site passe à une
nouvelle façon de faire, ex. déclarer ses pages au lieu de dessiner sa barre). Noë le lance dans le projet du site.
