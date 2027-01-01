# CLAUDE.md

Ce dépôt contient **la passerelle super-nono.cc** : Authentik + hub + tunnel
Cloudflare, dans un seul LXC Proxmox. Tout le code est dans `passerelle/`.
Commence par lire [`passerelle/README.md`](passerelle/README.md).

**Mémoire du projet : [`passerelle/DECISIONS.md`](passerelle/DECISIONS.md).** Toutes les décisions de Noë y sont,
datées. Lis-le avant de travailler. Chaque nouvelle règle ou décision s'y écrit **le jour même** (et dans le
document technique qui la concerne) : le dépôt GitHub est la mémoire, pas la conversation.

## Repères

- Hub (Flask) : `passerelle/hub/hub/`, rangé en modules (`modules/`, un dossier par module avec son `CONTRAT` et son `LISEZMOI.md` ; tests : `cd passerelle/hub && pytest tests`). Configuration d'Authentik par API,
  relançable : `passerelle/hub/hub/configurer.py`.
- Kit pour les sites : `passerelle/hub/hub/static/kit/` (règles pour Claude dans
  `CLAUDE-passerelle.md`).
- Design « Encre » 1.7 (verre teinté de la couleur choisie : barre du bas seulement ; rose à la place de la menthe, apparence partagée par tous les sites, taille du texte et confort ; aucun vert, à la demande de Noë) : `passerelle/hub/hub/static/encre/` (`LISEZMOI.md`).
- **Charte des sites** (commune à TOUS les sites de Noë, décidée le 6/12/2026 ; ce n'est pas un site à installer, c'est un référentiel) : `passerelle/charte/` (`CHARTE.md`, règles `CLAUDE-charte.md`, liste `VERIFICATION.md`, code de référence `modeles/`). Ce qui est commun arrive seul sur les sites par le hub ; un prompt par site seulement pour ce que le hub ne peut pas faire.
- Entrée (`passerelle/aiguillage/`, nginx) : les demandes à jeton (agents, Claude) vont droit au hub ou au site, sans Authentik ;
  le module `modules/aiguillage/` dit où (LISEZMOI). Tout se compresse là, pas dans les sites.
- Surveillance : le hub relève `/statut` de chaque site et prévient par BotPanel (`passerelle/hub/hub/modules/statut/`).
- Agent du panel (Go, un binaire par LXC) : `passerelle/agent/` (`go test ./...` ; après tout changement,
  `./construire.sh` avec Go 1.24.7 puis committer `SHA256SUMS`, sinon les agents refusent la mise à jour).
  Côté hub : modules `agents`, `panel`, `maintenance`, `disponibilite`, `alertes`, `proxmox`.
- Interface commune (étape 3) : publiée par le hub sous `/commun/v1/` (sources : `static/encre/` +
  `passerelle/hub/hub/commun/v1/`, module `commun`), copiée par l'agent, servie par chaque site. Kits :
  `passerelle/kits/python/` et `passerelle/kits/node/`, **un seul comportement** décrit par `passerelle/kits/cas.json`
  (`python3 passerelle/kits/tester.py python|node|node-http` ; `cd passerelle/kits/python && pytest tests` lance tout). Un
  changement se fait dans les deux kits. Site Node sans Express : `appHttp()`, `passerelle/docs/site-node-sans-express.md`. Sites d'essai : `passerelle/site-essai/python` et `node`.
- Étape 4 (modules du hub) : `erreurs`, `nouveautes` (Quoi de neuf), `idees`, `acces`, `verification`, `mcp` (connecteur
  Claude du hub, outil `sites`), `nouveau` (assistant « Nouveau site » : Authentik, agent, `passerelle.json`, prompt).
