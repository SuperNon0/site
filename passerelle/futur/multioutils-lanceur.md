# Projet futur : MultiOutils, le lanceur de tous les sites

> **Statut : idée validée, pas encore développée.** Cahier des charges final, choisi par Noë le 15/12/2026
> (page à cocher : https://claude.ai/artifact/Ln4nAou1S9VvUUPjoCGX9G). Branche : `future/multioutils-lanceur`.
> À faire **après** que MultiOutils (le site) a rejoint le panel (`prompts/multi-outils-rejoint-le-panel.md`).

## L'idée en une phrase

Le logiciel PC **MultiOutils** (dépôt `SuperNon0/MultiOutils`, `desktop-app/`, Electron) ouvre tous les sites de
Noë **dans sa fenêtre**, et le logiciel et les sites ont l'air d'**une seule et même chose** : une seule barre à
gauche, les mêmes Paramètres, les mêmes mots, le même style.

## Ce que Noë veut voir

```
┌──────────────────────┬────────────────────────────────────────────┐
│ M  MultiOutils       │  Bibliothèque                              │
│ OUTILS               │                                            │
│   Captures           │   (la page de Ciné, sans sa propre barre)  │
│   Presse-papiers     │                                            │
│   Lanceur            │                                            │
│ MES SITES            │                                            │
│ ■ Ciné               │                                            │
│   │ Accueil          │                                            │
│   │ Bibliothèque ◀   │                                            │
│   │ Listes …         │                                            │
│ ■ BotPanel           │                                            │
│ ■ RecipeLog      (2) │  ← pastille : nouvelle version             │
│ ■ FuelLog         ●  │  ← point rouge : le site ne répond plus    │
│ ■ Passerelle (hub)   │                                            │
│ ─────────────────────│                                            │
│ Noë · Paramètres · ? │  ← bas de barre identique partout          │
└──────────────────────┴────────────────────────────────────────────┘
```

## Choix de Noë (15/12/2026)

### 1. Affichage

- Le site s'ouvre **dans la fenêtre de MultiOutils**, à droite de la barre (pas de 2e fenêtre).
- **Barre de gauche** : les menus du site **se déplient sous son nom** dans la barre de MultiOutils. Les autres
  sites restent visibles.
- **Aucune double barre, aucune impression de surcouche** : la barre commune du site (celle du hub) est cachée
  quand le site est ouvert dans le logiciel. C'est le **« mode intégré »**.

### 2. Connexion

- Noë se connecte **une fois** dans MultiOutils (clé d'accès Windows Hello, ou e-mail + mot de passe), la
  connexion est **gardée 1 mois** (durée des sessions Authentik). C'est toujours Authentik qui décide.
- Pas de connexion Google dans le logiciel : Google refuse souvent les connexions dans un logiciel.
- Pas de clé « entrée automatique » qui ouvrirait tous les sites.

### 3. Les sites proposés

- La **liste vient toute seule du hub** (nom, adresse, logo, couleur) : rien à taper.
- **Seulement les sites de Noë qui ont un agent connecté** au panel. Un site sans agent n'apparaît pas (remarque
  de Noë). Pas d'ajout d'un site à la main.
- Noë **choisit quels sites apparaissent et leur ordre** (Paramètres du logiciel).
- **Logo et couleur** de chaque site repris du site.
- **Le hub (panel)** s'ouvre aussi dans MultiOutils.

### 4. Idées retenues

- Les sites déjà ouverts **restent chargés** (retour instantané, page là où on l'a laissée).
- **Pastilles** dans la barre : point rouge si le hub voit qu'un site ne répond plus, chiffre rose s'il y a une
  nouvelle version.
- **Alt+Espace** (lanceur existant, `docs/07-lanceur.md` de MultiOutils) : taper « ciné » ouvre Ciné.
- **Chercher dans un site depuis le lanceur** : « ciné dune » ouvre Ciné et cherche « dune » (chaque site doit
  savoir répondre : une adresse de recherche commune, à ajouter aux kits).
- **Joli message** si un site ne répond pas (« Ciné ne répond pas » + Réessayer), jamais une page d'erreur brute.
- Les **liens vers d'autres sites** (YouTube, TMDB…) s'ouvrent dans le navigateur normal.
- **Le même mode intégré sert au panel téléphone** (`super-nono.cc/telephone`) : on règle les deux d'un coup.

Non retenus : Ctrl+1…9, bouton Stream Deck par site, glisser une capture vers un site, zoom gardé par site, ajout
d'un site à la main, 2e fenêtre.

### 5. Le logiciel fonctionne comme un site, avec son agent

Remarque de Noë : **le logiciel doit marcher comme un site**, donc il a **son propre agent**. Il y aura un agent
sur MultiOutils le site **et** un agent sur MultiOutils le logiciel. L'agent du logiciel est un peu différent
(Windows, pas de systemd, pas de sauvegarde du LXC) mais **fait les mêmes choses** :

- il appelle le hub (`https://super-nono.cc/api/agent/v1/…`, comme les autres agents, jamais l'inverse) ;
- il annonce la version du logiciel, son état, ses erreurs ;
- il copie l'**interface commune** `/commun/v1/` (style, Paramètres communs) et l'**apparence** de Noë (couleur,
  sombre ou clair, taille du texte) et **en garde une copie** : le logiciel s'affiche toujours, même sans Internet ;
- quand Noë change la couleur sur le hub, **le logiciel suit tout seul** (ce chemin direct remplace celui « hub →
  site MultiOutils → logiciel » proposé avant).

### 6. Une seule chose partout (tout coché)

- **Mêmes Paramètres** dans le logiciel que dans les sites : mêmes sections, même ordre, même dessin (Apparence,
  Identification, Mes données, Mise à jour, Nouveautés, Journal d'erreurs, Aide). Le logiciel utilise l'interface
  commune du hub, comme un site.
- Les **réglages propres** (captures, raccourcis, presse-papiers) vont dans une section au nom du logiciel, **au même
  endroit** que celle où chaque site range ses réglages à lui.
- **Les mêmes mots partout** : une liste fixée dans la charte (toujours « Paramètres », jamais « Réglages » ;
  « Mise à jour », « Quoi de neuf »…) et les mêmes icônes pour les mêmes choses.
- **Le bas de la barre identique** partout : compte, Paramètres, Aide, Se déconnecter, dans le même ordre.
- **Paramètres d'un site depuis la barre** : Ciné ouvert, le bouton Paramètres du bas ouvre ceux de Ciné.
- **Une seule page « Mises à jour »** pour le logiciel et tous les sites.
- **Un seul « Quoi de neuf »** regroupé.
- **Un seul journal d'erreurs** regroupé (les erreurs du logiciel remontent au hub par son agent).
- **Ctrl+K cherche partout**, même dans un site ; **les mêmes raccourcis clavier** partout (Ctrl+K recherche,
  Ctrl+, Paramètres, Échap ferme).
- **Le logiciel apparaît dans le panel du hub**, comme un site (version, allumé ou non, mise à jour).
- La **liste de vérification** de la charte (`charte/VERIFICATION.md`) couvre aussi le logiciel.

## Comment on le ferait (pistes techniques)

- **Affichage** : une vue web d'Electron (`WebContentsView`) par site ouvert, gardée en mémoire. Ce n'est pas une
  iframe : rien à débloquer côté sites (`X-Frame-Options` ne s'applique pas). Session Electron persistante
  (`persist:sites`) pour garder la connexion Authentik un mois.
- **Mode intégré** (dans l'interface commune `/commun/v1/`, donc pour **tous** les sites d'un coup, sans prompt par
  site) : le logiciel le signale à la page ; la page cache sa barre et son bas de barre, et donne **la liste de ses
  menus** (nom, icône, adresse, menu actif) au logiciel, qui les dessine sous le nom du site. Même mécanisme pour le
  panel téléphone.
- **Liste des sites** : lue sur le hub (sites avec agent connecté, logo, couleur, état, version).
- **Recherche dans un site** : une adresse commune ajoutée aux deux kits (`kits/cas.json`), que le site remplit s'il
  sait chercher.
- **Agent Windows** : le même code Go (`passerelle/agent/`) compilé pour Windows, avec les actions qui n'ont pas de
  sens retirées (pas de systemd, pas de sauvegarde de LXC) ; mise à jour du logiciel par son système actuel (GitHub).
  Enregistré dans le hub comme un « site » de type logiciel.
- **Mêmes mots** : ajouter un lexique à la charte (`charte/CHARTE.md`) et des points à `VERIFICATION.md`.

## Ordre proposé

1. MultiOutils (site) rejoint le panel (prompt existant).
2. Agent Windows + le logiciel apparaît dans le panel ; style et apparence copiés par l'agent.
3. Mode intégré dans `/commun/v1/` (essayé sur les sites d'essai, puis le panel téléphone).
4. Le lanceur dans le logiciel : liste des sites, vues gardées en mémoire, connexion, pastilles, joli message.
5. Une seule chose partout : Paramètres du logiciel sur l'interface commune, lexique, pages regroupées
   (mises à jour, Quoi de neuf, erreurs), Ctrl+K, raccourcis.
6. Alt+Espace et recherche dans un site.

Comme toujours : d'abord sur le hub et les sites d'essai, puis un prompt détaillé pour le dépôt MultiOutils
(Claude ne met pas les autres dépôts à jour lui-même).
