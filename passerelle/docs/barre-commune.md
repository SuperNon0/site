# La barre commune : comment un site ajoute ses pages

**En une phrase :** le site donne la liste de ses pages, le hub dessine toute la barre. Le site ne dessine
plus jamais de barre lui-même.

Décidé par Noë le 16/12/2026 (voir [`DECISIONS.md`](../DECISIONS.md)) : « chaque barre de navigation est posée
par le hub, et c'est chaque site qui dit ce qu'on met sur cette barre ». Le but : ne plus recoder chaque site
un par un, et que tout se ressemble, quel que soit celui qui a écrit le site.

## Ce que le hub dessine (le site n'y touche pas)

| Où | Quoi |
|---|---|
| Ordinateur, à gauche | le logo et le nom du site, en grand (dessinés par le hub ; un clic ouvre « Mes sites »), les pages, les groupes (ex. « Outils »), puis le **bas de barre** : la personne, Paramètres, Aide, Se déconnecter |
| Téléphone, en haut | le logo et le nom du site |
| Téléphone, en bas | la barre flottante : 4 pages + **Plus** (dans l'appli « Mes sites » du téléphone : Mes sites + 3 pages + Plus) |
| Téléphone, « Plus » | les autres pages, Paramètres, Apparence, les groupes, Aide, Se déconnecter |

C'est **le même dessin que le hub** (gabarit `hub/hub/templates/_base.html`). Le code qui le pose sur les sites
est `Commun.barre` dans `hub/hub/commun/v1/rendu.js`. Changer l'un, c'est changer l'autre : une modification
faite sur le hub arrive seule sur tous les sites (par l'agent, ou la copie de secours du kit).

**Paramètres, Aide et Se déconnecter sont toujours en bas** : le site ne déclare ni Paramètres ni Se déconnecter
(le kit refuse Paramètres). Aide : sans rien déclarer, le bouton ouvre l'aide commune (les touches, le « ? ») ;
un site qui a **sa propre page d'aide** la déclare (`kit.menu("Aide", "/aide", icone="help")`) et le bouton Aide
du bas l'ouvre (elle n'apparaît pas en double dans la liste).

**Chacun range sa barre du bas** (Noë, 24/12/2026) : Paramètres → « Ma barre du bas », dès que le site a plus de 4 pages.
`onglet=True` ne donne donc que la barre **de départ**. Le site n'a rien à faire ; il évite seulement de renommer la `page`
d'un menu, car c'est elle que le choix retient.

## Ce que le site fait : 3 choses

### 1. Déclarer ses pages, dans l'ordre

Python (Flask), juste après `kit = Kit(...)` :

```python
kit.menu("Accueil", "/", icone="home")
kit.menu("Films", "/films", icone="film", onglet=True)
kit.menu("Listes", "/listes", icone="list", onglet=True)
kit.menu("Statistiques", "/stats", icone="chart")
kit.menu("Import", "/import", icone="upload", groupe="Outils", admin=True)
kit.menu("Documentation", "https://exemple.fr/doc", icone="lib", groupe="Outils")
```

Node (Express), juste après `const kit = creerKit(app, {...})` :

```ts
kit.menu({ nom: "Accueil", adresse: "/", icone: "home" });
kit.menu({ nom: "Films", adresse: "/films", icone: "film", onglet: true });
kit.menu({ nom: "Import", adresse: "/import", icone: "upload", groupe: "Outils", admin: true });
```

| Champ | Obligatoire | Rôle |
|---|---|---|
| `nom` | oui | le mot affiché (40 signes au plus) ; les mêmes mots partout (charte 23) |
| `adresse` | oui | une page du site (`/films`), ou un lien externe en `https://…` (ouvert dans un nouvel onglet) |
| `icone` | non (`dot`) | un nom d'icône d'Encre : `home`, `film`, `tv`, `list`, `chart`, `bell`, `users`, `cal`, `wrench`, `upload`, `download`, `star`, `heart`, `chat`, `mail`, `lib`, `grid`, `layers`, `sparkle`… (liste complète : `hub/hub/static/encre/icones.svg`) |
| `groupe` | non | vide = la liste principale ; sinon un titre (ex. `Outils`) au-dessus d'un petit groupe |
| `onglet` | non | `True` = une des 4 pages du bas sur téléphone, au départ (la personne peut les changer). Sans aucun `onglet`, les 4 premières pages de la liste principale |
| `page` | non | le `data-page` de `<body>` qui allume ce menu. Par défaut, le premier morceau de l'adresse : `/` → `accueil`, `/films/12` → `films` |
| `admin` | non | `True` = montré aux admins seulement |
| `pastille` | non | une fonction qui rend un nombre, montré à côté du menu (ex. `pastille=lambda: nb_captures()` ; Node : `pastille: () => nbCaptures()`), relue à chaque chargement |

**Site à une seule page** (les pages sont des ancres, comme Ciné) : adresse `"/#bibliotheque"`. Le menu s'allume
quand l'adresse se termine par `#bibliotheque` (`page` vaut alors `bibliotheque`) ; ne pas mettre de `data-page`
sur `<body>` (c'est l'ancre qui dit la page).

Les pages arrivent dans le contrat (`/api/commun/contrat`, clé `menus`) : rien d'autre à brancher.

### 2. Écrire des pages sans barre

Chaque page du site garde **seulement** ce squelette (aucune `.side`, `.top`, `.tabbar` ou `.side-foot`) :

```html
<!doctype html>
<html lang="fr">
<head>
  <meta charset="utf-8">
  <title>Films · Ciné</title>
  <link rel="stylesheet" href="/commun/v1/commun.css">
  <script src="/commun/v1/commun.js"></script>
  <!-- le CSS et le JS propres au site, ensuite -->
</head>
<body data-page="films">
<div class="app">
  <div class="main">
    <main class="pages">
      <section class="page on">
        … le contenu de la page …
      </section>
    </main>
  </div>
</div>
</body>
</html>
```

- `<body data-page="…">` dit quelle page est ouverte (le menu s'allume). S'il manque, le hub prend le menu dont
  l'adresse ressemble le plus à celle de la page.
- `.app` et `.main` sont obligatoires : le hub pose le menu de gauche dans `.app`, la barre du haut dans `.main`,
  les onglets juste après `.app`.

Exemples complets : `site-essai/python/templates/_base.html` et la fonction `base()` de `site-essai/node/app.ts`.

### 3. (Facultatif) Ce qui change pendant qu'on est sur la page

Un nombre qui change sans recharger (ex. 3 messages en attente), dans le JavaScript du site :

```js
Commun.pastille("messages", 3);   // le « page » du menu ; 0 l'enlève
```

Un groupe de menus que le site remplit lui-même parce qu'il change (ex. « Mes listes » de Ciné) :

```js
Commun.groupe("Mes listes",
  [{ nom: "À voir", adresse: "/#liste/3", icone: "list", pastille: 12 }],
  { bouton: { attribut: "data-nouvelle-liste", titre: "Nouvelle liste" }, vide: "Aucune liste" });
```

Le petit bouton du titre reçoit l'attribut donné (`data-nouvelle-liste`) : le site garde son propre clic dessus.
Rappeler `Commun.groupe` avec la nouvelle liste quand elle change. Le groupe passe aussi dans « Plus » sur
téléphone.

## Ce qu'un site ne fait jamais

- Dessiner sa barre, son menu, ses onglets ou son bas de barre (même « juste un peu »).
- Redéfinir les classes de la barre (`.side`, `.side-it`, `.top`, `.tabbar`, `.tab`, `.side-foot`…) dans son CSS.
- Mettre Paramètres ou Se déconnecter dans ses pages déclarées.
- Ajouter une recherche Ctrl K (seulement sur le hub, choix de Noë du 15/12/2026).

## Comment ça marche (pour comprendre)

1. La page charge `commun.js` (l'interface commune, publiée par le hub).
2. Au chargement, `Commun.barre` dessine tout de suite **la dernière barre connue**, gardée sur l'appareil
   (`localStorage`, clé `cm-barre`) : rien ne clignote, rien n'attend le réseau.
3. Le contrat du site arrive : si les pages ont changé, la barre est redessinée ; elle est gardée pour la fois
   suivante. Puis `Commun.pied` remplit le bas de barre (la personne, Paramètres, Aide, Se déconnecter).
4. Mode intégré (logiciel MultiOutils, appli « Mes sites ») : la barre est cachée, l'appli reçoit les mêmes
   pages pour sa barre à elle (contrat « hôte » v1, `modules/commun/LISEZMOI.md`).
5. « Changer de page sans attendre » (fiche du site dans le hub → Paramètres, éteint au départ) : un clic garde la barre et ne
   remplace que le contenu. Rien à écrire dans le site ; les règles qui aident sont dans `modules/commun/LISEZMOI.md`.

**Un ancien site qui n'a encore déclaré aucune page** garde sa barre à lui ; seul le bas de barre est remplacé
par celui du hub (charte 23). Dès qu'il déclare ses pages (et retire sa barre), il a la barre commune.

## Vérifier

- Charte : [`charte/CHARTE.md`](../charte/CHARTE.md) §24 ; liste : [`charte/VERIFICATION.md`](../charte/VERIFICATION.md) G4.
- Kits : cas « barre commune » dans `kits/cas.json` (`python3 kits/tester.py python|node`).