- Modules qui se parlent (chantier en cours, cahier : https://claude.ai/artifact/22jzhYoyaRL414jBkuUvrh) : brique 3 = événements
  (`kit.sur`, `kit.emettre`, journal `/api/commun/evenements`) et module à la carte BotPanel (`kit.notification`,
  `kit.action`, module hub `botpanel`, dessin commun `Commun.botpanel`, prompt `prompts/botpanel-rejoint-le-panel.md`) ;
  brique 2 = registre de données des kits
  (`kit.type_donnees` / `kit.typeDonnees`, outil Claude `donnees`, export/import), brique 1 = module
  `comptes` (personnes de chaque site dans `site.json`, `kit.comptes()`).
- **Animations communes** (26/12/2026) : `commun/v1/anim.js` (blocs `Anim.…`), `gestes.js` (ce qui bouge seul), `anim.css` ;
  mode d'emploi `passerelle/docs/animations.md`. Une animation qui manque à un site se demande au projet Hub, jamais faite sur place.
- **Changer de page sans attendre** (28/12/2026) : `commun/v1/naviguer.js` (moteur, hub et sites) + `pages.js` (sites, allumé site par
  site dans la fiche, éteint au départ) ; tout est expliqué dans `modules/commun/LISEZMOI.md`. Dans les fichiers communs : `setTimeout(…)`,
  jamais `window.setTimeout(…)`.
- **Ouvrir sans réseau** (29/12/2026) : `commun/v1/horsligne.js` + `sw.js`, allumé site par site dans la fiche, éteint au départ ;
  garde la dernière page d'accueil, effacée à la déconnexion (même LISEZMOI).
- Mode intégré (lanceur MultiOutils, cahier `passerelle/futur/multioutils-lanceur/`) : un site affiché dans une appli
  cache sa barre et donne ses menus (contrat « hôte » v1 dans `modules/commun/LISEZMOI.md` ; `commun/v1/integre.js`
  + `rendu.js`) ; page d'essai `/hote-essai` (module `hote`).
- **Barre commune** (16/12/2026) : un site déclare ses pages (`kit.menu`), le hub dessine toute la barre
  (`Commun.barre` dans `commun/v1/rendu.js`, même dessin que `templates/_base.html`). Mode d'emploi :
  `passerelle/docs/barre-commune.md`. Jamais de barre dessinée par un site.
- Choix de Noë du 24/12/2026 : `modules/machines/` (processeur, mémoire, disques de Proxmox), `modules/barre/` (« Ma barre du
  bas », hub et sites), « Mes alertes » (`modules/alertes/seuils.py`), lire le « Quoi de neuf » avant d'installer.
- **Nouveau site** (17/12/2026) : plus d'onglet Modules ; Claude pose à Noë les questions de
  `passerelle/docs/modules-nouveau-site.md` (comptes, Claude, BotPanel, pages, réglages, données) avant de coder.
- Appli iPhone « Mes sites » : `/telephone/` du hub (module `telephone`, LISEZMOI) ; les sites s'ouvrent dans des
  cadres : l'aiguillage remplace `X-Frame-Options` par `frame-ancestors` limité au domaine.
- Panel (chantier en cours) : `passerelle/panel/ARCHITECTURE.md` (contrats ; §0 = les fichiers de référence à suivre avant de coder) et `passerelle/panel/SUIVI.md` (liste à cocher).
- Consoles (22/12/2026) : `passerelle/consoles/` (LISEZMOI), service à part pour entrer dans les conteneurs (« pct enter »), avec
  clé d'accès à chaque ouverture (`cd passerelle/consoles && pytest tests`). Exprès sans agent ni interface commune :
  jamais de code du hub dans cette page. Versions dans `consoles/nouveautes.json`.
- IA des sites (26/12/2026) : `modules/ia/` ; le hub a la seule clé Anthropic, un site demande par `kit.ia(…)`. Jamais de clé d'IA
  dans un site.
- MCP : `passerelle/docs/mcp-oauth.md` (chaque site est son propre guichet OAuth).
- Prompts à copier : `passerelle/prompts/`.

## Règles

- Réponses et textes en français simple.
- Versions (règle de Noë) : toujours trois nombres X.Y.Z, dans `nouveautes.json` (hub : `passerelle/hub/hub/nouveautes.json` ; sites d'essai aussi) (la première entrée donne la version du site). Chaque changement poussé fait monter la version et ajoute une entrée en tête : grosse mise à jour (nouvelles fonctions) +0.1.0, ou +0.2.0 si elle est très grosse ; petite correction +0.0.1 (la correction dans `corrections`). Tant que Noë n'a pas validé le site : 0.x.y ; quand il le valide : 1.0.0, puis 1.1.0, 1.1.1… Jamais deux changements poussés avec la même version ; la `VERSION` de `sw.js` suit.
- Un site ne croit les en-têtes `X-Authentik-*` que si `X-Passerelle-Cle` vaut
  une clé acceptée : celle du site dans `site.json` (écrit par l'agent du panel), sinon
  `PASSERELLE_CLE`. Ne jamais affaiblir ce contrôle.
- Pas de page de connexion ni de mot de passe dans les sites : c'est Authentik.
- **Un site ne redéfinit jamais l'interface commune** (classes d'Encre comme `.tabbar`, `.top`, `.feuille` ; jetons
  comme `--accent`, `--ok` ; aucun `backdrop-filter`) : il ajoute ses composants par-dessus, avec ses propres classes.
  Une modification sur le hub doit changer tous les sites (règle de Noë, 10/12/2026 ; Vérification B17).
- Les notifications passent par BotPanel, jamais par Discord en direct. **Seul le hub parle à BotPanel** (les sites
  passent par le hub), et **ni le hub ni un site ne crée de notification dans BotPanel** : celles du hub sont créées par le projet BotPanel, à qui Claude envoie la fiche (Noë, 24/12/2026) ; Noë peut aussi les créer, à
  partir de « Copier pour BotPanel » (à coller dans BotPanel → « Coller une config ») ou de l'« Exemple » (aperçu, nom, message, champs, boutons, variables). Heures à l'heure de Paris, lisibles. Forum urgence = seulement ce que Noë doit vraiment regarder ; moyenne = un problème ; passif = comme un journal.
- Aucun vert nulle part ; verre teinté seulement sur la barre du bas, fait par Encre ; toute explication dans une bulle « ? » ;
  pages sur toute la largeur de l'écran ; un site s'affiche toujours, même sans agent.
- Une chose commune (barre, menus, style, Paramètres communs) se change dans le hub et arrive seule sur tous les
  sites : jamais de prompt par site pour ça (Noë, 16/12/2026). Pour le reste, Claude ne met pas les autres sites à
  jour lui-même : un prompt détaillé par site dans `passerelle/prompts/`. Le
  travail se fait sur une branche ; on ne fusionne que quand Noë dit « fusionne ».
- `main` est la seule branche durable ; une branche de travail par tâche, supprimée
  après fusion.
- Le guide `passerelle/docs/guide-installation.html` est aussi publié en page en
  ligne : le mettre à jour quand l'installation change.
