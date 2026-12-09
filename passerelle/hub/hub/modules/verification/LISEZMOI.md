# Module « Vérification » (panel 2.8)

Page `/panel/verification` : « Vérifier » un site, ou « Tout vérifier ». Chaque point rend une coche, une
croix ou « pas vérifiable », une phrase claire, et son numéro dans `passerelle/charte/VERIFICATION.md`.
« Copier pour Claude » donne les points à corriger, prêts à coller dans le projet du site.

Points testés (lecture seule, uniquement des GET) :

| Point | Charte | Comment |
|---|---|---|
| Agent connecté et à jour | Panel | table `agents` : connecté, version = `agent/VERSION` servie |
| `/sante`, `/statut` | E1, E2 | adresse locale, sans connexion |
| Faux en-têtes refusés | A3 | `/` et `/api/commun/contrat` avec une mauvaise `X-Passerelle-Cle` → 401 / 403 |
| Manifeste, icônes, Apple 180, favicon, service worker | D1 à D4 | PNG lus (taille, transparence pixel par pixel) |
| Ouverts sans connexion | D5 | adresse **publique**, sans cookie : 200 et pas une page Authentik |
| Interface commune à jour | Panel | `/api/commun/version` (jeton du site) : empreinte copiée = celle du hub |
| `?v=` | E8 | page d'accueil : chaque CSS/JS local a `?v=` ou `Cache-Control: no-cache` |
| Paramètres | C1 | `/parametres` 200, `/reglages` renvoie dessus |
| MCP | E4 | `/api/mcp` → 401 + `WWW-Authenticate … resource_metadata`, guichet OAuth (404 = pas de MCP) |

Pour les pages derrière la connexion, le hub se présente au site comme Authentik : clé du site et un
compte admin (le sien). Le résultat est gardé (table `verifications`) et montré à la visite suivante.

Ce qu'une machine ne peut pas juger (style, textes, code) reste dans la liste de la charte : « vérifie le
site X » à Claude.

Commun : non (panel).
