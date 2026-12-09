# Kit Python (Flask)

`passerelle_kit.py` donne à un site Python tout ce que la Passerelle attend (ARCHITECTURE.md §7) :

- la vérification de la personne (clé du site dans `site.json`, sinon `PASSERELLE_CLE`) ; le module Identité
  (« Moi seul » / « Plusieurs personnes ») ;
- l'interface commune servie depuis la copie de l'agent (`/commun/v1/…`), le manifeste, les icônes, `/sw.js` ;
- la page Paramètres commune : le site déclare ses sections et ses réglages en une ligne (`Reglage(...)`) ;
- `/sante`, `/statut`, `/api/commun/contrat|version|reglages|apparence|mes-sites|erreurs|nouveautes`,
  `/api/commun/donnees/export|import` ;
- la maintenance (page d'attente pour les non-admins) et le journal des erreurs ;
- `/reglages` → `/parametres` ;
- le MCP : `/api/mcp` + guichet OAuth, outil commun `site` (etat, journal, verifier, mettre_a_jour, revenir,
  ces deux-là via le hub et l'agent, avec `confirm="OUI"`), outils propres au site avec `@kit.outil(...)`,
  pages ouvertes par « verifier » dans `kit.parcours`.

Il s'appuie sur `passerelle_auth.py` (kit d'identification et MCP, `hub/hub/static/kit/`), à mettre à côté.
Exemple complet : `site-essai/python/app.py`. Tests : `pytest tests` (sur le site d'essai), dont la liste
de cas commune aux deux kits (`kits/cas.json`, voir `kits/LISEZMOI.md`). Le kit Node fait la même chose
(`kits/node/`).
