# Lanceur MultiOutils : partie 1, le hub

> Ce que **le hub** (dépôt `SuperNon0/site`) doit faire pour que le logiciel MultiOutils devienne le lanceur de
> tous les sites. Vue d'ensemble et choix de Noë : [`README.md`](README.md). L'autre moitié :
> [`partie-multioutils.md`](partie-multioutils.md).
>
> Avant de coder : lire `CLAUDE.md`, `passerelle/DECISIONS.md`, `passerelle/panel/ARCHITECTURE.md` (§0) et le
> `LISEZMOI.md` des modules touchés. Comme toujours : d'abord le hub et les sites d'essai, une branche de travail, et
> on ne fusionne que quand Noë dit « fusionne ». Chaque étape poussée fait monter la version du hub.

## Résultat attendu

- Le logiciel MultiOutils est **un « site » du panel**, avec son agent : version, allumé ou non, mise à jour,
  erreurs, style et apparence copiés du hub.
- Le hub donne au logiciel **la liste des sites** à afficher.
- **N'importe quel site** (sans prompt par site) sait s'afficher **en mode intégré** : sans sa barre, en donnant ses
  menus à l'appli qui l'affiche. Le logiciel et l'appli « Mes sites » du téléphone s'en servent.
- La recherche, les raccourcis, les mots et le bas de barre sont **les mêmes partout**.

## H1. L'agent pour Windows

- Même code Go (`passerelle/agent/`), compilé aussi pour `windows/amd64` dans `construire.sh` ; `SHA256SUMS` le
  couvre (sinon il refuse la mise à jour).
