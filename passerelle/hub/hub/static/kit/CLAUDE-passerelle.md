## Connexion : passerelle Authentik (super-nono.cc)

Ce site est publié derrière la passerelle de Noë (Authentik). Règles à respecter :

- **Pas de page de connexion, pas de mot de passe, pas de Cloudflare Access** dans
  l'app. Authentik connecte les personnes avant qu'elles n'arrivent ici.
- L'identité se lit **uniquement** avec `passerelle_auth.py` / `passerelle-auth.ts`
  (copié tel quel dans le projet, ne pas le réécrire ; **l'agent du panel le remplace tout seul par celui du
  hub à chaque mise à jour du site** : ne jamais y toucher, ne jamais le renommer) : `utilisateur()` /
  `lireUtilisateur()`. Ne jamais lire `X-Authentik-*` directement : ils ne valent
  que si `X-Passerelle-Cle` correspond à une clé acceptée.
- **Une clé par site** (panel) : quand l'agent du panel est installé, le kit lit la clé
  propre au site dans `/var/lib/passerelle-agent/site.json` (`PASSERELLE_SITE_JSON`),
  relu tout seul quand il change ; sans ce fichier, `PASSERELLE_CLE` du `.env` (mode
  ancien). Si `site.json` ne donne aucune clé utilisable (agent révoqué, fichier
  illisible), le kit repasse aussi sur `PASSERELLE_CLE` : un site s'affiche toujours,
  même sans agent (Noë, 16/12/2026). Le mode dev reste fermé dès que `site.json` existe.
  Ne jamais contourner `cles_acceptees()` / `clesAcceptees()`. `PASSERELLE_CLE` reste
  **toujours** dans le `.env` (secours sans agent, et le guichet MCP en tire sa clé).
- **Le style sans agent** : `/commun/v1/` vient de la copie de l'agent ; sans agent, le kit prend lui-même
  l'interface commune sur le hub (vérifiée par SHA-256, gardée dans `commun-secours/`). Mettre
  `PASSERELLE_URL_SITE` (ou `PASSERELLE_HUB_URL`) dans le `.env` pour que ça marche. Ne jamais embarquer de
  CSS à part, ni lire l'adresse du hub dans l'en-tête `Host`.
- **Versions (règle de Noë)** : toujours trois nombres X.Y.Z, dans `nouveautes.json` (la première entrée donne la version du site). Chaque changement poussé fait monter la version et ajoute une entrée en tête : grosse mise à jour (nouvelles fonctions) +0.1.0, ou +0.2.0 si elle est très grosse ; petite correction +0.0.1 (la correction dans `corrections`). Tant que Noë n'a pas validé le site : 0.x.y ; quand il le valide : 1.0.0, puis 1.1.0, 1.1.1… Jamais deux changements poussés avec la même version ; la `VERSION` de `sw.js` suit.
- Une personne est identifiée par son **e-mail** (`X-Authentik-Email`), en minuscules.
  Admin = groupe « authentik Admins » (`u.admin`).
- Pages : `@connexion_requise` ou `@admin_requis`. API appelées aussi par des
  machines : `@personne_ou_machine`. Appels de machines seulement : `@machine_requise`.
- Tout ce qui est appelé par une machine (autre site sur l'IP locale, Home
  Assistant, webhook) arrive **sans** Authentik : vérifier un jeton
  (`SERVICE_JETONS`, `Authorization: Bearer`) ou une signature HMAC
  (`signature_valide`). Jamais de chemin public qui modifie des données sans vérification.
