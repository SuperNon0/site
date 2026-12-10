# BotPanel : la barre du bas flottante, comme sur tous les sites

À coller dans le projet BotPanel (dépôt SuperNon0/botpanel). Petite correction : travaille sur une branche
`barre-du-bas` partie de `main`, ouvre une pull request en brouillon, ne fusionne pas toi-même.

## Le problème

Sur téléphone, la Passerelle donne à tous les sites la même barre du bas (thème Encre 1.6, servi par
`/commun/v1/commun.css`) : une barre **flottante**, détachée des bords, aux coins arrondis, un peu
transparente avec un flou derrière, et une pastille lavande derrière l'onglet actif.

BotPanel la remplace par sa propre barre, collée au bas de l'écran : dans `app/web/static/css/botpanel.css`,
le bloc `@media (max-width: 999px) { .tabbar { … } }` (commentaire « Barre d'onglets (téléphone, tablette) :
collée au bas de l'écran… Surcharge du kit encre »).

## À faire

1. Dans `app/web/static/css/botpanel.css`, **retire toute la surcharge de `.tabbar` et `.tab`** de ce bloc :
   `left`, `right`, `bottom`, `width`, `transform`, `height`, `padding`, `border`, `border-radius`,
   `box-shadow`, `background`, `justify-content`, `max-width`, et la règle
   `body.overlay-ouvert .tabbar, body.mode-sel .tabbar`. La barre vient alors telle quelle de l'interface
   commune, comme sur le hub.
2. Garde seulement l'espace en bas des pages, pour que la fin d'une page ne reste pas cachée sous la barre :
   `.pages { padding-bottom: calc(var(--tab-h) + 28px + env(safe-area-inset-bottom, 0px)); }` (dans le même
   `@media`).
3. Ne remets aucun flou ni aucune couleur maison sur la barre : c'est la seule chose floue de la charte, et elle
   est réglée une fois pour tous les sites.
4. Monte la version : `nouveautes.json` (2.0.2, une ligne simple : « La barre du bas sur téléphone est la même
   que sur tous les sites : flottante, un peu transparente »), `VERSION` si le dépôt en a un, et le
   `?v=` de `botpanel.css` dans `_tete.html` pour que le téléphone prenne le nouveau fichier.
5. Vérifie sur un écran de téléphone (390 px de large), en sombre et en clair : la barre flotte au-dessus du bas,
   le contenu passe derrière en flou, la dernière ligne d'une page reste visible. Mets une capture dans la pull
   request.

## Pour Noë, après

1. Mettre le hub à jour (version 1.8.3 ou plus).
2. Regarder la capture de la pull request. Si elle te plaît, dire « fusionne » dans le projet BotPanel.
3. Dans la Passerelle, Sites → BotPanel → « Mettre à jour », puis recharger la page sur le téléphone.
