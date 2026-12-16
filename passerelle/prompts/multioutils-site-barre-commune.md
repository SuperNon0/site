# MultiOutils (site) : la barre vient du hub

À coller dans le projet **MultiOutils** (dépôt SuperNon0/MultiOutils), **après** « fusionne » de la Passerelle
(hub 1.18.0 en ligne). C'est la **dernière fois** qu'on touche à la barre de MultiOutils : ensuite, tout ce qui est
commun (barre, menus, bas de barre, style) arrive seul par le hub.

---

Bonjour Claude. Tu travailles sur le **site** de MultiOutils (dossier `server/`), sur la branche
**`panel-passerelle`** (celle de « MultiOutils rejoint le panel », version 0.7.0, pas encore fusionnée). Pousse sur
cette branche, ne fusionne pas toi-même. Réponds en français simple.

## Pourquoi

Décision de Noë (16/12/2026) : **chaque site donne seulement la liste de ses pages, et le hub dessine toute la
barre** (menu de gauche, barre du haut et onglets du téléphone, « Plus », bas de barre). Le même dessin partout,
quel que soit celui qui a écrit le site. Mode d'emploi complet, à lire en entier avant de coder :
`passerelle/docs/barre-commune.md` du dépôt SuperNon0/site (branche `main`).

## 1. Mets le kit à jour (1.1.1 ou plus)

```bash
cd server/src/passerelle-kit
for f in passerelle-kit.ts passerelle-auth.ts; do curl -fsSLO https://super-nono.cc/kit/node/$f; done
grep -n "VERSION_KIT" passerelle-kit.ts    # doit dire 1.1.1 ou plus
```

Sinon, les mêmes fichiers sont dans SuperNon0/site, `main` : `passerelle/kits/node/passerelle-kit.ts` et
`passerelle/hub/hub/static/kit/passerelle-auth.ts`. Ne modifie jamais les fichiers du kit.

Garde toujours `PASSERELLE_CLE` dans le `.env` : sans agent (pas branché, coupé, `site.json` illisible), le kit
1.1.1 s'en sert pour que le site reste ouvert.

## 2. Déclare les pages (dans `brancherKit`, `server/src/passerelle.ts`)

```ts
kit.menu({ nom: 'Galerie', adresse: '/', icone: 'grid', page: 'galerie', pastille: () => captureCount() });
kit.menu({ nom: 'Clips', adresse: '/clips', icone: 'layers' });
kit.menu({ nom: 'Déposer', adresse: '/clips/deposer', icone: 'upload', page: 'deposer' });
```

- `page` = la valeur de `data-page` que tes pages mettent déjà sur `<body>` (`PAGE_OF` dans `html.ts`) : garde les
  mêmes, sinon le menu ne s'allume pas.
- `pastille` remplace le nombre de captures qui était à côté de « Galerie » (déplace `captureCount()` là où le kit
  peut l'appeler).
- **Pas** de Paramètres ni de Se déconnecter : ils sont déjà en bas de la barre commune.

## 3. Retire la barre de MultiOutils (`server/src/html.ts`, fonction `layout`)

La page garde seulement ce squelette (garde `head(title)`, le contenu et `#mo-donnees`) :

```html
<body data-page="${page}">
<div class="app">
  <div class="main">
    <main class="pages">
      <section class="page on">
${content}
      </section>
    </main>
  </div>
</div>
<div id="mo-donnees" hidden …></div>
</body>
```

À enlever : `<aside class="side">` (logo, version, bouton Rechercher, « MultiOutils », liens), `<header class="top">`,
`<nav class="tabbar">` et `<template id="encre-plus">`, et les fonctions `sideIt` et `tab` devenues inutiles.
Ce qui était dans « Plus » existe déjà ailleurs : Jetons et Mise à jour dans Paramètres, Apparence et « Sur
l'écran d'accueil » dans « Plus » et Paramètres (dessinés par le hub).

**Pas de recherche Ctrl K à MultiOutils** (choix de Noë du 15/12 : pas de recherche dans les sites). Retire
`Encre.recherche.raccourcis` / `Encre.recherche.chercher` du site s'il y en a. Les champs de recherche **dans** les
pages (galerie, clips) restent.

Retire aussi de `public/` le CSS qui visait l'ancienne barre (`.side`, `.side-it`, `.tabbar`, `.top`…, s'il en reste).

## 4. Version, vérification

- `server/nouveautes.json` : entrée **0.8.0** en tête (« La barre vient de la Passerelle ») ; `package.json` et la
  `VERSION` du service worker suivent.
- Lance le site en local (`PASSERELLE_DEV_EMAIL=moi@exemple.fr`) et vérifie : `/api/commun/contrat` contient
  `menus` (3 pages, la pastille de la galerie) ; la galerie, les clips, Déposer, Paramètres s'ouvrent ; sur
  ordinateur la barre de gauche montre Galerie, Clips, Déposer puis en bas Paramètres, Aide, Se déconnecter ; sur
  téléphone (390 px) trois onglets + « Plus ».
- Le logiciel PC et les Raccourcis iPhone ne changent pas : `/api/health`, `/api/captures`, `/api/clips` répondent
  pareil.
- Mets à jour `CLAUDE.md` du dépôt : « la barre est dessinée par le hub ; le site déclare ses pages avec
  `kit.menu` (voir passerelle/docs/barre-commune.md) ; ne jamais redessiner de barre ».
- Pousse sur `panel-passerelle` et dis à Noë en deux phrases ce qui a changé, avec une capture ordinateur.
