# Module « Interface commune » (panel, étape 3)

Le hub publie **l'interface commune** sous `/commun/v1/` : le thème Encre, le dessin de la page
Paramètres, le lanceur « Mes sites », les bandeaux et les icônes. L'agent de chaque site en garde une
copie (`/var/lib/passerelle-agent/commun/v1/`), et le kit du site la sert depuis **sa propre adresse** :
le site marche donc aussi quand le hub est en panne, et dans l'appli iPhone.

## Ce qui est publié

| Fichier | Fait de | Pour |
|---|---|---|
| `commun.css` | `static/encre/polices.css` + `encre.css` + `commun/v1/rendu.css` | la 1re ligne d'en-tête d'un site |
| `commun.js` | `commun/v1/tete.js` + `static/encre/encre.js` + `rendu.js` + `demarrage.js` | la 2e ligne |
| `rendu.js`, `rendu.css` | le dessin commun seul | le hub (qui a déjà Encre) : fiche → Paramètres, lanceur |
| `icones.svg`, `polices/*`, `sw.js`, `marque.json` | Encre, service worker, logo de la Passerelle | |
| `manifeste.json` | empreinte SHA-256 de chaque fichier + empreinte globale | l'agent vérifie chaque fichier avant de le garder |

Une page de site n'a que deux lignes dans son `<head>` :

```html
<link rel="stylesheet" href="/commun/v1/commun.css">
<script src="/commun/v1/commun.js"></script>
```

et sa page Paramètres un seul élément : `<div data-commun-parametres></div>`. Le logo
(`<a class="brand" data-commun-marque></a>`) ouvre « Mes sites ».

## Comment un changement arrive sur les sites

1. On change une source (par ex. une couleur dans `encre.css`) : l'empreinte de `manifeste.json` change.
2. `site.json` de chaque site porte cette empreinte (`commun.versions`) : l'agent le voit au battement
   suivant (5 s), télécharge **seulement les fichiers changés**, vérifie leur SHA-256, puis bascule d'un coup.
3. La page ouverte sur le site relit `/commun/v1/manifeste.json` toutes les 15 s : elle se recharge toute
   seule si rien n'est en cours, sinon elle affiche « Recharger ».

## Versions

Un changement qui casserait les sites devient une **v2** (`commun/v2/` + une entrée dans `VERSIONS`).
La v1 reste servie telle quelle : les sites passent à la v2 un par un.

## Aussi ici

- `/api/lanceur` : la liste « Mes sites » pour le hub (même filtre que l'accueil).
- `/api/site/v1/mes-sites`, `/api/site/v1/apparence` : relais des sites (jeton du site + personne vérifiée
  par le kit dans `X-Passerelle-Pour` / `X-Passerelle-Groupes`). Ouverts dans Authentik, protégés par le jeton.
- `/api/panel/sites/<id>/commun/contrat|reglages|erreurs|nouveautes` : la fiche d'un site parle à son kit
  (adresse locale + jeton). Le hub ne garde aucune copie des réglages d'un site.

Commun : non (le hub seul publie ; les sites reçoivent la copie).
