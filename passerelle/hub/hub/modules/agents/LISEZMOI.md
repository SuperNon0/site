# Module « agents » (panel 1.4 et 1.6)

Le hub parle à l'agent installé dans chaque LXC (`passerelle/agent/`, ARCHITECTURE §4).

- **Brancher** (fiche du site → Clé) : `POST /api/panel/sites/<id>/agent {"dossier": "/opt/cine"}` crée le jeton et la
  clé d'en-tête, et rend la commande à coller en root dans le LXC :
  `curl -fsSL https://<domaine>/agent/installer.sh | bash -s -- --jeton … --dossier …`.
  Le site 0 est la passerelle elle-même (son agent met le hub à jour).
- **Battement** : `POST /api/agent/v1/battement` (Bearer jeton) toutes les 15 s, ou 5 s dès que quelqu'un regarde le panel ou
  qu'un ordre attend (`attente` dans la réponse, agent 1.7.0 ; 2 s pendant une action). Le hub rend les ordres en attente
  (une seule action lourde à la fois), l'empreinte du `site.json`, la version d'agent voulue, la branche suivie et le
  nombre de sauvegardes à garder, et `branche_hub` : le commit exact du code du hub (`data/hub/commit-du-code`), sinon
  sa branche (`data/hub/branche-du-code`), tous deux notés par `maj/apres-git.sh`. L'installeur et la mise à jour de
  l'agent lisent `SHA256SUMS` sur CE commit (une branche qui avance sur GitHub avant la mise à jour du hub ferait
  refuser l'agent qu'il sert encore),
  jamais sur celle du site (un site d'un autre dépôt suit son propre `main`). L'agent renvoie l'avancement (journal en direct, puis fini ou échec).
- **site.json** : `GET /api/agent/v1/config`. Chaque module peut y ajouter ses clés (`Contrat.site_json`).
- **Ordres** : `POST /api/panel/sites/<id>/ordres {"action", "params"}` (liste fermée `ACTIONS`, la même que l'agent),
  `GET /api/panel/ordres/<id>` (journal en direct), `GET /api/panel/sites/<id>/ordres`.
- **Veille** (toutes les 5 s, une seule fois malgré gunicorn) : agent muet depuis 1 min → « Déconnecté » + alerte
  `agent_deconnecte` (sauf maintenance) ; ordre sans nouvelles depuis 20 min → échec ; ordre jamais pris en 10 min →
  annulé ; rien pendant les 45 s qui suivent le démarrage du hub (les agents reviennent) ; recherche de mise à jour toutes les 5 min (jamais d'installation automatique).

## Le kit des sites (agent 1.4.0)

À chaque mise à jour d'un site, l'agent remplace les fichiers du kit trouvés dans son code (par leur nom, hors
`node_modules`, `.git`, données, et jamais les sources du kit dans le dépôt du hub) par ceux du hub, vérifiés par
SHA-256 (`/kit/node/manifeste.json`, module `commun`). Avant de prendre le nouveau code, il les remet comme dans git
(sinon la fusion refuse). « Chercher » propose une mise à jour quand seul le kit a changé. Code : `agent/kit.go`.

## Une clé par site (1.6)

- Tant que le site ne sait pas lire `site.json`, Authentik envoie la clé commune ; `site.json` donne déjà la clé du site
  **et** la commune.
- Quand l'agent annonce le module `identite` (le kit lit alors `site.json`), le hub crée le mapping
  « Passerelle : clé <sous-domaine> » et le pose sur le fournisseur du site. La clé commune reste acceptée le temps
  d'une connexion (`DUREE_SESSION`, 30 jours) : Authentik fige l'en-tête à la connexion.
- **Régénérer** : nouveau jeton (l'ancien est refusé tout de suite) et nouvelle clé ; l'ancienne clé reste acceptée
  le temps d'une connexion, pour la même raison.
- **Révoquer** : le jeton de l'agent est refusé, mais **le site reste ouvert** (16/12/2026) : Authentik renvoie la clé
  commune et l'agent reçoit une dernière fois un `site.json` qui ne contient qu'elle, comme un site pas branché.
  On peut rebrancher ensuite. Côté kit, un `site.json` sans clé utilisable ou illisible = `PASSERELLE_CLE`.
- `configurer` remet ces mappings d'après la base du hub (`Configurer.cles_sites`).

## Logiciel PC (genre « logiciel », lanceur MultiOutils)

- Ligne `sites` de type `logiciel` (créée par « Nouveau site » → « Logiciel PC ») ; `passerelle.json` du logiciel :
  `"genre": "logiciel"`, `"service": "aucun"`, pas de sauvegarde.
- Agent Windows (`passerelle-agent-windows-amd64.exe`, dans `SHA256SUMS`), installé par `/agent/installer.ps1`
  (ligne PowerShell, sans droits d'administrateur) dans `%APPDATA%\MultiOutils\passerelle\`.
- Pas de clé d'en-tête (pas d'Authentik) ; `site.json` porte `genre` et l'`apparence` de la personne qui a branché
  l'agent (colonne `agents.pour`).
- Le battement apporte `nouveautes` (rangées comme celles des sites) et `erreurs` (le hub ne peut pas appeler un PC).
- Éteint n'est pas une panne : journal « éteint » / « allumé », jamais d'alerte. « Mettre à jour » : l'agent écrit
  `demande-maj.json`, le logiciel lance sa propre mise à jour et redémarre.

Tests : `tests/test_agents.py`, `tests/test_logiciel.py`.
- Un battement **sans nouveauté n'écrit rien** dans la base (`vu_le` au plus toutes les 10 s, `etat` seulement s'il change). Base
  occupée plus de 3 s : 503, l'agent garde ses résultats et revient au battement suivant (22/12/2026).
