# Le style de Noë pour l'appli Monsieur cuisine

Demandé par Noë le 29/12/2026 : l'appli du robot (dépôt `SuperNon0/CookLog`, Android 8.1, Kotlin) prend le même style que ses
sites, « Encre ». Elle ne peut pas utiliser les kits des sites (code web) : ici, le style est **refait pour Android, dans
le vrai code de l'appli**, prêt à poser. Le reste du dossier explique comment continuer dans le même esprit.

| Quoi | Où |
|---|---|
| Le changement complet | `appliquer.sh` pose `polices/` et le bon correctif : `style-encre-recettes-guidees.patch` (branche des recettes guidées, commit `b51c1fa`) ou `style-encre.patch` (`main`, `99b4ebc`) |
| Le logo, fixe et animé | `logo/` ; dans l'appli : `ui/Logo.kt` |
| Idées pour alléger les écrans, sans rien enlever | [`EPURER.md`](EPURER.md) |
| À quoi ça ressemble | `captures/` (1 sombre, 2 clair, 3 autres écrans et couleur rose, 4 le logo qui se dessine, 5 les recettes guidées) |

**Vérifié** le 29/12 sur CookLog, `main` (`99b4ebc`) et la branche des recettes guidées (`b51c1fa`, minuteur et
multiplicateur compris) : l'appli se compile, ses tests passent (cœur, appli, éditeur),
et les captures viennent de l'appli elle-même. **Pas vérifié : le vrai robot** (fluidité des animations, lisibilité de loin).

## 1. Le poser

```bash
git clone --depth 1 -b claude/project-thread-hqjps2 https://github.com/SuperNon0/site /tmp/site   # main une fois la demande fusionnée
cd <dépôt CookLog>                                       # propre, sur une branche à part
bash /tmp/site/passerelle/style-android/appliquer.sh     # s'arrête sans rien changer si ça ne passe pas
./gradlew :core:test :app:testDebugUnitTest              # images dans app/build/captures
```

**Style posé avant le 29/12 à 22 h ?** Deux défauts corrigés depuis : `Anim.compter` faisait planter l'écran, et `LogoView` continuait à
tourner une fois retiré ou caché. `git apply …/style-android/correctif-logo.patch` corrige le second et ajoute les tests
(`AnimTest`) ; pour le premier, `t.tag` à la place de `setTag(TOUR, …)`.

Le script ne committe rien. Ensuite : la version (`versionCode`, `versionName`) et l'essai sur le robot, comme d'habitude.

## 2. Si l'appli a changé depuis

`git apply --3way` (puis copier `polices/` dans `app/src/main/assets/fonts/`) règle la plupart des cas. Sinon, l'ordre qui marche, chaque étape se compilant seule :

1. `polices/` et `ui/Ui.kt` : presque tout vient de là (couleurs, polices, boutons, cartes, puces). Dans les fichiers qui
   s'en servaient : `Ui.LIGHT` et `Ui.THIN` deviennent `Ui.CHIFFRE` (un nombre) ou `Ui.REGULAR` (du texte) ;
   `Ui.BRAND_*` disparaît avec Poppins.
2. `ui/Anim.kt`, `ui/Logo.kt`, `ui/SplashView.kt`, `res/drawable/ic_launcher.xml`.
3. Les formes dans les écrans : `Ui.round(Ui.SURFACE, 24f)` devient `Ui.carte()`, une fenêtre `Ui.feuille()`.
4. Le choix de la couleur : `Prefs.accent`, `MainActivity` (avant `Ui.apply`), `SettingsScreen`, les 6 mots dans `assets/lang/`.
5. L'éditeur de recettes sur téléphone : `editeur/…/Styles.kt` et `index.html`.

## 3. Les règles du style (choix de Noë, à garder partout)

**Couleurs.** Toujours par `Ui.XXX`, jamais écrites en dur dans un écran.

| Rôle | `Ui.` | Sombre | Clair |
|---|---|---|---|
| Fond | `BG` | `#0B0F17` bleu nuit | `#F5F3EE` crème |
| Barre de gauche | `RAIL` | `#0F1520` | `#FFFFFF` |
| Carte | `SURFACE` | `#141B28` | `#FFFFFF` |
| Bouton simple, puce | `SURFACE2` | `#1E2737` | `#EBE7DE` |
| Bord d'une carte, bord d'un bouton | `LINE`, `STROKE` | `#1E2737`, `#2B3549` | `#E7E2D7`, `#D5CFC1` |
| Texte, secondaire, discret | `TEXT`, `TEXT2`, `TEXT3` | `#E7EBF3`, `#AAB3C5`, `#8A94AA` | `#1B1D22`, `#454A55`, `#666B77` |
| **La couleur choisie** (lavande au départ) | `ACCENT`, `ON_ACCENT` | `#A99BFF`, `#120D2E` | `#5A48D0`, blanc |
| Réussi, froid, vitesse, balance | `OK`, `COOL` | `#63B3ED` bleu ciel | `#1B6AA8` |
| Chaleur (60 à 99 °C) | `HEAT` | `#F0A64A` ambre | `#995400` |
| Attention | `WARN` | `#EFB36B` | `#94560A` |
| 100 °C et plus, arrêt, erreur | `DANGER` | `#EF7D6B` corail | `#BF3F2C` |

