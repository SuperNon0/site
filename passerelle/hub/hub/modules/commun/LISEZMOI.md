# Module « Interface commune » (panel, étape 3)

Le hub publie **l'interface commune** sous `/commun/v1/` : le thème Encre, le dessin de la page
Paramètres, le lanceur « Mes sites », les bandeaux et les icônes. L'agent de chaque site en garde une
copie (`/var/lib/passerelle-agent/commun/v1/`), et le kit du site la sert depuis **sa propre adresse** :
le site marche donc aussi quand le hub est en panne, et dans l'appli iPhone.

## Ce qui est publié

| Fichier | Fait de | Pour |
|---|---|---|
| `commun.css` | `static/encre/polices.css` + `encre.css` + `commun/v1/anim.css` + `rendu.css` | la 1re ligne d'en-tête d'un site |
| `commun.js` | `commun/v1/tete.js` + `integre.js` + `static/encre/encre.js` + `anim.js` + `gestes.js` + `rendu.js` + `naviguer.js` + `horsligne.js` + `pages.js` + `demarrage.js` | la 2e ligne |
| `integre.js` | le début du mode intégré seul (avant l'affichage) | le hub, dans `_head.html` |
| `anim.js`, `anim.css`, `gestes.js` | les animations communes et ce qui bouge tout seul ([`docs/animations.md`](../../../../docs/animations.md)) | le hub et « Mes sites » |
| `naviguer.js` | le moteur « changer de page sans recharger » (`Commun.navigation`) | le hub, qui y ajoute ses réglages (`static/naviguer.js`) |
| `rendu.js`, `rendu.css` | le dessin commun seul | le hub (qui a déjà Encre) : fiche → Paramètres, lanceur |
| `icones.svg`, `polices/*`, `sw.js`, `marque.json` | Encre, service worker, logo de la Passerelle | |
| `manifeste.json` | empreinte SHA-256 de chaque fichier + empreinte globale | l'agent vérifie chaque fichier avant de le garder |

Une page de site n'a que deux lignes dans son `<head>` :

```html
<link rel="stylesheet" href="/commun/v1/commun.css">
<script src="/commun/v1/commun.js"></script>
```

et sa page Paramètres un seul élément : `<div data-commun-parametres></div>`. Le logo
(`<a class="brand" data-commun-marque></a>`) ouvre « Mes sites ».

## Comment un changement arrive sur les sites

1. On change une source (par ex. une couleur dans `encre.css`) : l'empreinte de `manifeste.json` change.
2. `site.json` de chaque site porte cette empreinte (`commun.versions`) : l'agent le voit au battement
   suivant (5 s), télécharge **seulement les fichiers changés**, vérifie leur SHA-256, puis bascule d'un coup.
3. La page ouverte sur le site relit `/commun/v1/manifeste.json` toutes les 15 s : elle se recharge toute
   seule si rien n'est en cours, sinon elle affiche « Recharger ».

Vitesse (24/12/2026, kit 1.3.0) : chaque fichier est demandé avec son empreinte (`?v=…`) et gardé par le navigateur tant qu'elle
est la bonne ; le hub pose celle de chaque police dans `commun.css` et `commun.js`, le kit celle de l'interface dans les pages.
Une page qui porte une empreinte est toujours redemandée : jamais de vieux style. Détails : `kits/LISEZMOI.md`.

## Connexion expirée

`Commun.connexion` (`rendu.js`) : un seul bandeau, le même partout, « Ta connexion a expiré » et « Se reconnecter ». La
veille le vérifie chaque minute et au retour sur la page, `Commun.api` quand un appel échoue. Un site l'appelle quand un de
ses propres appels échoue : `Commun.connexion.verifier()` (rend `{ expiree }`). Jamais affiché hors ligne, ni à quelqu'un
qui n'était pas connecté (page ouverte à tous). Un site qui a déjà son message évite le double : `preventDefault()` sur
l'événement `commun:connexion-expiree` du document ; le mieux est qu'il retire le sien.

## Sites à la sécurité stricte (CSP)

Un site peut interdire tout style écrit dans le HTML et tout appel vers une autre adresse (Multi Outils :
`default-src 'self'`). C'est à l'interface commune de s'y plier, jamais au site d'ouvrir sa sécurité :
- jamais `style="…"`, `onclick="…"`, `<style>` ni `<script>` dans le HTML dessiné par les fichiers communs. Une classe
  (`.cm-…`), ou `element.style.width = …` posé par le script (permis). Contrôlé par `test_commun.py` ;
- un appel direct au hub peut être refusé : il faut toujours une solution de repli. Le logo de la barre vient du hub ;
  refusé, c'est `/icone-192.png`, l'icône du site dessinée par le hub et servie par le site lui-même.

## La barre commune (charte 24)

`rendu.js` : `Commun.barre(k)` dessine **toute** la barre d'un site à partir de `k.menus` (pages déclarées par
`kit.menu`) : `.side` (logo, nom du site `.cm-site`, pages, groupes `.side-lbl` + `.side-listes`, bas de barre
`[data-commun-pied]`), `.top`, `.tabbar` (4 pages + « Plus » ; dans l'appli « Mes sites » : Mes sites + 3 pages + « Plus », gabarit `template#commun-plus`). Le MÊME dessin
que `templates/_base.html` du hub : changer l'un, c'est changer l'autre. `demarrage.js` dessine d'abord la
dernière barre gardée (`localStorage` `cm-barre`, rien ne clignote), puis celle du contrat si elle a changé, puis
`Commun.pied`. `Commun.pastille(page, n)` pose un nombre sur un menu ; `Commun.groupe(nom, menus, options)` ajoute un groupe rempli par la page (ex. « Mes listes »). Site sans `menus` : sa barre reste, seul le
bas de barre est remplacé (`Commun.pied`). Mode d'emploi : `docs/barre-commune.md`.

## Changer de page sans attendre, sur les sites (`pages.js`, 28/12/2026)

Choix de Noë : « comme dans une appli ». La barre reste, seul le contenu change ; une page ne demande plus que son HTML et ses
propres appels (mesuré sur les sites d'essai : 3 demandes au lieu de 16). **Un seul moteur** pour le hub et les sites :
`naviguer.js` (historique, défilement, demande d'avance au survol) ; `pages.js` y ajoute ce qu'il faut pour un site dont le
hub ne connaît pas les scripts.

**Réglé site par site**, éteint au départ : fiche du site → Paramètres (`PUT /api/panel/sites/<id>/pages`). Le réglage part dans
`site.json` (`modules.apparence.options.pages_sans_attendre`), le kit le donne dans le contrat (kits 1.4.0 et suivants, rien à
changer chez le site), l'appareil le garde (`localStorage` `cm-pages`). Il agit à la page suivante. Éteint : `pages.js` ne
touche à rien.

**Comment** : ce que les scripts du site avaient posé hors du contenu est enlevé (écoutes sur `window`, `document` et la barre,
minuteries, observateurs, `EventSource`, `WebSocket`, réponses encore attendues), le contenu est remplacé, puis les scripts du
site sont **relancés dans l'ordre d'un vrai chargement**, avec leurs `DOMContentLoaded` et `load`. Le site n'a rien à écrire.
Tout `commun.js` est dans une fonction qui garde les vraies minuteries (`_portee_debut`) : ce qu'on arrête en partant est au
site, jamais à la barre commune. Dans ces fichiers, écrire `setTimeout(…)`, jamais `window.setTimeout(…)`.

**Chargement normal** au moindre doute ; `Commun.pages.raison` (console du navigateur) dit pourquoi :

| Ce qui l'empêche | Remède dans le site, si on veut |
|---|---|
| `const`, `let` ou `class` tout en haut d'un script (il ne peut pas partir deux fois) | l'entourer de `(() => { … })();` |
| script `type="module"`, avec `nonce`, `document.write`, ou venu d'un autre site | aucun : la page se recharge |
| `commun.js` chargé avec `defer`, ou après un script du site | le mettre en premier dans l'en-tête |
| page sans `.app` directement dans `<body>`, attributs de `<html>` qui changent, balise `base` ou `refresh` | même structure sur chaque page |
| la page demande « Quitter ? », une saisie n'est pas enregistrée, un fichier, `/api/…` | normal |
| la personne, la version de l'interface commune ont changé | normal |

**Garde-fou** : une erreur JavaScript, une promesse rejetée ou un refus de sécurité (CSP) dans les 4 secondes : la page se
recharge normalement et ne passe plus par ici jusqu'à la prochaine version du site ou de l'interface commune. Après 4 pages qui
plantent, ou 3 refus à la suite, tout le site revient au chargement normal sur cet appareil.

Deux attributs pour un site : `data-recharger` sur un lien = toujours un vrai chargement ; `data-sans-avance` = pas de demande
d'avance au survol (un lien qui a un effet quand on l'ouvre ; déjà fait seul pour un menu qui porte un nombre).
Essais : `tests/navigateur/pages.cjs` (un petit site difficile, dans un vrai navigateur), lancé par `test_pages.py`.

## Ouvrir sans réseau, sur les sites (`horsligne.js` et `sw.js`, 29/12/2026)

Le site s'ouvre à froid sans réseau, avec sa dernière page d'accueil (`/`) et les fichiers dont elle se sert. **Réglé site par
site**, éteint au départ : fiche du site → Paramètres (`PUT /api/panel/sites/<id>/hors-ligne`), option `hors_ligne` du module
`apparence`, comme « Changer de page sans attendre ». Rien à changer dans les sites ni dans les kits.

**Comment** : allumé, la page enregistre le service worker sous `/sw.js?hors-ligne=1` ; éteint, sous `/sw.js`, et il fait
exactement ce qu'il faisait avant. La copie est dans un cache à part, `hors-ligne-v1`. Le réseau passe toujours en premier ; la
copie ne sert que s'il manque, ou s'il n'a rien répondu en 8 secondes. Un site en panne (502, maintenance) montre sa panne.

- **Sur une copie** : bandeau « Pas de réseau. Page gardée à 14:05 » ; `Commun.horsLigne.copie` vaut l'heure de la copie (0 sur la
  vraie page). Au retour du réseau, la page se recharge, sauf si quelque chose est en cours (saisie, fenêtre ouverte,
  `Commun.occupe` au-dessus de 0) : elle propose alors « Recharger ». Un site qui envoie ce qu'il avait gardé met
  `Commun.occupe` à 1 le temps de l'envoi.
- **Les autres pages** ramènent à l'accueil gardé.
- **La copie s'efface** : « Se déconnecter » (ici) ; déconnexion sur le hub ou un autre site (cookie `cm-sortie` du domaine, lu avant
  d'afficher la copie) ; autre compte dans le contrat ; accueil qui renvoie vers la connexion, 401 ou 403 ; réglage éteint.

**Limites**, à savoir avant d'allumer :

- les données que l'accueil va chercher lui-même (`fetch` vers `/api/…`) ne sont pas gardées : seulement ce qui est écrit dans la page ;
- un accueil qui renvoie toujours vers une autre adresse (`/` → `/tableau`) n'est jamais gardé ;
- sur iPhone, chaque appli installée a ses propres cookies : une déconnexion faite dans une autre appli n'est connue ici qu'au
  prochain passage avec du réseau.

Essais : `tests/navigateur/horsligne.cjs` (vrai navigateur, serveur vraiment arrêté), lancé par `test_pages.py`.

## Mode intégré (contrat « hôte » v1)

Le site est affiché **dans** une appli, « l'hôte » : le logiciel MultiOutils (vue Electron) ou l'appli « Mes
sites » du téléphone (cadre). Alors le site **cache sa barre** (menu de gauche `.side`, barre du haut `.top`, barre
du bas `.tabbar`) et **donne ses menus à l'hôte**, qui les dessine dans sa barre : une seule barre. Tous les sites
l'ont d'un coup (`integre.js`, `rendu.js`, `rendu.css`), sans rien changer dans les sites. Sans hôte, rien ne change.
Pour essayer : la page **Hôte d'essai** du hub (`/hote-essai`, module `hote`).

**Avant l'affichage** (`integre.js`, sinon la barre apparaît puis disparaît) : `html.integre` et
`html[data-hote]` sont posés si `window.passerelleHote` existe (logiciel : posé par le `preload`), ou si la page est
dans un cadre et que l'adresse porte `?passerelle_integre=<hote>` (gardé dans `sessionStorage` pour les pages
suivantes, retiré de l'adresse).

**Transport**

- logiciel : le `preload` expose `window.passerelleHote = { nom: "multioutils", envoyer(message) }` ; l'hôte
  envoie au site un `MessageEvent` sur `window` (`window.postMessage(m, "*")` depuis le preload, ou
  `dispatchEvent(new MessageEvent("message", { data: m }))`). Un message venant d'un cadre **dans** le site est
  ignoré.
- cadre : `parent.postMessage(message, origineDeLHote)` (jamais `*`) ; l'hôte répond par
  `cadre.contentWindow.postMessage`. Accepté seulement du domaine (même nom, ou domaine parent du site).

**Messages** : des objets `{ passerelle: "<type>", ... }`. Le site ajoute `v: 1` à chacun.

| Sens | Message | Effet |
|---|---|---|
| hôte → site | `{passerelle: "integre", hote: "multioutils"}` | passe en mode intégré (si ce n'était pas déjà fait) et renvoie ses menus |
| hôte → site | `{passerelle: "aller", adresse: "/bibliotheque"}` | ouvre cette page **du même site** (chemin qui commence par `/`, jamais `//`, `\`, `javascript:` ni adresse complète) |
| hôte → site | `{passerelle: "retour"}` | page précédente |
| hôte → site | `{passerelle: "chercher", texte: "dune"}` | ouvre la recherche du site sur ce texte (du texte, jamais du HTML ; 200 signes au plus) |
| site → hôte | `{passerelle: "affiche"}` | tout de suite au chargement de la page (avant le contrat et « load ») : l'appli « Mes sites » retire son écran de lancement et renvoie « telephone » à l'adresse qui a parlé |
| site → hôte | `{passerelle: "pret", site: {nom, version}}` | le site est chargé (le hub tout de suite, un site déjà ouvert sur cet appareil aussi, avec son dernier nom, et il le redit si sa version a changé ; la première fois, après son contrat, 2 s au plus) |
| site → hôte | `{passerelle: "menus", menus: [{nom, icone, adresse, groupe?}], actif, parametres}` | au chargement et à chaque changement de page (seulement s'ils ont changé) |
| site → hôte | `{passerelle: "titre", titre: "Bibliothèque"}` | le titre de la page (`.page-t`, sinon `<title>`) |
| site → hôte | `{passerelle: "touche", touche: "ctrl+k" \| "ctrl+,"}` | en mode intégré, ces raccourcis vont à l'hôte : une seule recherche, un seul Paramètres |
| hôte → site | `{passerelle: "telephone"}` | appli « Mes sites » (16/12/2026) : le site **garde** sa barre et y ajoute l'onglet « Mes sites » et, dans « Plus », Page précédente, Recharger, Ouvrir dans le navigateur, Fermer ce site (`C.telephone` dans `rendu.js`) |
| site → hôte | `{passerelle: "telephone-ok"}` | réponse : sans elle (page de connexion, site sans interface commune), l'appli remet sa languette (bord de l'écran : Page précédente, Mes sites, Plus) |
| site → hôte | `{passerelle: "accueil" \| "recharger" \| "navigateur" \| "fermer"}` | les boutons ajoutés à la barre ; l'appli ne croit que ses propres cadres |

**Les menus sont lus** dans la barre que le site dessine déjà avec les classes d'Encre : liens `.side-it` du menu
de gauche (dans l'ordre ; un titre `.side-lbl` ouvre un `groupe`), puis `.tab` de la barre du bas, puis la feuille
« Plus » (`groupe: "Plus"`). `nom` = `.nom` ou le texte du lien ; `icone` = le nom du symbole du sprite commun
(`#i-home` → `home`) ; `adresse` = chemin du site (les liens vers ailleurs et « Se déconnecter » sont laissés de
côté). La page **Paramètres** n'est pas dans `menus` : elle est dans `parametres` (l'hôte a son bouton en bas de
sa barre). `actif` = le lien allumé par Encre (`.on` / `aria-current`), sinon l'adresse la plus proche.

Un changement qui casse ce contrat passe en v2 (`v: 2`) ; l'hôte gère les deux un temps.

## Versions

Un changement qui casserait les sites devient une **v2** (`commun/v2/` + une entrée dans `VERSIONS`).
La v1 reste servie telle quelle : les sites passent à la v2 un par un.

## Aussi ici

- `/api/lanceur` : la liste « Mes sites » pour le hub (même filtre que l'accueil).
- `/api/site/v1/mes-sites`, `/api/site/v1/apparence` : relais des sites (jeton du site + personne vérifiée
  par le kit dans `X-Passerelle-Pour` / `X-Passerelle-Groupes`). Ouverts dans Authentik, protégés par le jeton.
  `apparence` porte aussi `barre` : « Ma barre du bas » de ce site pour cette personne (module `barre`).
- `Commun.choixBarre` (choisir les 4 pages), `Commun.tirer` (tirer pour actualiser, seulement dans une appli installée ou
  « Mes sites »), `Commun.notes` et `Commun.lireAvant` (lire ce qui arrive avant d'installer). (24/12/2026)
- `/api/panel/sites/<id>/commun/contrat|reglages|erreurs|nouveautes` : la fiche d'un site parle à son kit
  (adresse locale + jeton). Le hub ne garde aucune copie des réglages d'un site.

Commun : non (le hub seul publie ; les sites reçoivent la copie).
