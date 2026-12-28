# Les animations communes

**En une phrase :** toutes les animations sont dans le hub, tous les sites les ont ; un site n'en écrit jamais.

Choisies une par une par Noë le 26/12/2026 (41 animations). Vitesse normale depuis le
27/12 (`Anim.vitesse = 1`) : la vitesse « calme » donnait l'impression d'attendre. Pour les voir bouger :
<https://claude.ai/artifact/Dvw8rms7mrDSbHoQYW2Pqe>.

## Il manque une animation ? On la demande au Hub

**Règle de Noë (26/12/2026).** Quand un site a besoin d'une animation qui n'est pas dans cette page, le Claude de ce site
**ne la fait pas dans le site** (ni `@keyframes`, ni `.animate(…)`, ni bibliothèque). Il la demande au **projet Hub** de
Noë, qui la crée et l'ajoute ici pour tous les sites. La demande tient en quatre lignes :

> **Animation manquante** · Site : Ciné · Où : la fiche d'un film, quand on le note
> Ce qu'elle doit montrer : les étoiles se remplissent une à une · Ce qui s'en approche dans le hub : `Anim.gonfler`

Si ce Claude ne peut pas écrire au projet Hub, il donne ce message à Noë, prêt à coller. En attendant, le site s'affiche
sans animation : jamais de version provisoire faite sur place. Regarder d'abord les tableaux ci-dessous : souvent, elle
existe déjà.

Côté Hub : ajouter le bloc dans `hub/hub/commun/v1/anim.js` (formes dans `anim.css`), une ligne dans cette page, monter
la version ; elle arrive seule sur tous les sites.

## Ce qui marche tout seul (rien à écrire)

Posé par `hub/hub/commun/v1/gestes.js`, Encre et `rendu.js`, dès qu'un site utilise les briques d'Encre.

| Où | Ce qui se passe |
|---|---|
| `.btn`, `.ib`, `.chip`, `.qt` | le bouton gonfle, une lumière suit le doigt |
| `Encre.occupe(bouton, fn)` | il se resserre en rond, tourne, dessine sa coche, se rouvre ; il dit « non » si `Encre.toastErr` a parlé |
| `.seg` | la pastille s'étire jusqu'au choix ; on peut glisser le doigt dessus |
| `.sw`, `input type="range"` | l'interrupteur en goutte ; le curseur qui gonfle (sauf curseur déjà habillé par le site) |
| Barre du bas | verre teinté, bulle qui glisse, plus petite quand on descend dans la page |
| `Encre.feuille` | elle suit le doigt, résiste vers le haut, part si on la lance |
| `<details>` | se déplie vite, et suit ce qui arrive dedans (courbes, listes) (`data-sans-anim` sur le `<details>` pour l'empêcher) |
| Grands nombres : `.tuile .v`, ou `data-nombre` sur n'importe quel élément | ils comptent à l'arrivée, quand on les découvre en descendant, et quand le site les change ; le site écrit son texte comme d'habitude (`data-sans-anim` pour l'empêcher) |
| Graphiques : `<canvas>` dans une `.page`, barres `.hb` et `.vb` | ils se dessinent quand on les découvre |
| Site à plusieurs écrans dans la même page | un écran `.page` qui reçoit `on` arrive comme une vraie page (titre, tuiles, nombres) |
| D'une page à l'autre | un onglet s'approche, un lien dans la page glisse, Retour repart dans l'autre sens ; jamais dans le logiciel Multi-outils (il cache la page pendant qu'elle charge, l'effet attendrait), et jamais plus d'une seconde |
| Page qui tarde | le trait fin en haut |
| Arrivée sur une page | titre `.page-t` mot à mot, `.tuiles` et `Encre.animerEntree(el)` en cascade : tout ce qui se voit, dans l'ordre, vite même s'il y en a beaucoup |
| `.sk`, `.pg` | page fantôme visible en clair aussi, barre à ressort |
| `Commun.pastille(page, n)` | la cloche balance et le nombre en sort quand il monte |
| Mise à jour (`Commun.tache`) | étapes qui se cochent, capsule, confettis à la fin |
| `Commun.bandeau` avec un bouton | une lumière fait le tour, une fois |
| « Mes sites » | l'icône devient le site et le site redevient l'icône ; logo qui se dessine si c'est long |

Un lien peut choisir son effet : `data-an-page="pile"` (`approche`, `glisse`, `pile`).

## Dans le HTML, sans script

`data-anim` pose un bloc ; changer `data-v` rejoue l'animation jusqu'à la nouvelle valeur.

```html
<div data-anim="anneau" data-v="72"></div>              <!-- dans une boîte carrée -->
<div data-anim="anneau" data-v="35" data-seuils="20 50"></div>   <!-- trois couleurs, voir plus bas -->
<div data-anim="anneaux" data-v="82 64 40"></div>
<div data-anim="cadran" data-v="72"></div>
<div data-anim="tube" data-v="40"></div>
<div data-anim="courbe" data-v="3 5 2 8 6" data-unite=" €"></div>   <!-- donner une hauteur ; le doigt montre la valeur -->
<b data-anim="rouler" data-v="1 248 €"></b>             <!-- seuls les chiffres qui changent bougent -->
<div data-anim="cascade">…</div>  <h2 data-anim="mots">…</h2>  <div class="carte" data-anim="reflet">…</div>
<div class="carte" data-anim="incliner">…</div>  <svg class="i" data-anim="dessiner">…</svg>
<div data-anim="attendre"></div>                        <!-- le logo du site se dessine tant qu'on attend -->
```

