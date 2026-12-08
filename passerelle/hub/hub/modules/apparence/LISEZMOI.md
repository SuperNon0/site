# Module « Apparence » (1.7 et 2.10)

Couleur d'accent, thème, **taille du texte (4 crans)**, **contraste renforcé** et **moins
d'animations**. Un seul choix pour tous les sites et tous les appareils :

1. Sur l'appareil : `localStorage` « encre-apparence ».
2. Sur tous les sites du domaine : cookie « encre-apparence » posé sur `.super-nono.cc`
   (`data-encre-partage` sur `<html>`), relu avant l'affichage par le petit script de `_head.html`.
3. Sur tous les appareils : gardé sur le compte au hub (`GET/PUT /api/apparence`, table `apparence`).
   Le choix le plus récent (`t`, en millisecondes) gagne toujours.

Valeurs (les mêmes dans `encre.js`, `Encre.apparence.CHOIX`) :

| Clé | Valeurs | Défaut |
|---|---|---|
| `accent` | or, ambre, corail, rose, lavande | lavande |
| `theme` | auto, clair, sombre | auto |
| `taille` | normale, grande, plus-grande, tres-grande (×1, ×1,12, ×1,25, ×1,4) | normale |
| `contraste` | normal, renforce | normal |
| `mouvement` | normal, reduit | normal |

Un site encore en Encre 1.4 n'envoie que `accent` et `theme` : le hub garde alors les trois autres.
Section Paramètres « Apparence » (groupe Mon compte), JS `static/apparence.js` (recale l'appareil
sur le compte à chaque visite). Commun : oui.