- **MCP (connecteur Claude)** : le site est son propre guichet OAuth (modèle
  RecipeLog), voir `passerelle/docs/mcp-oauth.md`. Rien à créer dans Authentik.
  - Flask : `brancher_mcp(app, nom="…")` puis `@mcp_requis` sur `/api/mcp`.
    TypeScript : `guichetMcp(req, "…")` en tête du routeur, `accesMcp(req)` dans `/api/mcp`.
    Ne pas réécrire l'OAuth, ne pas inventer de clé dans l'URL ni d'en-tête.
  - Serveur MCP sur `/api/mcp` uniquement. Chemins publics dans le hub :
    `/api/mcp$`, `/api/mcp/oauth/inscription`, `/api/mcp/oauth/jeton`,
    `/.well-known/oauth-protected-resource`, `/.well-known/oauth-authorization-server`.
    `/api/mcp/oauth/autoriser` et `/deconnecter` restent derrière Authentik.
  - `.env` : `PASSERELLE_URL_SITE=https://<site>.super-nono.cc`,
    `PASSERELLE_MCP_SECRET` (facultatif : vide = clé tirée de `PASSERELLE_CLE` et de l'adresse du site ; ne le demande pas à Noë), `PASSERELLE_MCP_POUR`
    (`admins` par défaut, `tous` ou un groupe), `PASSERELLE_MCP_FICHIER` (dossier sauvegardé).
  - Bouton « Déconnecter Claude » dans l'admin : `POST /api/mcp/oauth/deconnecter`.
  - Dans Claude : adresse `https://<site>.super-nono.cc/api/mcp`, Client ID et secret vides.
- **Comptes** : un compte local par e-mail, créé à la première visite (modèle :
  `exemple_comptes.py` du kit). Rôles et suspension dans le site ; qui peut
  **entrer** se règle dans le hub (« Réservé à certains groupes »), pas dans l'app.
- **Pages ouvertes à tous** (ex. salon de jeu par QR code, WebSocket) : chemins
  publics déclarés dans le hub, aucune lecture d'identité Authentik dessus,
  actions limitées, jamais d'action d'admin.
- **Appli sur l'écran d'accueil** : `/manifest.webmanifest`, icônes dans `/icones/`,
  `/apple-touch-icon.png` à la racine, entrée « Ajouter à l'écran d'accueil » dans
  Réglages. Le hub laisse toujours passer ces chemins sans connexion (le téléphone
  les lit sans cookie) : ne les déplace pas, sinon le raccourci prend l'icône de la
  page de connexion.
- Lien « Se déconnecter » : `/outpost.goauthentik.io/sign_out`.
  Lien « Mon compte » : `https://auth.super-nono.cc/if/user/`.
- Tout nouveau chemin public doit être ajouté dans le hub (Sites → le site →
  Chemins ouverts sans connexion) et signalé à Noë.
- Notifications : par le hub (`kit.notifier`, qui relaie à BotPanel), jamais Discord ni BotPanel en direct : le site n'a aucune adresse ni clé BotPanel.
- Dev local : `PASSERELLE_CLE` vide + `PASSERELLE_DEV_EMAIL=...` (+ `PASSERELLE_DEV_ADMIN=1`).
- Variables `.env` : `PASSERELLE_CLE`, `SERVICE_JETONS` (format `nom:jeton,nom2:jeton2`, jetons d'au moins 24 caractères).

Guides complets : `passerelle/docs/brancher-un-projet.md` et `passerelle/docs/mcp-oauth.md` du dépôt SuperNon0/site.

## Style

**La barre n'est jamais dessinée par le site** (Noë, 16/12/2026) : le site déclare ses pages avec `kit.menu(...)`,
le hub dessine toute la barre (menu de gauche, onglets du téléphone, « Plus », bas de barre). Mode d'emploi :
`passerelle/docs/barre-commune.md` du dépôt SuperNon0/site.

**Les scripts du site dans une fonction** (28/12/2026) : `(() => { … })();` autour de chaque fichier JavaScript, `commun.js` en
premier dans l'en-tête (sans `defer`), pas de `type="module"` ni de script venu d'ailleurs. Le hub peut alors changer de page
sans tout recharger (réglage de la fiche du site, éteint au départ) : les scripts repartent à chaque page, comme après un vrai
chargement. Sinon rien ne casse, la page se recharge normalement ; `Commun.pages.raison` dit pourquoi. Un lien qui doit toujours
tout recharger : `data-recharger`.

**Animations** : elles sont toutes dans le hub (`Anim.…`, `data-anim`), la plupart se posent seules. Le site n'en écrit aucune (ni `@keyframes`, ni bibliothèque). S'il en manque une, il la **demande au projet Hub**, qui l'ajoute pour tous les sites (Noë, 26/12/2026). Mode d'emploi : `passerelle/docs/animations.md`.

**Règle ferme de Noë (10/12/2026) : un site ne redéfinit JAMAIS l'interface commune.** Une modification faite
sur le hub doit changer tous les sites, sans prompt par site. Le style commun (Encre, servi par `/commun/v1/`) est
la base de chaque page ; le site ajoute **par-dessus**, jamais à la place :
- aucune règle CSS sur une classe commune seule (`.tabbar`, `.tab`, `.side`, `.side-it`, `.top`, `.pages`,
  `.feuille`, `.voile`, `.toasts`, `.toast`, `.q`, et les autres briques : `.btn`, `.carte`, `.liste-r`…) ;
- aucun jeton d'Encre redéfini (`--bg`, `--card`, `--pop`, `--line`, `--text`, `--accent`, `--ok`, `--prog`,
  `--danger`, `--warn`, `--glass`, `--tab-h`, `--tt`, polices…) ;
- aucun flou : celui de la barre du bas est réglé par Encre (pas de `backdrop-filter`
  dans un site).
Le site écrit ses propres composants avec ses propres classes (un préfixe à lui), avec les jetons d'Encre. Pour une
variante d'un élément commun : une classe à soi posée sur l'élément (`.feuille.bp-aide`), jamais une règle sur la
classe commune seule. S'il manque quelque chose dans Encre, on le demande à Noë : c'est ajouté au hub, pour tous.
Contrôlé tout seul par le hub : Vérification, point **B17**.
