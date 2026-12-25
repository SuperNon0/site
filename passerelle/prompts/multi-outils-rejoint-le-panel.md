# Prompt : MultiOutils rejoint le panel de la Passerelle

À coller dans le projet **MultiOutils** (dépôt SuperNon0/MultiOutils). Seul le **site** (dossier `server/`) change.
Le logiciel Windows, le plugin Stream Deck et le lien avec Home Assistant ne bougent pas. Tout se fait sur une
branche à part, et rien n'est fusionné avant que Noë l'ait essayée.

---

Bonjour Claude. Tu travailles sur **MultiOutils**, et seulement sur son **site** : le dossier `server/` (Node,
Express, TypeScript compilé par `tsc`, SQLite, LXC Proxmox, adresse https://multioutils.super-nono.cc, service
systemd `multioutils`, dossier `/opt/multioutils`, port 3010, version 0.5.0). Réponds et écris en français simple.

**Travaille uniquement sur une nouvelle branche `panel-passerelle`**, partie de `main`. Pousse-la, ouvre une pull
request en **brouillon**, et ne fusionne jamais toi-même : fusionner sur `main` publie, et Noë va d'abord installer
cette branche pour l'essayer.

Lis d'abord `CLAUDE.md` du dépôt. Ses règles restent vraies, sauf ce que ce prompt change explicitement. Quatre
d'entre elles changent :
- « Le site ne lit AUCUNE identité » est **remplacée** : c'est maintenant le **kit** de la Passerelle qui vérifie la
  personne, comme sur tous les sites du panel (§2). MultiOutils, lui, n'a toujours ni comptes, ni rôles, ni page de
  connexion : il est en « Moi seul ».
- « `/api` est ouvert dans le hub » devient : **seules les adresses du logiciel PC et des Raccourcis iPhone** sont
  ouvertes (§2). Elles restent sous jeton `mo_…`, sans aucun changement pour eux.
- « Style inchangé » est **remplacée** : le site prend l'interface commune servie par la Passerelle (§6).
- « Le bouton Mettre à jour le site » est **remplacé** par la mise à jour commune du panel (§4).

Avant de toucher au code, fais une liste de tout ce que le site sait faire aujourd'hui (pages, boutons, réglages,
routes `/api` et qui les appelle). À la fin, **tout doit encore marcher**, sauf ce que ce prompt retire exprès.

## 0. Ce qu'il faut savoir avant de commencer

