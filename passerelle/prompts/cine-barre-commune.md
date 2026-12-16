# Ciné : la barre vient du hub

À coller dans le projet **Ciné** (dépôt SuperNon0/Biblioth-que-de-filme), **après** « fusionne » de la Passerelle
(hub 1.18.0 en ligne). C'est la **dernière fois** qu'on touche à la barre de Ciné : ensuite, tout ce qui est commun
(barre, menus, bas de barre, style) arrive seul par le hub.

---

Bonjour Claude. Tu travailles sur **Ciné** (dossier `panel/`). Travaille sur une nouvelle branche
**`barre-commune`** partie de `main`, ouvre une pull request en brouillon, ne fusionne pas toi-même. Réponds en
français simple.

## Pourquoi

Décision de Noë (16/12/2026) : **chaque site donne seulement la liste de ses pages, et le hub dessine toute la
barre** (menu de gauche, barre du haut et onglets du téléphone, « Plus », bas de barre). Le même dessin partout,
quel que soit celui qui a écrit le site. Mode d'emploi complet, à lire en entier avant de coder :
`passerelle/docs/barre-commune.md` du dépôt SuperNon0/site (branche `main`). Ciné est un site à **une seule
page** (les pages sont des ancres `#…`) : la doc a une partie pour ça.

## 1. Mets le kit à jour (1.1.1 ou plus)

```bash
cd panel/passerelle_kit
for f in passerelle_kit.py passerelle_auth.py; do curl -fsSLO https://super-nono.cc/kit/python/$f; done
grep -n "VERSION_KIT" passerelle_kit.py    # doit dire 1.1.1 ou plus
```

Sinon : dépôt SuperNon0/site, `main`, `passerelle/kits/python/passerelle_kit.py` et
`passerelle/hub/hub/static/kit/passerelle_auth.py`. Ne modifie jamais les fichiers du kit.

Garde toujours `PASSERELLE_CLE` dans le `.env` : sans agent (pas branché, coupé, `site.json` illisible), le kit
1.1.1 s'en sert pour que le site reste ouvert.

## 2. Déclare les pages (dans `panel/passerelle.py`, après `kit = Kit(...)`)

```python
kit.menu("Accueil", "/#accueil", icone="home", onglet=True)
kit.menu("Bibliothèque", "/#bibliotheque", icone="lib", onglet=True, pastille=nb_titres)
kit.menu("Découvrir", "/#decouvrir", icone="compass", onglet=True)
kit.menu("Futur", "/#futur", icone="bell")
kit.menu("Listes", "/#listes", icone="list")
kit.menu("Profil", "/#profil", icone="chart")
kit.menu("Aide", "/#aide", icone="help")      # ta page d'aide : le bouton Aide du bas de barre l'ouvre
```

- Ce sont les adresses d'aujourd'hui (`#accueil`, `#bibliotheque`…) ; le menu s'allume tout seul avec l'ancre.
- `pastille=nb_titres` : une fonction qui rend le nombre de titres (celui de `#side-n-biblio`). Si le nombre
  dépend de la personne, utilise plutôt `Commun.pastille("bibliotheque", n)` dans le JavaScript (là où
  `cartes.js` remplissait `#side-n-biblio`).
- **Pas** de Paramètres ni de Se déconnecter : ils sont en bas de la barre commune.

## 3. « Mes listes » dans la barre

La liste des listes change : c'est la page qui la donne, avec `Commun.groupe` (là où `navigation.js` remplissait
`#side-listes`) :

```js
Commun.groupe("Mes listes",
  listes.map((l) => ({ nom: l.nom, adresse: "/#liste/" + l.id, icone: "list", pastille: l.nombre })),
  { bouton: { attribut: "data-nouvelle-liste", titre: "Nouvelle liste" }, vide: "Aucune liste" });
```

Garde l'adresse que Ciné utilise vraiment pour ouvrir une liste. Le petit « + » du titre reçoit
`data-nouvelle-liste` : ton clic actuel marche tel quel. Rappelle `Commun.groupe` dès que les listes changent.

## 4. Retire la barre de Ciné (`panel/templates/index.html`)

À enlever : `<aside class="side">` (logo, version, bouton Rechercher, liens, « Mes listes », bas avec Profil,
Paramètres, Aide, compte), `<header class="top">`, `<nav class="tabbar">` et la feuille « Plus » propre à Ciné
(`data-plus`) si tout ce qu'elle contient est déjà dans la barre commune ou dans Paramètres (sinon, dis à Noë ce
qui manquerait). La page garde `<div class="app"><div class="main"> … </div></div>` avec tout son contenu ; ne
mets pas de `data-page` sur `<body>` (c'est l'ancre qui dit la page). Retire le code JavaScript qui ne visait que
l'ancienne barre (`#side-n-biblio`, `#side-listes`, `#tabbar`, `#side-ver`…).

**La recherche de titres reste** (la palette « Chercher un titre » est une fonction de Ciné) : elle s'ouvre par les
boutons « Chercher un titre » des pages ; ajoute-en un en haut de l'Accueil et de la Bibliothèque s'il n'y en a pas.
Le bouton Rechercher de la barre et **Ctrl K** disparaissent (choix de Noë du 15/12 : Ctrl K seulement sur le hub).

Retire le CSS du site qui visait l'ancienne barre (`.side`, `.tabbar`, `.top`…, s'il en reste).

## 5. Version, vérification

- `nouveautes.json` : nouvelle entrée en tête (**31.1.0**, « La barre vient de la Passerelle ») ; la `VERSION` du
  service worker suit.
- Lance Ciné en local et vérifie : `/api/commun/contrat` contient `menus` (7 pages) ; chaque page s'ouvre et allume
  le bon menu ; « Mes listes » apparaît avec son « + » ; en bas : Paramètres, Aide (ta page #aide), Se déconnecter ;
  sur téléphone (390 px) trois onglets + « Plus » (avec Futur, Listes, Profil, Mes listes).
- Les tests du dépôt passent.
- Mets à jour `CLAUDE.md` : « la barre est dessinée par le hub ; Ciné déclare ses pages avec `kit.menu` et
  « Mes listes » avec `Commun.groupe` (voir passerelle/docs/barre-commune.md) ; ne jamais redessiner de barre ».
- Pull request en brouillon avec une capture ordinateur ; dis à Noë en deux phrases ce qui a changé.
