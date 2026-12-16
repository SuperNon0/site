# Ce que Noë fait, dans l'ordre (16/12/2026)

Rien n'a encore été fait de ton côté : on part de là. Une étape à la fois ; passe à la suivante quand celle-ci
marche.

## Étape 1. Le hub (ici)

1. Dans ce fil, dis **« fusionne »**.
2. Claude fusionne et met le hub à jour tout seul (version **1.18.0**). Rien d'autre à faire.

Pourquoi d'abord : les prompts suivants téléchargent le nouveau kit (1.1.0) sur le hub.

## Étape 2. Le site MultiOutils

Le code « MultiOutils rejoint le panel » est déjà écrit (branche `panel-passerelle`, version 0.7.0) mais il n'est
pas installé. Peu importe la mise à jour que tu as lancée avant : le script ci-dessous repart de ce qui est
installé, sans perdre de données.

1. Dans le projet MultiOutils, colle **`multioutils-site-barre-commune.md`**. Attends qu'il pousse (0.8.0).
2. Dans le LXC de MultiOutils, en root :
   `BRANCHE=panel-passerelle bash -c "$(curl -fsSL https://raw.githubusercontent.com/SuperNon0/MultiOutils/panel-passerelle/server/scripts/passer-au-panel.sh)"`
3. Dans le hub : **Sites → MultiOutils → Brancher l'agent**. Dossier `/opt/multioutils/server`, branche
   `panel-passerelle`. Colle la commande donnée dans le LXC de MultiOutils.
4. Dans le hub : **Sites → MultiOutils → chemins ouverts sans connexion** : remplace la ligne `/api` par trois
   lignes : `/api/health`, `/api/captures`, `/api/clips`.
5. Essaie : https://multioutils.super-nono.cc (galerie, clips, Paramètres, la nouvelle barre) ; sur le PC
   « Tester la connexion » puis copie un texte (il arrive dans Clips) ; sur l'iPhone un Raccourci.
6. Tout est bon : dis **« fusionne »** dans le projet MultiOutils. Puis dans le hub, **Sites → MultiOutils →
   Clé** : branche `main`, et colle la nouvelle commande dans le LXC.

## Étape 3. BotPanel

1. Dans le projet BotPanel, colle **`botpanel-barre-commune.md`**. Il ouvre une pull request avec une capture.
2. La capture te va : dis « fusionne » dans le projet BotPanel, puis **Mettre à jour** BotPanel depuis le hub.
3. Quelque chose cloche : dans le panel, BotPanel → **Revenir à la version précédente**, et dis-le dans le projet BotPanel.

## Étape 4. Ciné

Pareil avec **`cine-barre-commune.md`** dans le projet Ciné : capture, « fusionne », Mettre à jour depuis le hub
(« Revenir à la version précédente » si quelque chose cloche).

## Étape 5. Le logiciel MultiOutils (PC)

Quand le site MultiOutils marche : dans le projet MultiOutils, colle
**`passerelle/futur/multioutils-lanceur/partie-multioutils.md`** (le cahier du logiciel : il ouvre tous les
sites dans sa fenêtre, une seule barre). Il travaille sur une branche ; tu l'essaies sur ton PC avant « fusionne ».

## Après

Plus jamais de prompt pour la barre, le bas de barre ou le style : un changement sur le hub arrive seul sur tous
les sites.