La **Passerelle** (https://super-nono.cc, dépôt SuperNon0/site) gère tous les sites de Noë :
- la connexion (Authentik), qui existe déjà pour MultiOutils depuis la 0.5.0 ;
- les mises à jour, les sauvegardes, le retour en arrière, la maintenance et la surveillance.

Elle donne à chaque site la **même interface** : thème Encre, page Paramètres, modules communs. Pour ça, il y a deux
morceaux :
- un **kit** : un fichier TypeScript à mettre dans le site, qui ajoute les adresses et les écrans communs ;
- un **agent** : un petit programme installé dans le LXC du site, qui reçoit les ordres du hub (mettre à jour,
  sauvegarder, redémarrer, revenir en arrière).

BotPanel et Ciné sont déjà passés par là. Le modèle à suivre pour un site Node est le **site d'essai Node** du dépôt
SuperNon0/site (`passerelle/site-essai/node/app.ts`) : lis-le en entier.

### Le point le plus important : le logiciel PC et l'iPhone restent connectés

Le logiciel Windows (`desktop-app/`) et les 3 Raccourcis iPhone (`docs/guide-iphone.md`) parlent au site par
Internet, avec un jeton `mo_…`. **Ils doivent continuer à marcher sans que Noë touche à rien** : même adresse, même
jeton, mêmes routes, mêmes réponses. Aucune clé ne doit lui être redemandée, sur le PC ni sur l'iPhone.

Ce qu'ils appellent (vérifie dans `desktop-app/src/main/` et `docs/guide-iphone.md`, et complète si tu en trouves
d'autres) :
- `GET /api/health` (« Tester la connexion », sans jeton) ;
- `GET /api/captures?page=1`, `POST /api/captures`, `DELETE /api/captures/:id` ;
- `GET /api/clips?since=…` (toutes les 30 s), `POST /api/clips` (JSON et multipart), `PATCH /api/clips/:id`,
  `DELETE /api/clips/:id`, `GET /api/clips/:id/raw`.

Home Assistant parle au **logiciel PC**, pas au site, et le plugin Stream Deck parle au logiciel PC : rien à faire
pour eux. Ne touche ni à `desktop-app/`, ni à `streamdeck-plugin/`, ni à `packages/`, ni à `design-encre/` (le
logiciel et le plugin gardent leur propre copie d'Encre).

Règles qui ne bougent jamais :
- **Pas de page de connexion ni de mot de passe dans MultiOutils** : c'est Authentik.
- L'identité se lit **uniquement** par le kit. Un en-tête `X-Authentik-*` n'est cru que si `X-Passerelle-Cle` est
  une clé acceptée : celle de `site.json` (écrit par l'agent), sinon `PASSERELLE_CLE`. Ne jamais affaiblir ce
  contrôle.
- Les jetons `mo_…` restent tels quels (hachés argon2id, `MAX_TOKEN_CHECKS`, format strict). Pas de
  `SERVICE_JETONS` à la place.
- Les secrets (`.env`, la base) ne sont jamais committés.
- Ne supprime ni ne réécris aucune capture, aucun clip, dossier, étiquette ou jeton sans l'accord de Noë. Une
  colonne ou une table qui ne sert plus reste là.

## 1. Récupère le kit

```bash
mkdir -p server/src/passerelle-kit && cd server/src/passerelle-kit
for f in passerelle-kit.ts passerelle-auth.ts; do curl -fsSLO https://super-nono.cc/kit/node/$f; done
```

Si l'adresse ne répond pas, demande les fichiers à Noë. Ils sont aussi dans le dépôt SuperNon0/site, branche
`main` :
- `passerelle/kits/node/passerelle-kit.ts` et `passerelle/kits/node/LISEZMOI.md` (à lire en entier) ;
- `passerelle/hub/hub/static/kit/passerelle-auth.ts` (dans le dépôt, `kits/node/passerelle-auth.ts` n'est qu'un
  lien vers lui : copie le vrai fichier) ;
- `passerelle/site-essai/node/app.ts` : l'**exemple complet de site**.

**Ne modifie pas les fichiers du kit.** S'il manque quelque chose, dis-le à Noë.

**Vérifie que c'est la bonne version** : `grep -c "commun-secours" server/src/passerelle-kit/passerelle-kit.ts`
doit donner au moins 1.

## 2. Branche le kit

### Node 22 et modules ES

Le kit demande **Node 22.18 ou plus** (il utilise aussi `node:sqlite`) et il est écrit en modules ES
(`import.meta`, `import … from "./passerelle-auth.ts"`). Le serveur est aujourd'hui en Node 20 et compilé en
CommonJS. Voici ce qui a été essayé et qui marche (le kit compile avec `tsc` 5.9 et répond bien) :
- `server/package.json` : `"type": "module"`, et `"engines": {"node": ">=22.18"}` ;
- `server/tsconfig.json` : `"module": "NodeNext"`, `"moduleResolution": "NodeNext"`,
  `"rewriteRelativeImportExtensions": true` ; et `"noUnusedParameters": false` (le kit a un paramètre inutilisé,
  et on n'y touche pas) ;
- dans les fichiers du site, les imports relatifs prennent l'extension `.js` (`from './assets.js'`) ; le kit
  s'importe avec `.ts` : `import { creerKit, reglage } from './passerelle-kit/passerelle-kit.ts';` ;
- `__dirname` n'existe plus en modules ES : remplace-le par `import.meta.dirname` (`assets.ts`, `version.ts`…) ;
- `better-sqlite3` et `argon2` sont des modules natifs : après le passage à Node 22, `npm install` les recompile.

Si tu trouves plus simple et aussi sûr, dis-le à Noë avant de le faire.

### Le kit dans `server/src/index.ts`

```ts
const kit = creerKit(app, {
  id: 'multioutils', nom: 'MultiOutils', racine: <dossier server/>,
  donnees: path.join(env.dataDir, 'kit'), identite: 'seul',
  nouveautes: <server/nouveautes.json>, icones: <server/public/icones>,
  publics: ['/api/health', '/api/captures', '/api/clips'],
});
```

Ce que veulent dire ces réglages :
- `id: 'multioutils'` : le nom court du site, comme son sous-domaine.
- `identite: 'seul'` : « Moi seul ». Toute personne qu'Authentik laisse entrer peut tout faire, comme aujourd'hui.
  Pas de comptes, pas de rôles.
- `donnees` : le sous-dossier `kit/` du dossier de données. Il part ainsi dans les sauvegardes.
- **`publics`** : les adresses du logiciel PC et des Raccourcis. Le kit ne demande pas de personne vérifiée
  dessus ; c'est le garde-fou des jetons `mo_…` d'`apiRouter` qui les protège, comme aujourd'hui. N'y mets
  **rien d'autre**.

L'ordre compte :
1. `helmet`, la redirection des anciennes adresses, les lecteurs de corps (`urlencoded`, `json`), `/public` ;
2. **le kit** (`creerKit`) : sa garde, puis ses adresses communes ;
3. `app.use('/api', apiRouter)` : le garde-fou des jetons reste en tête, et toute route sous `/api` qui n'est pas
   au kit reste sous jeton par défaut ;
4. le refus des formulaires venus d'un autre site, puis les pages ;
5. `kit.terminer()` tout à la fin (les erreurs vont dans le journal du site).

Vérifie que le refus des formulaires ne bloque ni les écrans communs (`/parametres`, fenêtre de mise à jour, Mes
données : leurs appels partent de la même origine, avec `X-Site: 1`), ni les appels du hub (`Authorization:
Bearer …` vers `/api/commun/…`, que le kit vérifie lui-même).

Le kit apporte les adresses communes. Pour chacune, retire la route du site qui faisait la même chose, sinon elle
passe avant celle du kit :
- `/reglages` (le kit renvoie vers `/parametres`) ;
- `/manifest.webmanifest`, les icônes, `/favicon.ico`, `/apple-touch-icon.png`, `/sw.js` : tout `src/pwa.ts` ;
- `/sante`, `/statut`, `/commun/v1/…`, `/api/commun/…`.

Les icônes de MultiOutils vont dans `server/public/icones/`, sous les noms que le kit attend :
- `icone-192.png` et `icone-512.png` ;
- `icone-maskable.png` (512×512, avec une marge de sécurité : reprends `icone-512-maskable.png`) ;
- `apple-touch-icon.png`, 180×180, sans transparence.

Le kit les sert à la racine (`/icone-192.png`…), ouvertes sans connexion (`SKIP_APPLI` côté hub).

**Pourquoi n'ouvrir que ces trois adresses** : si tout `/api` reste ouvert dans le hub, les appels des écrans
communs (`/api/commun/…`) arrivent sans la personne vérifiée et la page Paramètres ne marche plus. Noë changera les
chemins ouverts dans le hub (voir « Pour Noë, après »). Pour le PC et l'iPhone, rien ne change.

## 3. `passerelle.json`, et un vrai compte pour le site

Le site tourne déjà depuis son dépôt (`/opt/multioutils`, cloné par `install/proxmox-lxc.sh`), mais **en root**,
avec un clone superficiel (`--depth 1`), Node 20, et sa propre mise à jour (`src/update.ts`). L'agent du panel :
- fait le `git fetch`, puis la mise à jour en avance rapide ;
- lance les commandes `installer` ;
- redémarre le service et attend `/sante` ;
- revient tout seul à la version d'avant si le site ne redémarre pas.

Le dépôt est partagé avec le logiciel PC : le **dossier du site** pour l'agent est `/opt/multioutils/server`.
Seuls les changements de ce dossier comptent comme une mise à jour du site (un commit du logiciel PC ne fait pas
apparaître « mise à jour disponible »).

Ajoute **`server/passerelle.json`** :

```json
{
  "format": 1,
  "nom": "MultiOutils",
  "langage": "node",
  "utilisateur": "multioutils",
  "service": {"type": "systemd", "nom": "multioutils"},
  "installer": ["npm install --no-workspaces --include=dev --no-package-lock --no-audit --no-fund", "npm run build"],
  "sante": "http://127.0.0.1:3010/sante",
  "sauvegarde": {"chemins": ["data/"], "exclure": ["data/sauvegardes/"]},
  "modules": ["parametres", "apparence", "identite", "ecran_accueil", "donnees", "maj", "version", "journal", "statut", "aide", "maintenance"],
  "nouveautes": "nouveautes.json",
  "idees": "IDEES.md"
}
```

À vérifier en passant :
- **`installer`** : reprends exactement les étapes de `src/update.ts` (`--no-workspaces`, `--include=dev` pour
  garder TypeScript, build). Garde son garde-fou : si `dist/index.js` manque après le build, la commande échoue
  (ajoute-le au script `build` si besoin), et l'agent revient en arrière.
- **`modules`** : seulement les noms que le panel connaît. Pas de `mcp` ni de `botpanel` : MultiOutils n'a ni
  Claude ni notifications, et on n'en ajoute pas.
- **`sauvegarde`** : `data/` garde la base **et** les fichiers des captures et des clips (`data/uploads/`) : ce sont
  les données de Noë, on les garde. Dis à Noë la taille actuelle si tu peux l'estimer.

Écris **`server/scripts/passer-au-panel.sh`**, à lancer **une seule fois** en root dans le LXC. Il fait passer
l'installation actuelle au nouveau modèle, sans perdre une donnée :
1. Arrêter le service `multioutils`.
2. Sauvegarde complète de `/opt/multioutils/server/data` et du `.env` dans
   `/root/multioutils-avant-panel-<date>.tar.gz`.
3. Passer Node à la version 22 (NodeSource `setup_22.x`), et vérifier `node --version` ≥ 22.18.
4. Créer le compte système `multioutils` s'il n'existe pas.
5. Dans `/opt/multioutils` : `git fetch --unshallow` (si le clone est superficiel), puis passer sur la branche
   donnée par `BRANCHE` (`main` par défaut), en avance rapide.
6. `chown -R multioutils:multioutils /opt/multioutils`. Le `.env` reste lisible par root seul : systemd le lit.
7. Ajouter `PASSERELLE_URL_SITE=https://multioutils.super-nono.cc` au `.env` **seulement s'il n'y est pas** (on
   ajoute une ligne, on ne réécrit rien). C'est la seule fois que le `.env` est touché.
8. Lancer les commandes `installer` sous le compte `multioutils` (Node 22 recompile `argon2` et
   `better-sqlite3`).
9. Remettre l'unité systemd, même nom : `User=multioutils`, `Group=multioutils`,
   `WorkingDirectory=/opt/multioutils/server`, `EnvironmentFile=/opt/multioutils/server/.env`,
   `ExecStart=/usr/bin/node dist/index.js`, `Restart=always`.
10. Redémarrer, puis vérifier `/sante` et `/api/health`.

Le script s'arrête au premier problème et remet l'ancien état (code et service), il est **relançable**, et dit à la
fin, en clair, ce qu'il reste à faire. Il ne supprime pas la sauvegarde de `/root`.

`install/proxmox-lxc.sh` (installation neuve) suit le même modèle : Node 22, compte `multioutils`, clone complet,
même unité systemd. Mets aussi à jour `install/README.md`, `install/.env.example` (ajoute
`PASSERELLE_URL_SITE=https://multioutils.super-nono.cc` et, en commentaire, `# PASSERELLE_HUB_URL=` : vide =
déduite de `PASSERELLE_URL_SITE`) et `install/docker-compose.yml` (image Node 22).

L'agent ne touche **jamais** au `.env`.

## 4. Retire ce qui fait doublon avec la Passerelle

Le panel fait désormais ces choses pour tous les sites, de la même façon. Retire-les de MultiOutils :

- **La mise à jour maison** :
  - à retirer : `src/update.ts` (et son redémarrage par `systemd-run`), `/admin/update`, `/admin/update/check`,
    `/admin/update/status`, la carte « Mettre à jour le site » ;
  - à la place : la section commune **Mise à jour** du kit. Le site se met à jour depuis ses propres Paramètres ou
    depuis le panel, par l'agent, avec une sauvegarde avant et un retour tout seul si ça ne redémarre pas. Toujours
    sans jeton GitHub (le dépôt est public) et sans toucher au `.env`.
- **L'apparence maison** : `public/theme.js` et le choix de thème du site laissent la place à l'**Apparence**
  commune (thème, couleur, taille du texte, confort), partagée par tous les sites de Noë.
- **Le service worker et le manifeste maison** (`src/pwa.ts`) : c'est le kit.
- **Les liens « Se déconnecter » et « Mon compte »** : c'est la section commune **Mon compte**.
- **Mes données** : le module commun. Branche-le avec `kit.donnees(exporter, importer)`, au format
  `multioutils-export/1` : dossiers, étiquettes, la liste des captures et des clips avec leurs textes et leurs
  réglages. Les **fichiers** (images, pièces jointes) n'y vont pas : ils sont dans les sauvegardes de l'agent. Les
  jetons d'API n'y vont jamais. L'import demande confirmation (`confirmer`) et dit ce qu'il va remplacer.
- **La sauvegarde datée avant migration** (`sauvegarderBase()`) reste : elle sert encore à toute migration de la
  base.

## 5. La page Paramètres

`/parametres` est une page du site qui contient un seul élément `<div data-commun-parametres></div>` (comme
`site-essai/node/app.ts`) : le kit y met les sections communes. MultiOutils y déclare ses propres sections :

- **Jetons d'API** : une section `libre: true`, dessinée par le JavaScript du site avec `Commun.section(id,
  dessiner)` (voir le LISEZMOI), en reprenant ce qui existe : la liste, « Créer un jeton » (le jeton n'est montré
  qu'une fois, avec un bouton Copier), « Révoquer », « Supprimer » (rouge, `Encre.confirmer(…, {danger: true})`).
  Les routes `/admin/tokens…` restent, hors `/api`, derrière Authentik.
- **Envois** : `reglage(...)` pour la taille maximale d'un envoi (`max_upload_mb`), avec la valeur déjà
  enregistrée.
- **Adresse** : l'adresse du site, les anciennes adresses et « faire confiance à la passerelle » (`trust_proxy`),
  repris de `/admin/site`.

Toute explication va dans `aide:` (la bulle « ? »). Les valeurs déjà enregistrées dans la table `settings` sont
reprises telles quelles, sans rien perdre. `/admin` renvoie vers `/parametres`.

La section commune **Ajouter à l'écran d'accueil** est donnée par le kit : ne la redessine pas.

## 6. L'interface : la charte commune (Encre)

Décision de Noë : **tous ses sites ont la même charte**, MultiOutils compris. Le site garde son contenu et ses
écrans, mais l'interface (couleurs, polices, barres, menus, boutons) vient de la Passerelle.

- Chaque page met dans son `<head>`, comme le site d'exemple :
  `<link rel="stylesheet" href="/commun/v1/commun.css">` et `<script src="/commun/v1/commun.js"></script>`.
  Le kit garde une **copie de secours** de cette interface : le site s'affiche même sans agent. Pour ça :
  - `PASSERELLE_URL_SITE=https://multioutils.super-nono.cc` doit être dans le `.env` (§3) ;
  - la copie va dans le dossier de données du kit (`commun-secours/`) : le compte `multioutils` doit pouvoir y
    écrire ;
  - **aucune copie maison** du style dans le site : `server/public/encre/` part (le style vient toujours de
    `/commun/v1/`, par l'agent ou par le hub). `design-encre/` à la racine reste : il sert au logiciel PC et au
    Stream Deck ;
  - test : sans `site.json` ni agent, `GET /commun/v1/commun.css` répond 200. Si ta machine ne joint pas
    super-nono.cc, dis-le simplement à Noë, sans contourner.
- `site.css` ne garde **que** les composants propres à MultiOutils (galerie, aperçu d'une capture, clips, dépôt),
  écrits avec les variables d'Encre (`--bg`, `--card`, `--line`, `--soft`, `--accent`, `--f-title`…).
- Les outils de `site.js` passent par ceux d'Encre : `Encre.toast`, `Encre.confirmer`, `Encre.demander`,
  `Encre.menu`, `Encre.feuille`. Garde « Annuler » sur les actions réversibles (`Encre.toast(…, {annuler})`).
- Le menu de gauche et la barre du bas sur téléphone restent ceux de MultiOutils (Galerie, Clips, Déposer,
  Paramètres), dessinés avec les classes d'Encre. La barre du bas (`.tabbar`, `.tab`) vient **telle quelle**
  d'Encre : flottante, un peu transparente et floue (la seule chose floue de la charte). Ne la surcharge pas.
- La recherche (Ctrl K) et le sprite d'icônes viennent aussi de l'interface commune.
- La CSP de helmet reste stricte (pas de script ni de style en ligne) : vérifie que `/commun/v1/…` et les écrans
  communs passent (même origine).
- Fais-le **écran par écran** : galerie, aperçu d'une capture, clips, déposer, Paramètres, page introuvable, envoi
  refusé. Vérifie chacun sur ordinateur (aussi en 2560 px : les pages prennent toute la largeur, sans largeur
  maximale fixe) et sur téléphone, en clair et en sombre. Une capture de chaque écran va dans la pull request.

**Règle ferme de Noë (10/12/2026) : un site ne redéfinit JAMAIS l'interface commune.** Une modification faite
sur le hub doit changer tous les sites, sans prompt par site. Le site ajoute **par-dessus**, jamais à la place :
- aucune règle CSS sur une classe commune seule (`.tabbar`, `.tab`, `.side`, `.side-it`, `.top`, `.pages`,
  `.feuille`, `.voile`, `.toasts`, `.toast`, `.q`, et les autres briques : `.btn`, `.carte`, `.liste-r`…) ;
- aucun jeton d'Encre redéfini (`--bg`, `--card`, `--pop`, `--line`, `--text`, `--accent`, `--ok`, `--prog`,
  `--danger`, `--warn`, `--glass`, `--tab-h`, `--tt`, polices…) ;
- aucun flou : pas de `backdrop-filter` dans le site.
Le site écrit ses propres composants avec ses propres classes (préfixe `mo-`), avec les jetons d'Encre. Pour une
variante d'un élément commun : une classe à soi posée sur l'élément (`.feuille.mo-apercu`), jamais une règle sur la
classe commune seule. S'il manque quelque chose dans Encre, on le demande à Noë : c'est ajouté au hub, pour tous.
Contrôlé tout seul par le hub : Vérification, point **B17**, qui doit être coché à la fin.

Règles de Noë sur l'interface (il y tient beaucoup) :
- **Toute explication va dans un « ? »** : descriptions, adresses, détails techniques. On utilise la bulle d'aide
  `<button type="button" class="q" data-t="Titre" data-d="Texte">?</button>`, jamais du texte affiché sous un
  élément. Un écran = un titre, un état court, un « ? », et les boutons rangés : un bouton principal au plus, le
  reste dans un menu « ⋯ ».
- **Aucun vert, nulle part.** Pas d'effet verre.
- Jamais `alert()`, `confirm()` ni `prompt()`.
- Textes en français simple, sans emoji dans l'interface.

## 7. Versions, nouveautés, idées

Règle de Noë, la même partout : une version a **trois nombres X.Y.Z**.
- Une grosse mise à jour (nouvelles fonctions) fait +0.1.0, ou +0.2.0 si elle est très grosse.
- Une petite correction fait +0.0.1.
- Jamais deux envois avec la même version. Tant que Noë n'a pas validé le site, on reste en 0.x.y.

- Le site est en 0.5.0 : ce chantier, très gros, le fait passer à **0.7.0**.
- `server/nouveautes.json` : la liste des versions, la plus récente d'abord. Format :
  `[{"version": "0.7.0", "date": "…", "titre": "…", "points": ["…"]}]`, en français simple, quelques points
  courts. Reprends les versions passées du site que tu retrouves (0.5.0, 0.4.2…).
- `server/package.json` suit la première entrée (c'est elle que montre `/api/health`, et le logiciel PC
  l'affiche). Le cache de `/sw.js` suit la version (c'est le kit).
- Chaque correction poussée ensuite sur la branche fait monter la version : 0.7.1, 0.7.2…
- La version du logiciel PC (`desktop-app/`, 0.21.x) ne bouge pas : ce chantier ne le touche pas.
- Les idées pour plus tard vont dans `server/IDEES.md`, une par ligne « - … ».

## 8. Vérifie, puis livre

- Lance le site en local avec Node 22 et `PASSERELLE_DEV_EMAIL=moi@exemple.fr PASSERELLE_DEV_ADMIN=1`, puis ouvre :
  - `/`, chaque écran et `/parametres` (sections communes + Jetons d'API, Envois, Adresse) ;
  - `/sante`, `/statut`, `/api/commun/contrat`, `/commun/v1/manifeste.json` ;
  - `/manifest.webmanifest`, `/icone-192.png`, `/apple-touch-icon.png`, `/favicon.ico`, `/sw.js`.
- **Le logiciel PC et l'iPhone**, sans `PASSERELLE_DEV_EMAIL` (comme s'ils venaient d'Internet, sans personne
  vérifiée) :
  - avec un jeton existant, créé **avant** ta branche : `GET /api/health`, `GET /api/captures?page=1`,
    `POST /api/captures`, `POST /api/clips` (JSON et multipart), `GET /api/clips?since=`, `PATCH`, `DELETE`,
    `/api/clips/:id/raw` : mêmes codes et mêmes réponses qu'avant (compare avec `main`) ;
  - sans jeton ou avec un faux : 401 partout sauf `/api/health` ;
  - le même jeton marche encore après le passage à Node 22 et une mise à jour par l'agent.
- **La sécurité** :
  - de faux en-têtes `X-Authentik-Email` sans la bonne clé sont refusés (401) sur les pages et `/api/commun/…` ;
  - aucune page, aucun fichier de capture ou de clip (`/media/:id`, `/clips/:id/raw`) n'est lisible sans
    personne vérifiée ;
  - le garde-fou d'`apiRouter` est toujours en tête : une route ajoutée sous `/api` est sous jeton.
- Lance `npm run typecheck` et `npm run build` dans `server/`, et les cas communs du kit
  (`python3 passerelle/kits/tester.py node` dans le dépôt SuperNon0/site) s'ils s'appliquent. Ajoute des tests pour
  l'export et l'import de Mes données, et pour « jeton mo_ toujours accepté, page refusée sans personne ».
- Essaie `server/scripts/passer-au-panel.sh` dans un conteneur jetable (Debian 12), avec une fausse installation à
  l'ancienne (root, Node 20, clone `--depth 1`, un jeton créé avant) : les données sont là après, le service démarre
  sous `multioutils`, le jeton marche, et relancer le script ne casse rien.
- Mets à jour `CLAUDE.md` (le kit, l'agent, « Moi seul » par le kit, les trois adresses ouvertes, la charte
  commune, Node 22, plus de mise à jour maison), `README.md`, `docs/04-api-serveur.md`, `docs/02-demarrage.md` et
  `install/`.
- Pousse la branche `panel-passerelle`, ouvre une pull request en **brouillon** avec les captures, et donne à Noë
  la liste de ce qui a changé, en phrases simples. **Ne fusionne pas.**

## Pour Noë, après (ne rien faire de ça toi-même)

1. Dans le LXC de MultiOutils, en root :
   `BRANCHE=panel-passerelle bash -c "$(curl -fsSL https://raw.githubusercontent.com/SuperNon0/MultiOutils/panel-passerelle/server/scripts/passer-au-panel.sh)"`.
   Le logiciel PC et l'iPhone continuent de marcher pendant et après.
2. Dans la Passerelle, ouvrir Sites → MultiOutils → « Brancher l'agent ». Le dossier est
   `/opt/multioutils/server`. Mettre la branche `panel-passerelle` pour l'essai (`main` après la fusion). Coller la
   commande donnée dans le LXC de MultiOutils. (Entre l'étape 1 et celle-ci, les pages du site peuvent refuser
   l'entrée : c'est normal, l'agent apporte la clé. Le PC et l'iPhone, eux, marchent.)
3. Dans la Passerelle, Sites → MultiOutils → chemins ouverts sans connexion : remplacer la ligne `/api` par ces
   trois lignes : `/api/health`, `/api/captures`, `/api/clips`.
4. Ouvrir https://multioutils.super-nono.cc : vérifier la galerie, les clips et Paramètres. Sur le PC, « Tester la
   connexion » dans le logiciel, puis copier un texte et vérifier qu'il arrive dans Clips. Sur l'iPhone, lancer un
   Raccourci.
5. Essayer la mise à jour depuis MultiOutils (Paramètres → Mise à jour) puis depuis le panel. Quand tout est bon,
   dire « fusionne » dans le projet MultiOutils.
