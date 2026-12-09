# Kit Python (Flask)

`passerelle_kit.py` donne à un site Python tout ce que la Passerelle attend (ARCHITECTURE.md §7) :

- la vérification de la personne (clé du site dans `site.json`, sinon `PASSERELLE_CLE`) ; le module Identité
  (« Moi seul » / « Plusieurs personnes ») ;
- l'interface commune servie depuis la copie de l'agent (`/commun/v1/…`), le manifeste, les icônes, `/sw.js` ;
- la page Paramètres commune : le site déclare ses sections et ses réglages en une ligne (`Reglage(...)`) ;
- `/sante`, `/statut`, `/api/commun/contrat|version|reglages|apparence|mes-sites|comptes|erreurs|nouveautes`,
  `/api/commun/donnees/export|import` ;
- les **comptes du site** (modules qui se parlent, brique 1) : `kit.comptes(groupe=None)`, `kit.compte(id)` rendent les personnes qui peuvent
  ouvrir le site (id = e-mail, comme `proprietaire`), pour CHOISIR une personne ; « Moi seul » : `moi` seul ;
- la maintenance (page d'attente pour les non-admins) et le journal des erreurs ;
- `/reglages` → `/parametres` ;
- le MCP : `/api/mcp` + guichet OAuth, outil commun `site` (etat, journal, verifier, comptes, mettre_a_jour, revenir,
  ces deux-là via le hub et l'agent, avec `confirm="OUI"`), outils propres au site avec `@kit.outil(...)`,
  pages ouvertes par « verifier » dans `kit.parcours`.

Il s'appuie sur `passerelle_auth.py` (kit d'identification et MCP, `hub/hub/static/kit/`), à mettre à côté.
Exemple complet : `site-essai/python/app.py`. Tests : `pytest tests` (sur le site d'essai), dont la liste
de cas commune aux deux kits (`kits/cas.json`, voir `kits/LISEZMOI.md`). Le kit Node fait la même chose
(`kits/node/`).

## Notes FastAPI (pas encore essayé sur un vrai site)

Le kit est écrit pour Flask. Pour un site FastAPI : créer une petite appli Flask qui ne porte que le kit,
déclarer d'abord les routes FastAPI, puis monter la Flask **en dernier** à la racine
(`app.mount("/", WSGIMiddleware(flask_kit))`, `from a2wsgi import WSGIMiddleware`) ; les routes FastAPI qui
ont besoin de la personne appellent `passerelle_auth` avec les en-têtes de la requête. Le plus simple reste
souvent de passer le site en Flask.