- Un **genre** de projet dans `passerelle.json` : `"genre": "logiciel"` (défaut `"site"`). En genre logiciel :
  - pas de systemd, pas de sauvegarde ni de retour en arrière de LXC, pas de redémarrage de service, pas de DNS ;
  - il tourne **avec le logiciel** (lancé par lui, ou tâche de connexion Windows) et s'arrête avec lui ;
  - il garde ses fichiers dans `%APPDATA%\MultiOutils\passerelle\` (`site.json`, copie de `/commun/v1/`) ;
  - « Mettre à jour » demande au logiciel de lancer **sa** mise à jour actuelle (GitHub), pas `git pull`.
- Il fait le reste **comme les autres agents** : battement vers `https://<domaine>/api/agent/v1/battement`
  (jamais l'inverse), version lue dans le fichier de nouveautés du logiciel, erreurs remontées, copie de
  l'interface commune et de l'**apparence de Noë**, mise à jour de l'agent vérifiée par `SHA256SUMS`.
- **Le hub ne peut pas appeler le PC** (il n'a pas d'adresse fixe, il est souvent éteint). Ce que le hub va
  aujourd'hui chercher chez un site (`/api/commun/nouveautes`, `/api/commun/erreurs`, `/statut`) est donc
  **envoyé par l'agent** avec son battement (ou un envoi à part, avec le même jeton).
- **Format des nouveautés** : MultiOutils a son `desktop-app/src/common/changelog.json` (clés `version`, `date`,
  `titre`, `nouveautes`). `passerelle.json` donne le chemin du fichier ; l'agent le convertit au format de la
  charte (`points`) au lieu d'obliger le logiciel à changer de fichier.
- L'agent tourne **sans droits administrateur**. Un binaire non signé peut déclencher l'avertissement de Windows
  (SmartScreen) : l'installeur du logiciel le pose, ce qui évite d'avoir à le lancer à la main.
- Tests : `go test ./...` couvre le genre logiciel (actions refusées, chemins Windows, envoi des nouveautés et
  erreurs, conversion du changelog).

## H2. Le genre « logiciel » dans le panel

- Fiche du panel : nom, version, « allumé » (dernier battement), « nouvelle version », Mettre à jour, journal
  d'erreurs, Quoi de neuf. Pas d'adresse web, pas de fournisseur Authentik, pas de pare-feu, pas de sauvegarde.
- Assistant **« Nouveau site »** (module `nouveau`) : choix « Logiciel PC » qui donne le `passerelle.json` et la
  commande d'installation de l'agent pour Windows (PowerShell, une ligne), comme pour un site.
- **Éteint n'est pas en panne** : un PC s'éteint tous les jours. Pour le genre logiciel, aucune alerte BotPanel
  « ne répond plus » ; la fiche montre « éteint depuis … » en gris.
- **Deux fiches distinctes** : « MultiOutils » (le site, son agent dans le LXC) et « MultiOutils (logiciel) ». Le
  nom les distingue partout (panel, Quoi de neuf, erreurs).
- **Plusieurs PC** : si le logiciel est installé sur plusieurs PC, chacun a son agent et son jeton, rangés comme
  **appareils** d'une seule fiche « MultiOutils (logiciel) » (version et état par PC). À confirmer avec Noë.
- Le logiciel compte dans la **vérification de la charte** (module `verification`) avec les points du § H8.

## H3. La liste des sites pour le lanceur

- `GET /api/lanceur/sites` (derrière Authentik : le logiciel l'appelle avec sa session de connexion) renvoie,
  **seulement pour les sites qui ont un agent connecté** (règle de Noë) :
  `[{id, nom, adresse, logo, couleur, ordre, etat: "ok"|"panne"|"maintenance", version, nouvelle_version}]`.
- Le hub (panel) lui-même est dans la liste (numéro 0).
- Même source que l'appli « Mes sites » (`modules/telephone/_sites`), pour ne pas avoir deux listes.
- Le choix « quels sites et dans quel ordre » est **rangé côté logiciel** (Paramètres du logiciel), pas dans le hub.
- Connexion expirée (au bout d'un mois) : l'adresse répond par la redirection vers la connexion d'Authentik. Elle
  doit répondre **401 en JSON** quand on l'appelle avec `Accept: application/json`, pour que le logiciel affiche
  « Se reconnecter » au lieu d'une erreur.

## H4. Le style et l'apparence du logiciel

- Rien de neuf pour le style : l'agent copie `/commun/v1/` comme pour un site.
- L'**apparence** (couleur, sombre/clair, taille du texte, confort) : l'agent la reçoit avec sa configuration et
  l'écrit dans `site.json` ; quand Noë la change sur le hub, le logiciel suit au battement suivant.
- Le logiciel garde la dernière copie : il s'affiche toujours, même sans Internet.

## H5. Le mode intégré (dans `/commun/v1/`, pour tous les sites)

Le site est affiché **dans** une appli (« hôte ») : le logiciel MultiOutils ou l'appli « Mes sites » du téléphone.
Alors le site **cache sa barre** (menu de gauche, barre du bas, bas de barre) et **donne ses menus à l'hôte**, qui
les dessine dans **sa** barre. Une seule barre, aucune impression de surcouche.

Le changement est dans `commun/v1/rendu.js` + `rendu.css` (et `encre.css` si besoin, classe `html.integre`) :
**tous les sites l'ont d'un coup**, sans prompt par site (règle du 10/12).

### Pas d'éclair de la barre au chargement

Le site doit savoir **avant de s'afficher** qu'il est dans un hôte, sinon sa barre apparaît puis disparaît :

- logiciel : `window.passerelleHote` existe déjà quand la page démarre (posé par le `preload`) → `demarrage.js` met
  `html.integre` tout de suite ;
- téléphone : l'appli ouvre le site avec `?passerelle_integre=telephone` ; `demarrage.js` le garde dans
  `sessionStorage` (les pages suivantes restent intégrées) et retire le paramètre de l'adresse.

### Contrat « hôte » v1 (les deux parties le suivent à la lettre)

Les messages sont des objets `{passerelle: "<type>", ...}`.

- **Transport** :
  - dans le logiciel (Electron) : le script `preload` de la vue expose `window.passerelleHote` avec
    `envoyer(message)` ; l'hôte envoie au site par un `MessageEvent` sur `window` ;
  - dans l'appli téléphone (cadre) : `parent.postMessage(message, origineDuHub)` ; l'hôte répond par
    `postMessage`. Accepté seulement du domaine, comme le message `retour` actuel.
- **Hôte → site**
  - `{passerelle: "integre", hote: "multioutils" | "telephone"}` : passe en mode intégré (`html.integre`).
  - `{passerelle: "aller", adresse: "/bibliotheque"}` : ouvre cette page du site (même site seulement).
  - `{passerelle: "retour"}` : page précédente (existe déjà).
  - `{passerelle: "chercher", texte: "dune"}` : ouvre la recherche du site sur ce texte.
- **Site → hôte**
  - `{passerelle: "pret", site: {nom, version}}` : le site est chargé.
  - `{passerelle: "menus", menus: [{nom, icone, adresse, groupe?}], actif: "/bibliotheque", parametres: "/parametres"}` :
    envoyé au chargement et à chaque changement de page. `icone` = nom d'icône du sprite commun.
  - `{passerelle: "titre", titre: "Bibliothèque"}`.
  - `{passerelle: "touche", touche: "ctrl+k" | "ctrl+," }` : en mode intégré, ces raccourcis vont à l'hôte (une
    seule recherche, un seul bouton Paramètres).
- Les menus sont **lus dans la barre que le site dessine déjà** avec les classes d'Encre (liens du menu de
  gauche `.side` et de la barre du bas `.tabbar` : texte, icône, adresse, lien actif) : **aucun site n'a rien à
  déclarer de plus**. Un site qui dessine sa barre autrement est signalé par la vérification (§ H8).
- Sans hôte, rien ne change : le site s'affiche comme aujourd'hui.
- **Sécurité** : `aller` n'accepte qu'un chemin du même site (commence par `/`, jamais `//`, `javascript:` ni
  adresse complète) ; `chercher` est du texte, jamais du HTML ; les messages d'une autre origine sont ignorés.
- Le contrat porte un numéro (`v1`) : un changement qui casse l'ancien passe en `v2`, l'hôte gère les deux un
  temps.
- **Une page de test « hôte d'essai »** sur le hub (dev seulement) : un cadre + la liste des messages échangés,
  pour essayer un site en mode intégré sans le logiciel. Elle sert aussi au développement de MultiOutils.

### Appli « Mes sites » (téléphone)

- Elle passe le site en mode intégré et affiche **ses menus dans sa propre barre du bas** (une seule barre), avec
  le bouton rond pour revenir à l'accueil. À valider avec Noë sur maquette avant de coder.

### Essais

- Sites d'essai Python et Node, dans une page de test qui joue l'hôte (cadre + messages) ; tests du kit/commun.
- Captures ordinateur et téléphone pour Noë.

## H6. La recherche commune (pour « ciné dune » et Ctrl+K)

- Une adresse commune dans **les deux kits** (`kits/cas.json`, Python et Node) : `GET /api/commun/chercher?q=…` →
  `[{titre, sous_titre, adresse, image?}]` (10 au plus). Le site la remplit s'il sait chercher
  (`kit.recherche(fn)`), sinon elle renvoie une liste vide.
- L'interface commune ajoute **Ctrl+K** partout : une boîte de recherche qui appelle cette adresse. En mode intégré,
  Ctrl+K va à l'hôte (contrat H5), qui cherche dans tous les sites.

## H7. Les mêmes raccourcis partout

Dans `rendu.js` : **Ctrl+K** recherche, **Ctrl+,** Paramètres, **Échap** ferme la fenêtre ouverte. Écrits dans la
charte. En mode intégré, Ctrl+K et Ctrl+, vont à l'hôte.

## H8. Les mêmes mots, le même bas de barre

- Un **lexique** dans `charte/CHARTE.md` : les mots fixés (Paramètres, jamais Réglages ; Mise à jour ; Quoi de
  neuf ; Journal d'erreurs ; Mes données ; Aide ; Se déconnecter…) et l'icône de chacun.
- Le **bas de barre** (compte, Paramètres, Aide, Se déconnecter, dans cet ordre) décrit dans la charte et dessiné
  par l'interface commune ; le logiciel reprend le même dessin.
- Les Paramètres : mêmes sections, même ordre partout ; les réglages propres d'un site ou du logiciel dans **une
  section à son nom, toujours au même endroit**. Écrit dans la charte.
- `charte/VERIFICATION.md` : nouveaux points (lexique, bas de barre, ordre des Paramètres, raccourcis, mode
  intégré) et une partie « Logiciel » pour MultiOutils.

## H9. Les pages regroupées

**Elles existent déjà** (`/panel/nouveautes`, `/panel/erreurs`, mises à jour du panel) : il faut seulement y
ajouter le logiciel (données envoyées par son agent, § H1) et une entrée « Mises à jour » qui regroupe tout si
elle n'existe pas encore. Dans le hub, ouvertes telles quelles dans le logiciel (pas de deuxième version) :

- **Mises à jour** : le logiciel et tous les sites sur une liste (version, nouvelle version, Mettre à jour).
- **Quoi de neuf** : les nouveautés du logiciel et de tous les sites, de la plus récente à la plus ancienne.
- **Journal d'erreurs** : les erreurs du logiciel (par son agent) avec celles des sites.

Le logiciel ouvre ces pages du hub dans sa fenêtre (« le hub s'ouvre aussi dans MultiOutils »).

## Ordre conseillé

H5 (mode intégré, la pièce centrale) → H3 → H1/H2/H4 (agent Windows) → H6/H7 → H8 → H9. Captures pour Noë à
chaque étape, puis la partie MultiOutils.
