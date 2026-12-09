# Les kits des sites (panel 1.9)

Un kit donne à un site, en quelques lignes, tout ce que la Passerelle attend de lui. Deux langages, **un seul
comportement** :

| Kit | Fichier | Exemple |
|---|---|---|
| Python (Flask) | `python/passerelle_kit.py` (+ `hub/hub/static/kit/passerelle_auth.py`) | `site-essai/python/app.py` |
| Node (Express) | `node/passerelle-kit.ts` (+ `hub/hub/static/kit/passerelle-auth.ts`) | `site-essai/node/app.ts` |

## Une seule liste de cas

`cas.json` : chaque adresse commune, qui l'appelle et ce qu'elle doit répondre (sécurité des en-têtes,
réglages, interface commune, PWA, Mes données, erreurs, maintenance, Moi seul, MCP…). Elle passe sur les deux
sites d'essai :

```
python3 kits/tester.py python
python3 kits/tester.py node        # après « npm install » dans site-essai/node
```

Les tests du kit Python la lancent aussi (`cd kits/python && pytest tests`). Un changement de comportement
se fait **dans les deux kits** et s'ajoute à `cas.json`.

## Où les trouver

- Dans ce dépôt, et sur le hub : `https://<domaine>/kit/python/<fichier>`, `https://<domaine>/kit/node/<fichier>`.
- L'ancien kit (identification seule) reste sur `https://<domaine>/static/kit/`.
