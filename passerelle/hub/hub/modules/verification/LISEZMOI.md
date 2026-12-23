# Module « Vérification » (panel 2.8)

Le hub vérifie seul chaque site **branché** (agent déjà venu, pas révoqué). Seuls les problèmes se voient : pastille
sur la carte, liste « À corriger » sur la fiche, avec « Vérifier à nouveau ». Un site sans agent n'a jamais de
problème de charte : sa carte dit déjà que l'agent n'est pas branché.

Quand : passage toutes les 10 min, rien pendant les 5 min qui suivent un démarrage du hub. Tout va bien : une fois par
jour. Un problème affiché : chaque heure. **Un problème nouveau attend d'être revu au passage suivant** avant de
s'afficher (`a_confirmer`), pour qu'une panne ne laisse pas de faux problème. À la main ou par Claude (MCP
`verifier`) : résultat tout de suite, même pour un site sans agent.

Points testés (lecture seule, uniquement des GET) :

| Point | Charte | Comment |
|---|---|---|
| Agent connecté et à jour | Panel | table `agents` : connecté, version = `agent/VERSION` servie |
| `/sante`, `/statut` | E1, E2 | adresse locale, sans connexion |
| Faux en-têtes refusés | A3 | `/` et `/api/commun/contrat` avec une mauvaise `X-Passerelle-Cle` → 401 / 403 (404 sur la seconde = pas de kit, rien d'ouvert) |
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
