# Lanceur MultiOutils : partie 2, le logiciel MultiOutils

> **À coller dans le projet MultiOutils** (dépôt `SuperNon0/MultiOutils`, dossier `desktop-app/`, Electron 33,
> React, design Encre). Ce texte vient du projet Hub (`SuperNon0/site`, fichier
> `passerelle/futur/multioutils-lanceur/partie-multioutils.md`). La vue d'ensemble et les choix de Noë sont dans
> `passerelle/futur/multioutils-lanceur/README.md` du dépôt `SuperNon0/site` : lis-la d'abord, ainsi que
> `partie-hub.md` (§ H5 : le **contrat « hôte »**, à suivre à la lettre).
>
> **À lancer seulement quand la partie hub est faite** (au moins H1 à H5) : agent Windows, liste des sites
> `/api/lanceur/sites`, mode intégré dans l'interface commune. Avant, vérifie sur le hub que c'est bien en place.

## Le but

Le logiciel MultiOutils ouvre **tous les sites de Noë dans sa fenêtre**, comme s'ils en faisaient partie, et le
logiciel et les sites ne font **qu'une seule chose** : une seule barre à gauche, les mêmes Paramètres, les mêmes
mots, le même style, la même apparence.

## Règles à garder

- Suis le `CLAUDE.md` de MultiOutils : français simple, jamais `alert()`/`confirm()`/`prompt()`, pas de vert, pas de
  verre ni de flou (sauf la barre du bas d'Encre sur téléphone, sans objet ici).
- **Fusionner sur `main` publie** (installeur + mise à jour du site) : jamais sans l'accord de Noë. Travaille sur
  une branche.
- Versions : trois nombres, entrée en tête de `desktop-app/src/common/changelog.json`, la version monte à chaque
  changement poussé (grosse mise à jour +0.1.0).
- Toute explication dans une bulle « ? », jamais en texte affiché. Pages sur toute la largeur.
- Le logiciel ne crée aucune notification BotPanel et ne parle pas à BotPanel.
- **Ne touche pas au lien actuel logiciel → site MultiOutils** (captures, clips relevés toutes les 30 s, « Tester
  la connexion », jetons `mo_`) : il continue de marcher tel quel, à côté du lanceur.
- Le site MultiOutils (`server/`) n'est **pas** concerné par ce travail, sauf s'il passe en mode intégré comme les
  autres sites (automatique, par l'interface commune).

## M1. Le logiciel rejoint le panel, avec son agent

- Ajoute `passerelle.json` (genre `"logiciel"`, voir `partie-hub.md` § H1) à `desktop-app/`.
- L'installeur pose l'agent Windows du hub et le lance avec le logiciel (il s'arrête avec lui). L'enregistrement se
  fait comme pour un site : assistant « Nouveau site » du hub → « Logiciel PC » → une commande PowerShell.
- Quand l'agent demande « Mettre à jour », le logiciel lance **sa** mise à jour actuelle (bouton GitHub existant).
- Les erreurs du logiciel (processus principal et fenêtres) sont écrites là où l'agent les relève, pour le journal
  d'erreurs regroupé du hub.

## M2. Le style et l'apparence viennent du hub

- Le logiciel utilise l'**interface commune** `/commun/v1/` copiée par l'agent (dans
  `%APPDATA%\MultiOutils\passerelle\`), à la place de sa copie maison d'Encre (`renderer/src/encre/`). Une copie
  de secours est livrée dans l'installeur : **le logiciel s'affiche toujours**, même sans agent ni Internet.
- L'**apparence de Noë** (couleur, sombre/clair, taille du texte, confort) vient du hub par l'agent (`site.json`) ;
  quand Noë la change sur le hub, le logiciel suit tout seul. Plus de choix d'apparence propre au logiciel :
  Paramètres → Apparence est la section commune.
- Le logiciel ne redéfinit jamais les classes ni les jetons d'Encre : il ajoute ses composants avec ses propres
  classes.

## M3. Une seule barre à gauche

```
OUTILS        Captures · Presse-papiers · Lanceur · …
MES SITES     ■ Ciné            ← logo et couleur du site
                │ Accueil       ← menus du site (contrat « hôte », message « menus »)
                │ Bibliothèque ◀
              ■ BotPanel
              ■ RecipeLog  (2)  ← chiffre rose : nouvelle version
              ■ FuelLog     ●   ← point rouge : le site ne répond plus
              ■ Passerelle (hub)
───────────
Noë · Paramètres · Aide · Se déconnecter   ← bas de barre identique aux sites
```

- **Mes sites** : la liste vient de `GET https://<domaine>/api/lanceur/sites` (appelée **avec la session des vues**,
  `session.fromPartition("persist:sites").fetch(…)`, en-tête `Accept: application/json` ; une réponse 401 = afficher
  « Se reconnecter ») (seulement les sites avec un agent
  connecté), gardée en cache pour s'afficher tout de suite, rafraîchie régulièrement. Pas d'ajout à la main.
- Ouvrir un site : ses **menus se déplient sous son nom** ; les autres sites restent visibles. Un clic sur un menu
  envoie `{passerelle: "aller", adresse}`.
- **Pastilles** : point rouge si `etat` vaut `panne`, chiffre rose s'il y a `nouvelle_version`.
- Le **bas de barre** reprend le dessin commun du hub (compte, Paramètres, Aide, Se déconnecter). Site ouvert :
  « Paramètres » ouvre **ceux du site** (adresse `parametres` du message « menus ») ; sinon ceux du logiciel.

## M4. Les sites dans la fenêtre

- Une **`WebContentsView`** par site ouvert, à droite de la barre, sans cadre ni bordure visible. Les vues ouvertes
  **restent chargées** (6 au plus, la plus ancienne se ferme) : revenir sur un site est instantané.
- Session Electron persistante `persist:sites`, partagée par toutes les vues : **une seule connexion** pour tous les
  sites, gardée un mois.
- Un script `preload` dédié aux vues expose `window.passerelleHote.envoyer(message)` (via `contextBridge`) et
  transmet les messages de l'hôte au site par un `MessageEvent`. Dès le chargement : `{passerelle: "integre",
  hote: "multioutils"}`. Le reste suit le contrat « hôte » v1 (`partie-hub.md` § H5) : `menus`, `titre`, `pret`,
  `touche`, `aller`, `retour`. Les menus reçus sont les pages que le site déclare (`kit.menu`, barre commune :
  `docs/barre-commune.md` du dépôt SuperNon0/site) ; la barre du site, posée par le hub, se cache toute seule.
- Seules les adresses `https://*.<domaine>` (et `https://<domaine>`) restent dans la fenêtre. **Tout autre lien**
  (YouTube, TMDB…) s'ouvre dans le navigateur normal (`shell.openExternal`), y compris `window.open`.
- Pas de `nodeIntegration` dans ces vues, `contextIsolation` et `sandbox` activés. Le `preload` n'expose
  `passerelleHote` qu'aux pages du domaine, et rien d'autre du logiciel (aucun accès aux fichiers).
- Messages reçus d'un site : ne croire que ceux de **sa** vue ; `aller` seulement vers un chemin du même site.
- **Site pas encore en mode intégré** (pas de message `pret` après quelques secondes, ancienne interface commune) :
  l'afficher tel quel, sans rien cacher ni réécrire ses styles, et le signaler dans le journal.
- **Téléchargements** (export « Mes données », fichiers des sites) : `will-download` → fenêtre « Enregistrer
  sous » de Windows, dossier Téléchargements par défaut. Envoyer un fichier (`<input type=file>`) marche déjà.
- **Permissions** demandées par un site (notifications, micro, caméra, position…) : refusées par défaut ;
  seule l'écriture dans le presse-papiers est permise.
- **Clic droit** dans une vue : Copier, Coller, Ouvrir le lien dans le navigateur, Recharger. **Recharger** aussi
  par F5 / Ctrl+R sur le site ouvert.
- La vue garde la page **où on l'a laissée** au redémarrage du logiciel (dernière adresse de chaque site).

## M5. La connexion

- La première fois, la vue montre la page de connexion d'Authentik (dans la fenêtre, pas dans le navigateur).
  Noë se connecte avec sa **clé d'accès Windows Hello** ou e-mail + mot de passe ; c'est gardé un mois.
- Google refuse souvent les connexions dans un logiciel : si c'est le cas, une bulle « ? » le dit et propose la clé
  d'accès. Pas de jeton qui ouvrirait les sites sans connexion.
- Vérifie que la clé d'accès (WebAuthn / Windows Hello) marche dans Electron 33 ; sinon, dis-le à Noë.
- Toute la connexion se passe sur `auth.<domaine>` (même domaine : elle reste dans la vue). Si Noë essaie Google,
  la page de Google doit rester dans la vue pendant la connexion (exception à la règle « autres liens dans le
  navigateur »), sinon la connexion ne revient jamais.
- **Se déconnecter** : `https://<domaine>/outpost.goauthentik.io/sign_out`, puis effacer les cookies de
  `persist:sites` et fermer les vues.

## M6. Quand un site ne répond pas

- Sur une erreur de chargement (ou `etat: "panne"`) : un écran au style commun, « Ciné ne répond pas » et un
  bouton **Réessayer**, jamais la page d'erreur brute de Chromium.

## M7. Paramètres : les mêmes que les sites

- **« Réglages » devient « Paramètres »** partout (textes, `i18n/fr.json`, menus, tray) : les mots suivent le
  lexique de la charte du hub.
- Les sections communes, **dans le même ordre et au même dessin que les sites** (interface commune) : Apparence,
  Identification, Mes données, Mise à jour, Quoi de neuf, Journal d'erreurs, Aide.
- Les réglages propres au logiciel (Captures, Raccourcis, Presse-papiers, Lanceur, Stream Deck…) vont dans **une
  section « MultiOutils »**, à la même place que celle où chaque site range ses réglages à lui.
- Nouvelle partie dans cette section : **Mes sites** : cases pour choisir les sites affichés, glisser pour les
  ranger.
- **Mise à jour** : la page du logiciel, **dans le logiciel** (depuis GitHub), avec ou sans agent, même quand la
  Passerelle est arrêtée (Noë, 22/12). Un bouton en bas ouvre les mises à jour des sites dans le hub.
- **Quoi de neuf, Journal d'erreurs** : ce sont les **pages regroupées du hub** (logiciel + tous les sites),
  ouvertes dans la fenêtre ; pas de deuxième version dans le logiciel.

## M8. Recherche et raccourcis

- **Alt+Espace** (lanceur existant, `docs/07-lanceur.md`) : nouveau fournisseur « Sites ». Taper « ciné » ouvre
  Ciné ; taper le nom d'une page (« ciné listes ») ouvre cette page (les pages déclarées par le site, message
  `menus`). **Pas de recherche dans le contenu des sites** (Noë, 15/12/2026 : il ne s'en servirait pas).
- **Ctrl+K** dans la fenêtre : la boîte de recherche du logiciel (ses outils, les sites et leurs pages), comme
  celle du hub. Un site en mode intégré envoie `{passerelle: "touche", touche: "ctrl+k"}` : c'est cette boîte qui
  s'ouvre.
- **Ctrl+,** ouvre les Paramètres (du site ouvert, sinon du logiciel) ; **Échap** ferme la fenêtre ouverte.

## M9. Le hub dans le logiciel

- « Passerelle (hub) » est dans Mes sites, comme les autres : le panel (mises à jour, sauvegardes, erreurs…)
  s'ouvre dans la fenêtre.

## M10. Pour essayer

- La page « hôte d'essai » du hub (`partie-hub.md` § H5) montre ce que le logiciel doit envoyer et recevoir.
- Essayer d'abord avec les sites d'essai du hub (`essai.`, `essai-node.`), puis Ciné, BotPanel et le hub.
- Cas à essayer : première connexion, connexion expirée, site éteint, PC sans Internet (copie du style et liste
  en cache), téléchargement, lien externe, Alt+Espace « ciné listes », Ctrl+K dans un site, changement de couleur sur
  le hub (le logiciel suit).

## Non retenu par Noë

Pas de deuxième fenêtre, pas de Ctrl+1…9, pas de bouton Stream Deck par site, pas de glisser une capture vers un
site, pas de zoom gardé par site, pas d'ajout d'un site à la main.

## Ordre conseillé

M1 → M2 → M4 → M3 → M5 → M6 → M7 → M8 → M9. Captures (ordinateur, clair et sombre) à chaque étape pour Noë.
Ne fusionne rien sans son accord.