Ces boîtes se dessinent elles-mêmes : ne rien écrire dedans. Un texte lisible (la valeur) reste à côté de l'anneau et de
la courbe, pour les lecteurs d'écran.

**L'anneau à trois couleurs** (Noë, 28/12/2026) : `data-seuils` dit quand s'inquiéter, l'anneau change seul de couleur.
- `data-seuils="20 50"` (ou vide) : la couleur choisie quand ça va, orange sous 50, corail sous 20. Place libre d'un disque,
  autonomie, objectif du mois.
- dans l'autre sens, `data-seuils="90 75"` : orange à partir de 75, corail à partir de 90. Disque rempli, budget dépensé.
- sans `data-seuils`, une seule couleur, comme avant. Par le script : `Anim.anneau(el, 35, { seuils: [20, 50] })`, et
  `Anim.niveau(35, [20, 50])` rend `"bon"`, `"moyen"` ou `"bas"` (pour écrire le mot à côté). Modèle : « Disque libre » sur
  la fiche d'un site, dans le hub.

## Par le script : `Anim.xxx`

| Bloc | Appel |
|---|---|
| Favori qui éclate | `Anim.gonfler(icone); Anim.eclater(bouton)` (bouton en `position: relative`) |
| Code faux, refus | `Anim.secouer(el)` |
| Cloche | `Anim.sonner(svg)` |
| Cartes en cascade, titre mot à mot | `Anim.cascade(liste)`, `Anim.mots(el)` |
| Icône qui se dessine puis flotte (page vide, réussite) | `Anim.dessiner(svg); const stop = Anim.flotter(svg)` |
| Ranger une liste (tri, ajout) | `Anim.ranger(liste, () => { /* changer l'ordre */ })` |
| Retirer une ligne | `await Anim.retirer(ligne)` |
| Tirer une ligne pour supprimer | `Anim.balayer(ligne, supprimer)` ; `.an-ligne > button.an-suppr + .li` |
| Ranger au doigt | `Anim.deplacer(liste, ".an-poignee", enregistrer)` |
| Déplier un bloc | `Anim.plier(el, true)` |
| Carte qui devient page | `const o = Anim.deployer(grand, petit); await o.fermer()` |
| Page dans une page (site sans changement d'adresse) | `Anim.page(ancienne, nouvelle, "glisse", retour)` dans `.an-pages` |
| Changer un contenu avec l'effet des pages | `Anim.passer(() => { … }, "approche")` |
| « + » en éventail | `Anim.eventail(plus, [boutons])` ; le « + » est une icône (`<svg class="i">`) pour tourner |
| Capsule | `const taille = Anim.capsule(el); taille(240, 56)` dans `.an-capsule` |
| Étapes en ligne | `Anim.etape(li, "fait")` (ou `"en-cours"`) dans `<ol class="an-etapes"><li>Payé</li>…</ol>` ; la pastille et sa coche se posent seules |
| Écran de lancement | `Anim.lancement(ecran, promesse)` ; `<div class="an-lancement" hidden><div class="objet"><span class="halo"></span>logo</div><b>Nom</b></div>` |
| Confettis | `Anim.confettis(x, y)`, rarement |
| Attente | `const stop = Commun.attente(el)` |
| Interrupteur jour et nuit | `.an-sw.nuit` (le même que dans Paramètres → Apparence) |
| Petite chose en verre teinté | `Anim.verre(el)` : voir la règle ci-dessous |

`Anim` manque sur un vieux cache ou hors ligne : écrire `window.Anim && Anim.secouer(el)`, la page marche aussi sans.

## Les règles

- **Le verre teinté** (Encre 1.7) : un verre foncé de la couleur choisie, reflets sombres. Seulement la barre du bas et
  une petite chose tenue au doigt ; jamais un menu (Noë, 27/12), une carte, une page ni une fenêtre. Il est fait par le hub : un site
  n'écrit toujours aucun `backdrop-filter`.
- **« Moins d'animations »** (Paramètres, ou réglage de l'appareil) coupe tout : les blocs le font seuls.
- Une animation montre quelque chose (ça a marché, ça vient d'ici) ; pas de mouvement sans fin, sauf pendant une attente.
  Rien ne rejoue quand la page se met à jour toute seule.
- Les classes `an-…` ne se redéfinissent pas dans un site (Vérification B17).
- **Safari** ne sait pas courber ce qui passe derrière un verre (bug WebKit 245510) : flou et reflets sur iPhone, vraie
  lentille sur Chrome et Edge pour `Anim.verre`.
- **« Ombres qui bougent »** (Paramètres → Apparence, réglage de l'appareil, coupé au départ) : l'iPhone demande la
  permission à chaque ouverture. Refusée ou bloquée : les ombres restent fixes.
- Pas encore vérifié sur un vrai iPhone : le mouvement du téléphone, surtout dans « Mes sites ».