- **Aucun vert, nulle part** : « réussi » est bleu ciel. (Les aliments gardent leur vraie couleur dans le verre doseur.)
- Une seule couleur d'accent, pour ce qui compte : bouton principal, menu ouvert, choix en cours. 5 au choix (lavande, or,
  ambre, corail, rose), dans Réglages → Affichage. **La chaleur ne suit jamais ce choix** : chaud reste ambre puis corail.
- Fond teinté = 14 % de la couleur sur la carte (`ACCENT_SOFT`, `OK_SOFT`…). Pas d'effet verre, pas de flou.

**Polices** (dans `polices/`, licence OFL).
- **DM Serif Display** (`Ui.title`, `Ui.SERIF`) : titres. **`Ui.CHIFFRE`** : la même, avec des chiffres de même largeur, pour les
  grands nombres ; un compte à rebours ne tremble pas.
- **Archivo** (`REGULAR`, `MEDIUM`, `BOLD`) : tout le texte et les boutons.
- **DM Mono** (`Ui.label`) : petits libellés en capitales.

**Formes.** Carte 16 (`R_CARTE`) avec un trait fin ; bouton et champ 12 (`R_BOUTON`), plus de bouton en pilule ; fenêtre 22
(`R_FEUILLE`) ; puces en pilule ; retour et croix ronds. Boutons de 44 de haut au moins, plus grands pour cuisiner.

**Icônes** au trait (`ui/Icon.kt`, trait de 1,9) : jamais d'emoji, jamais d'image toute faite. Une icône qui manque se dessine
pareil ; les 77 des sites sont dans `../hub/hub/static/encre/icones.svg`.

**Textes et pages.** Français simple et court. Un écran = un titre, un état court, un bouton principal au plus. Les
explications vont dans une **bulle « ? »**, pas en texte sur la page : l'appli en affiche encore plusieurs dans Réglages
et Programmes, **à déplacer** (une consigne de sécurité, elle, reste visible). Mêmes mots que les sites : Paramètres,
Apparence, Mise à jour, Quoi de neuf, Mes données, Journal d'erreurs, Aide.

## 4. Les animations (`ui/Anim.kt`)

Les ressorts et les durées des sites (`../docs/animations.md`), refaits pour Android. Déjà branché : bouton qui s'enfonce,
passage d'un écran à l'autre, fenêtres et messages, cartes de l'accueil une à une, ouverture de l'appli. À brancher :

| Quand | Appel |
|---|---|
| Pesée bonne, favori | `Anim.gonfler(icone)` |
| Refus, couvercle ouvert | `Anim.secouer(vue)` |
| Fin de cuisson | `Anim.sonner(icone)` |
| Statistique, nombre de recettes | `Anim.compter(texte, 1872)` |
| Liste qui arrive | `Anim.cascade(liste)`, une fois à l'arrivée, jamais quand la page se met à jour seule |

- On n'anime que la position, la taille et l'opacité (le robot est lent). Rien ne bouge sans fin, sauf une attente.
- **Une animation ne retarde jamais une commande du robot** (arrêt, pause). Un poids ou une température en direct s'affiche
  tout de suite, sans compter.
- Une animation qui manque : la demander au projet Hub, avec le nom de l'écran et ce qu'elle doit montrer.

## 5. Le logo

Comme tous les logos de Noë : un carré de la couleur choisie, un symbole foncé (la cocotte), **une seule touche claire** (la
moustache de Monsieur).

- **Attente** : le logo se dessine, la vapeur monte, il s'efface et recommence (3,6 s, en boucle).
  ```kotlin
  val attente = LogoView(c, boucle = true)                     // seul au milieu d'une page qui charge
  box.addView(attente, Ui.flp(Ui.u(96), Ui.u(96), Gravity.CENTER))
  attente.attendre(false)                                      // fini : le logo reste, immobile
  ```
  Bons endroits : synchronisation des recettes, téléchargement d'une mise à jour, connexion à la base. Il s'arrête seul
  quand il n'est plus à l'écran. **Pas pendant une cuisson** : le temps restant compte plus.
- `LogoView(c)` : fixe. `LogoDessin` : pour le dessiner soi-même (l'écran d'ouverture s'en sert).
- Fichiers : `logo.svg`, une version par couleur, `logo-plein.svg` (sans coins, pour une icône découpée par le téléphone),
  `logo-anime.svg` (page web), `logo-anime.gif`, PNG de 48 à 512. Les tracés viennent de `outils/geo.py`.

## 6. Ce qui n'est pas fait

- **L'allumage du robot** (logo de démarrage, `personnalisation/marque/`) garde la cocotte orange (Poppins est rangée à côté de lui). Il s'écrit dans le système :
  seulement si Noë le demande.
- **L'anneau lumineux de la molette** passe au vert quand le robot attend quelqu'un. C'est une lampe rouge, verte et
  blanche, sans bleu : à montrer à Noë avant d'y toucher.
- L'éditeur sur téléphone a les couleurs et les polices, mais toujours en lavande, et pas encore le logo.
- La couleur choisie sur les sites n'arrive pas seule sur le robot.
