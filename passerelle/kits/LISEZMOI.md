# Les kits des sites (panel 1.9)

Un kit donne à un site, en quelques lignes, tout ce que la Passerelle attend de lui. Deux langages, **un seul
comportement** :

| Kit | Fichier | Exemple |
|---|---|---|
| Python (Flask) | `python/passerelle_kit.py` (+ `hub/hub/static/kit/passerelle_auth.py`) | `site-essai/python/app.py` |
| Node (Express, ou `node:http` nu avec `appHttp()`) | `node/passerelle-kit.ts` (+ `hub/hub/static/kit/passerelle-auth.ts`) | `site-essai/node/app.ts` |

## Le kit arrive tout seul dans chaque site (agent 1.4.0, 16/12/2026)

Les fichiers du kit sont copiés dans le code de chaque site (`passerelle_kit.py`, `passerelle_auth.py`,
`passerelle-kit.ts`, `passerelle-auth.ts`). À chaque mise à jour d'un site, son agent les **retrouve par leur nom**
et les remplace par ceux du hub (`/kit/node/manifeste.json` : version + SHA-256), après le nouveau code et avant
l'installation ; sauvegarde avant, retour automatique si le site ne redémarre pas. Un kit plus récent sur le hub
apparaît donc comme une mise à jour proposée du site (« Kit commun x.y.z »). Plus jamais de prompt pour le kit.
Interface commune (kit 1.3.0) : `/commun/v1/…?v=<empreinte>` est gardé par le navigateur seulement si l'empreinte est celle de
la copie servie (ou du fichier lui-même, pour les polices) ; sinon, et sans « ?v= », toujours revérifié. Le kit ajoute
l'empreinte aux pages tout seul, et une page qui la porte n'est jamais gardée : une mise à jour du hub se voit à la page
suivante. css, js, svg et json partent compressés (gzip).

Règles : ne jamais modifier ni renommer ces fichiers dans un site ; un changement du kit monte `VERSION_KIT`
(les deux kits, même numéro).

## La barre : le site donne ses pages, le hub dessine

Le site ne dessine aucune barre. Il déclare ses pages, dans l'ordre :

```python
kit.menu("Films", "/films", icone="film", onglet=True)          # Python
```
```ts
kit.menu({ nom: "Films", adresse: "/films", icone: "film", onglet: true });   // Node
```

Le hub dessine le menu de gauche, les onglets du téléphone, « Plus » et le bas de barre. Tout est expliqué
(options, squelette d'une page, pastilles) dans [`../docs/barre-commune.md`](../docs/barre-commune.md).

## Une seule liste de cas

`cas.json` : chaque adresse commune, qui l'appelle et ce qu'elle doit répondre (sécurité des en-têtes,
réglages, interface commune, PWA, Mes données, erreurs, maintenance, Moi seul, MCP…). Elle passe sur les deux
sites d'essai :

```
python3 kits/tester.py python
python3 kits/tester.py node        # après « npm install » dans site-essai/node
python3 kits/tester.py node-http   # le même site sans Express (docs/site-node-sans-express.md)
```

Les tests du kit Python la lancent aussi (`cd kits/python && pytest tests`). Un changement de comportement
se fait **dans les deux kits** et s'ajoute à `cas.json`.

## Où les trouver

- Dans ce dépôt, et sur le hub : `https://<domaine>/kit/python/<fichier>`, `https://<domaine>/kit/node/<fichier>`.
- L'ancien kit (identification seule) reste sur `https://<domaine>/static/kit/`.

## Sans agent : la copie de secours de l'interface commune

Un site s'affiche toujours, même quand l'agent du panel n'est pas (encore) installé. `/commun/v1/…` est servi :

1. depuis la copie de l'agent (`commun/` à côté de `site.json`) quand elle existe ;
2. sinon depuis la **copie de secours** que le kit prend lui-même sur le hub (`https://<domaine>/commun/v1/`,
   ouvert sans connexion), chaque fichier vérifié avec le manifeste (SHA-256), gardée dans
   `PASSERELLE_DONNEES/commun-secours/v1/` et revérifiée toutes les 6 h (toutes les minutes tant qu'il n'y en a
   aucune).

Adresse du hub : `PASSERELLE_HUB_URL` (ex. `https://super-nono.cc`), sinon déduite de `PASSERELLE_URL_SITE`
(`https://botpanel.super-nono.cc` → `https://super-nono.cc`). Jamais de l'en-tête `Host` (copie empoisonnée).
Cas communs : « sans agent : … » à la fin de `tester.py`.

## Versions

Versions (règle de Noë) : toujours trois nombres X.Y.Z, dans `nouveautes.json` (la première entrée donne la version du site). Chaque changement poussé fait monter la version et ajoute une entrée en tête : grosse mise à jour (nouvelles fonctions) +0.1.0, ou +0.2.0 si elle est très grosse ; petite correction +0.0.1 (la correction dans `corrections`). Tant que Noë n'a pas validé le site : 0.x.y ; quand il le valide : 1.0.0, puis 1.1.0, 1.1.1… Jamais deux changements poussés avec la même version ; la `VERSION` de `sw.js` suit. La vérification du hub (point E12) refuse une version qui n'a pas trois nombres.
