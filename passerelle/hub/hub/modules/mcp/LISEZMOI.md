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
