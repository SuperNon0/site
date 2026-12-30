# Page Programmes : trois pistes

30/12/2026. Noë n'aime pas la première version en images (CookLog, `claude/style-encre`, `2a757a0`), sans avoir dit pourquoi. Maquettes, pas du
code d'appli. **Choix de Noë le 30/12 : la piste 2, avec une petite animation, et « Tout voir » qui ouvre la piste 1.** Tout comparer : `comparaison.png` ; chaque piste existe en sombre et en clair.

## Ce qui ne va pas, à notre avis

- **Les images n'ont pas le style du reste.** Elles brillent, avec du volume, des reflets et des fonds de cinq couleurs. Le logo et les
  icônes sont plats, dans une seule teinte. En thème clair, ces fonds foncés font des taches.
- **Tout crie en même temps** : 13 images de même poids, serrées par cinq, avec un petit texte en dessous.
- **Le Turbo est rangé comme un programme**, alors que c'est un bouton qu'on tient au doigt.
- **La page d'un programme** montre une très grande image carrée aux coins coupés, et une carte à moitié vide.

## Les pistes

1. **Des cartes, une seule teinte.** La plus proche de l'actuelle : 4 par ligne, tout tient sans défiler.
2. **Un programme à la fois.** On tourne la molette pour changer, les réglages sont déjà là, donc plus de deuxième page. « Tout voir »
   ouvre la piste 1. Avec une température, elle se règle à côté de la durée.
3. **Sans cadres.** Les dessins posés sur le fond, rangés par usage. La plus épurée. Toucher un dessin ouvre la piste 2.

Dans les trois : le Turbo est un bouton en haut, rien ne démarre depuis une grille, et l'eau minimum de la vapeur reste écrite près de
« Démarrer ». `accueil-*.png` : la même idée pour l'accueil, trois grandes portes et la recette en cours (Cuisson et Balance restent à
gauche ; prévoir la recherche dans Recettes et les favoris en tête de cette page).

## Les dessins

`images/` : un SVG par programme (et le Turbo), en sombre et `-clair`. Formes pleines, sans dégradé ; la couleur choisie, une touche claire, et la
vraie couleur des aliments ; aucun vert. Source : `dessins.py` (tracés M, L, C, Z, lisibles par `tracer()` de `ui/Logo.kt`), `sortie.py` pour les
couleurs. Dans l'appli, les dessiner par le code comme le logo : ils suivent alors les 5 couleurs et les deux thèmes, sans fichier image.
