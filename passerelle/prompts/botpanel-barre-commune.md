# BotPanel : la barre vient du hub

À coller dans le projet **BotPanel** (dépôt SuperNon0/botpanel), **après** « fusionne » de la Passerelle (hub
1.18.0 en ligne). C'est la **dernière fois** qu'on touche à la barre de BotPanel : ensuite, tout ce qui est commun
(barre, menus, bas de barre, style) arrive seul par le hub.

---

Bonjour Claude. Tu travailles sur **BotPanel**. Travaille sur une nouvelle branche **`barre-commune`** partie de
`main`, ouvre une pull request en brouillon, ne fusionne pas toi-même. Réponds en français simple.

## Pourquoi

Décision de Noë (16/12/2026) : **chaque site donne seulement la liste de ses pages, et le hub dessine toute la
barre** (menu de gauche, barre du haut et onglets du téléphone, « Plus », bas de barre). Le même dessin partout,
quel que soit celui qui a écrit le site. Mode d'emploi complet, à lire en entier avant de coder :
`passerelle/docs/barre-commune.md` du dépôt SuperNon0/site (branche `main`).

## 1. Mets le kit à jour (1.1.1 ou plus)

Remplace `app/passerelle_kit/passerelle_kit.py` et `app/passerelle_kit/passerelle_auth.py` par ceux du hub :

```bash
cd app/passerelle_kit
for f in passerelle_kit.py passerelle_auth.py; do curl -fsSLO https://super-nono.cc/kit/python/$f; done
grep -n "VERSION_KIT" passerelle_kit.py    # doit dire 1.1.1 ou plus
```

Sinon : dépôt SuperNon0/site, `main`, `passerelle/kits/python/passerelle_kit.py` et
`passerelle/hub/hub/static/kit/passerelle_auth.py`. Ne modifie jamais les fichiers du kit.

Garde toujours `PASSERELLE_CLE` dans le `.env` : sans agent (pas branché, coupé, `site.json` illisible), le kit
1.1.1 s'en sert pour que le site reste ouvert.

## 2. Déclare les pages (dans `app/kit.py`, après `kit = Kit(...)`)

Les mêmes pages que `pages_nav` de `app/web/templates/base.html`, dans le même ordre :

```python
kit.menu("Accueil", "/dashboard", icone="home", page="dashboard", onglet=True)
kit.menu("Notifications", "/notifications", icone="bell", onglet=True)
kit.menu("Commandes", "/commands", icone="hash", page="commands", onglet=True)
kit.menu("Monitoring", "/monitoring", icone="signal")
kit.menu("Historique", "/historique", icone="clock")
kit.menu("Aide", "/aide", icone="help")   # ta page d'aide : le bouton Aide du bas de barre l'ouvre
```

- `page` = la valeur `active_page` que les routes mettent déjà sur `<body data-page>` : garde les mêmes.
- **Pas** de Paramètres ni de Se déconnecter : ils sont en bas de la barre commune.

## 3. Retire la barre de BotPanel (`app/web/templates/base.html`)

Garde seulement le squelette (le `<head>`, `{% block content %}`, les scripts) :

```html
<body data-page="{{ active_page }}">
<div class="app">
  <div class="main">
    <main class="pages bp-pages">
      {% block content %}{% endblock %}
    </main>
  </div>
</div>
… les <script> du site …
```

À enlever : `pages_nav`, `<aside class="side">`, `<header class="top">`, `<nav class="tabbar">`,
`<template id="encre-plus">`, le script « Profil » (`data-user-box`, `data-user-name`…) et le script qui change le
lien du logo (`settings/home-url`) : le logo est maintenant commun et ouvre « Mes sites ». Garde le réglage « lien
du logo » dans la base, mais dis à Noë qu'il ne sert plus à la barre.

**Pas de recherche Ctrl K à BotPanel** (choix de Noë du 15/12 : pas de recherche dans les sites) : retire le
bloc `Encre.recherche.placeholder` / `Encre.recherche.raccourcis`. Mon compte et Apparence restent accessibles par
Paramètres.

Retire le CSS du site qui visait l'ancienne barre (`.side`, `.tabbar`, `.top`…, s'il en reste).

## 4. Version, vérification

- `nouveautes.json` : nouvelle entrée en tête (2.1.0, « La barre vient de la Passerelle ») ; la `VERSION` du
  service worker suit.
- Lance BotPanel en local et vérifie : `/api/commun/contrat` contient `menus` (6 pages) ; chaque page s'ouvre et
  allume le bon menu ; en bas : Paramètres, Aide (ta page /aide), Se déconnecter ; sur téléphone (390 px) trois
  onglets (Accueil, Notifications, Commandes) + « Plus ».
- Les tests du dépôt passent.
- Mets à jour `CLAUDE.md` : « la barre est dessinée par le hub ; BotPanel déclare ses pages avec `kit.menu` dans
  app/kit.py (voir passerelle/docs/barre-commune.md) ; ne jamais redessiner de barre ».
- Pull request en brouillon avec une capture ordinateur ; dis à Noë en deux phrases ce qui a changé.
