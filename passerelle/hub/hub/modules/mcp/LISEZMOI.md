# Module « Claude (MCP) » du hub (panel, MCP façon A)

Un connecteur Claude pour le panel lui-même : `https://<domaine>/api/mcp`, avec **un seul outil** `sites`
(court, pour ne pas coûter de crédits à chaque conversation). Chaque site garde son propre connecteur
(kit, outil commun `site`).

| action | ce que ça fait |
|---|---|
| `liste` | tous les sites : agent, versions, nouvelle version, dernière sauvegarde, erreurs pas vues |
| `etat` | la même chose pour un site (`site` = nom, sous-domaine ou numéro) |
| `erreurs` | les erreurs pas encore vues (tous les sites, ou un) |
| `verifier` | la vérification 2.8 du site (points à corriger) |
| `chercher_maj` | demande à l'agent de regarder GitHub |
| `sauvegarder`, `redemarrer`, `mettre_a_jour`, `revenir` | `confirm="OUI"` obligatoire ; passe par l'agent comme un clic dans le panel |
| `maj_agent` | `confirm="OUI"` ; l'agent du site se remplace par celui que sert le hub |
| `disque` | la place sur le disque de la Passerelle et ce qui peut partir, avec un numéro de `mesure` ; ne change rien ; dit aussi où en est le dernier ménage |
| `reparer` | le bouton Réparer (module `reparer`) : `mesure` + `choix` (les `id` montrés par `disque`) + `confirm="OUI"` ; sans la mesure du moment, refusé : on montre toujours avant de faire |
| `reglages` | les réglages d'un site ; sans `site`, la liste courte de tous (simples liens compris) |
| `creer`, `modifier` | `champs` (seulement ce qui change). Sans `confirm` : rien ne change, la réponse montre avant/après, les avertissements et un numéro `apercu`. Avec `apercu` + `confirm="OUI"` : c'est fait |

Créer et modifier (`gerer.py`, 24/12/2026) : le même code que les pages (`sites.enregistrer`, `nouveau.creer`,
`acces.appliquer`), d'abord avec `essai=True` (tout vérifier, rien écrire). Le numéro d'aperçu est lié à la demande et à
l'état du site : si l'un change, il faut remontrer. Type `seul` (protégé, sans agent) par défaut : jamais d'agent
réclamé. Pas possible d'ici, exprès : supprimer un site, passer d'un site protégé à un simple lien, « tout ouvert
sauf… », toucher au hub lui-même. Le jeton de l'agent ne sort jamais dans la conversation (fiche du site → Clé).

Le hub lui-même : `site="0"` ou `"passerelle"` (son agent, site 0 ; en tête de `liste` quand il est branché).
`mettre_a_jour` sur le hub = Paramètres → Mise à jour. Après une mise à jour du hub, chaque agent voit qu'une
nouvelle version est servie et se met à jour tout seul : `maj_agent` ne sert qu'à le forcer.

- Guichet OAuth : le même que les sites (`static/kit/passerelle_auth.py`, `docs/mcp-oauth.md`). Clé du
  guichet tirée une fois dans `DATA_DIR/mcp-secret` ; compteur « tout déconnecter » dans `DATA_DIR/mcp-oauth.json`.
- Réservé aux admins (groupe Authentik des admins), vérifié à l'autorisation et à chaque appel.
- Chemins ouverts dans Authentik (`sites.SKIP_HUB`) : `/api/mcp`, `/api/mcp/oauth/inscription|jeton`,
  `/.well-known/oauth-*`. `/api/mcp/oauth/autoriser` reste derrière la connexion.
- Paramètres → Administration → Claude (MCP) : le lien à copier, les trois étapes, « Déconnecter Claude ».

Commun : oui (même section « Claude (MCP) » que dans les sites).

Connecté ou pas (1/1/2027) : chaque appel accepté note l'heure et la génération dans `data/hub/mcp-vu.json` (une fois par minute au
plus). Même génération que maintenant = connecté ; autre = déconnecté depuis ; pas de fichier = pas encore vu. Donné à
`Commun.claude` par `etat` ; un site qui ne le donne pas garde les deux boutons.
