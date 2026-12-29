# Module « Téléphone » : l'appli « Mes sites »

`https://<domaine>/telephone/` : une appli à part, à mettre sur l'écran d'accueil de l'iPhone (Safari →
Partager → « Sur l'écran d'accueil »). Elle a son propre manifeste (`start_url` et `scope` = `/telephone/`) et
sa propre icône (neuf petites tuiles, `icones.py`), pour ne pas la confondre avec l'appli du hub.

## Ce qu'elle fait

- Un écran d'accueil façon iPhone : grand widget heure + date, icônes des sites, dock en bas, fond d'écran
  animé (taches de couleur qui dérivent, sans flou ; immobile avec « Moins d'animations » et derrière un site).
- **Tout tient sur un écran, sans défiler** : `ajuster()` cherche le nombre de colonnes qui donne les plus
  grandes icônes pour le nombre de sites.
- **Les sites s'ouvrent dans l'appli** (un `<iframe>` par site). Sur iPhone chaque appli de l'écran d'accueil
  a ses propres cookies : ici on se connecte une seule fois, et tous les sites du domaine suivent (ils sont
  « le même site » pour le navigateur). Un site ouvert **reste chargé** (6 au plus) : y revenir est immédiat.
- **Pas de bouton par-dessus les sites** (Noë, 16/12/2026) : à chaque page chargée, l'appli envoie
  `{passerelle: "telephone"}` ; le site (interface commune) met **« Mes sites »** dans sa barre du bas et, dans
  « Plus », Page précédente, Recharger, Ouvrir dans le navigateur, Fermer ce site. Il répond `telephone-ok`.
- Le site dit aussi lui-même `affiche` (tout de suite) puis `pret` : l'écran de lancement s'en va sans attendre
  « load » (2,5 s au plus), et l'appli renvoie `telephone` à l'adresse qui a parlé (même après un lien vers un
  autre site du domaine). Sinon « Mes sites » et Page précédente manquaient une fois sur deux (19/12/2026).
- Sans réponse en 1,5 s (page de connexion, site sans interface commune) : **la languette** (Noë, 19/12/2026),
  collée au bord de l'écran, qu'on glisse en haut, en bas ou de l'autre côté. Un appui sort un petit menu :
  Page précédente, Mes sites, ⋮ (Recharger, Ouvrir dans le navigateur, Fermer). Page précédente : le hub recule
  lui-même, un site commun reçoit `{passerelle: "retour"}`, un autre recule par l'historique de l'appli.
  Le cadre d'un tel site commence sous la barre d'état (classe `marge`, liste gardée dans `tel-sans-commun`) :
  sinon son haut était caché dessous.
- Appui long sur une icône (ou Réglages → Déplacer) : les icônes tremblent, on les glisse (grille et dock), le
  « – » masque un site.
- Un simple lien hors du domaine s'ouvre à part (il refuserait le cadre).

## Vitesse

`/telephone/sw.js` garde la page sur le téléphone et la montre tout de suite, puis charge la nouvelle en douce
(jamais une redirection de connexion). La liste des sites et les réglages sont aussi gardés dans le
`localStorage` : l'écran s'affiche avant même la réponse du hub.

## Réglages (à elle seule)

Fond (6 fonds animés ou « Ta photo », réduite à 1600 px sur le téléphone), taille des icônes (la plus grande
permise), noms, dock, sites masqués, « Ajouter à l'écran d'accueil », « Remettre comme au début ». Gardés sur le
téléphone ET dans la table `telephone_reglages` (par personne) : `GET /api/telephone/etat?t=…` (ne renvoie les
réglages que s'ils sont plus récents que ceux du téléphone), `PUT /api/telephone/reglages` (en-tête `X-Hub: 1`). Jusqu'à
3 Mo pour la photo (le reste du hub refuse au-delà de 64 Ko). La photo ne repart que si elle a changé : sinon le téléphone
envoie son empreinte (`photo_pareille`) et le compte garde la sienne (409 s'il ne l'a pas : il renvoie tout). `garde` dans la réponse d'état = date de ce que le
compte garde : le téléphone renvoie ses réglages s'ils sont plus récents.

## Pour que les sites s'affichent dans l'appli

- Le hub envoie `Content-Security-Policy: frame-ancestors 'self' https://<domaine> https://*.<domaine>` (plus de
  `X-Frame-Options: DENY`).
- L'aiguillage (`aiguillage/passerelle.conf.template`) retire le `X-Frame-Options` d'Authentik et des sites, et
  ajoute la même règle : seul le domaine peut les mettre dans un cadre. Une règle plus stricte d'un site reste
  valable (les deux s'additionnent).
- Un site qui met lui-même `frame-ancestors 'self'` (réglage par défaut de helmet, ex. MultiOutils) : l'aiguillage
  retire cette seule règle (une carte `map` sur sa politique), celle du domaine la remplace ; `'none'` reste.
- **Plein écran** (1.20.1) : le cadre prend tout l'écran ; l'appli envoie au site la hauteur de la barre d'état et du
  bas (`telephone` → `haut`, `bas`), et `rendu.css` (`html.dans-telephone`) laisse cette place (la plus grande des
  deux valeurs : `env()` du cadre ou celle de l'appli).
- Ouvert sans connexion (`SKIP_HUB`) : `/telephone/manifest.webmanifest`, `/telephone/sw.js`, `/telephone/icone-*.png`.

## Bande noire en bas (iPhone, appli installée)

Lancée debout, l'appli de l'écran d'accueil démarre moins haute que l'écran (de la hauteur de la barre d'état) et
laisse une bande en bas. Ce qui marche : la racine (`html`, `body`) en `100vh` **seulement** en mode appli
(`@media (display-mode: standalone)`) ; l'iPhone fait alors grandir l'appli jusqu'en bas en moins d'une seconde.
Ce qui ne marche pas (essayé en 1.10.1) : agrandir les éléments (`100lvh`, `screen.height`) : rien n'est dessiné
au-delà, le dock est coupé. Dans Safari, garder `100dvh` (sinon le bas passe sous la barre d'outils). La bande
éventuelle prend la couleur de `<html>` : `teinterRacine()` lui donne celle du fond.
