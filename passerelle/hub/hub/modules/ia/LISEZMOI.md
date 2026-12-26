# Module « ia » : les petites demandes d'IA de tous les sites

Décidé par Noë le 26/12/2026 : on reste chez Anthropic, et c'est le hub qui reçoit les demandes de tous les sites.

- **Un site demande** avec son kit (1.4.0) : `kit.ia(consigne, texte, images=[…], schema={…}, usage="lire un ticket")`
  (Node : `await kit.ia(consigne, { texte, images, schema, usage })`). Il reçoit `ok`, `texte`, `donnees` (si `schema`),
  `raison` et `message`. Il n'a jamais la clé. Il faut l'agent : c'est son jeton qui prouve quel site demande.
- **Le hub** : `POST /api/site/v1/ia` → Claude Haiku 5.5 (`MODELE`), par la bibliothèque officielle `anthropic`.
- **Raisons d'un refus** : `non_reglee`, `plafond`, `credit`, `cle`, `occupee`, `demande`, `refus`, `incomplete`, `erreur`.
  Le site montre `message` et garde toujours une façon de faire à la main.
- **Limites** : 5 photos de 3,5 Mo au plus, 100 000 caractères, 20 demandes par minute et par site, 4 en même temps par processus
  (les pages du hub ne doivent jamais attendre l'IA), 100 s au total (limite de Cloudflare).
- **Argent** : chaque réponse est comptée avec les prix du module (`PRIX_COURT`, `PRIX_LONG`), par site et par mois. Au plafond (`IA_PLAFOND`,
  5 $ sans choix), le hub refuse. Quelques demandes parties en même temps peuvent le dépasser d'un ou deux centimes. Si le modèle change,
  changer aussi les prix. Mettre aussi un plafond chez Anthropic : c'est la deuxième sécurité.
- **Vie privée** : la table `ia_demandes` garde la date, le site, l'usage, les jetons et le coût. Jamais les textes, les photos ni les réponses.
- **Réglages** : Paramètres → Intelligence artificielle. La clé (`ANTHROPIC_CLE`) est dans la base du hub, comme les autres secrets,
  et n'est jamais renvoyée à une page.
- **RecipeLog** n'est pas concerné (Noë, 24/12) : il garde sa propre clé.
