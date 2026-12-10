# Prompt : BotPanel rejoint le panel de la Passerelle (API à clés par appareil, Home Assistant toujours connecté)

À coller dans le projet **BotPanel** (dépôt SuperNon0/botpanel). BotPanel est le premier vrai site du panel :
on essaie tout sur une branche à part avant de fusionner.

---

Bonjour Claude. Tu travailles sur **BotPanel** (dépôt SuperNon0/botpanel, FastAPI, Python, LXC Proxmox,
dossier `/opt/botpanel`, utilisateur `botpanel`, service systemd `botpanel`, port 8080). Réponds et écris en
français simple.

**Travaille uniquement sur une nouvelle branche `panel-passerelle`**, partie de `main`. Pousse-la, ouvre une
pull request en brouillon, et ne fusionne jamais toi-même : Noë va installer cette branche pour l'essayer.

Il y a deux chantiers, dans cet ordre. Lis d'abord `CLAUDE.md` du dépôt : ses règles de sécurité restent vraies,
sauf ce que ce prompt change explicitement.

## Ce qu'il faut savoir avant de commencer

La **Passerelle** (https://super-nono.cc, dépôt SuperNon0/site) gère tous les sites de Noë : connexion
(Authentik), mises à jour, sauvegardes, retour en arrière, maintenance, surveillance. Elle donne à chaque site
la même interface (thème Encre, page Paramètres, modules communs) grâce à un **kit** et à un **agent** (un
petit programme installé dans le LXC du site, qui reçoit les ordres du hub).

Décision de Noë pour BotPanel : **seul le hub est branché à BotPanel**, avec une seule clé. Les sites ne
parlent jamais à BotPanel : ils passent leurs notifications au hub, qui les envoie à BotPanel ; les boutons
Discord reviennent au hub (webhook signé), qui relaie au bon site. Côté BotPanel, il n'y a donc rien de
spécial à faire par site.

## Chantier 1 : une seule API, avec une clé par appareil

Aujourd'hui, une machine entre dans BotPanel de plusieurs façons : `/api/notify` (jeton `SERVICE_JETONS`
facultatif), `/api/integration/*` (une `X-API-Key` globale, ou `SERVICE_JETONS`), le MCP. On remplace tout ça
par des **clés par appareil**.

### 1.1 Les clés

- Nouvelle table `cles_api` : id, nom (« Passerelle », « Home Assistant », « Proxmox »…), empreinte SHA-256 de
  la clé, droits, créée le, dernier appel le, révoquée (oui/non).
- Une clé = 32 octets aléatoires (`secrets.token_urlsafe(32)`, 256 bits), préfixée `bp_`. Elle n'est
  **montrée qu'une fois**, au moment où on la crée ou la régénère ; ensuite seule l'empreinte est gardée.
  Comparaison à temps constant (`hmac.compare_digest` sur les empreintes). Jamais dans une adresse ni dans un
  journal (au plus les 6 premiers caractères).
- Trois droits simples, cochés à la création :
  - `notifications` : envoyer (`/api/notify`), lister et créer des notifications ;
  - `monitoring` : les adresses de monitoring ;
  - `integration` : Home Assistant et Proxmox (`/api/integration/state`, `/trigger`, `/proxmox/…`).
- La clé arrive par `Authorization: Bearer bp_…`. Accepte aussi `X-API-Key: bp_…` (Home Assistant l'envoie
  déjà ainsi).
- **Clé obligatoire partout**, même pour `/api/notify` et même sur le réseau local (fini l'accès sans clé ;
  retire `NOTIFY_JETON_REQUIS`, qui devient toujours vrai). Sans clé ou clé fausse : 401. Bonne clé sans le
  droit : 403.
- **Limite par clé** : 120 appels par minute ; au-delà, 429 avec un message clair. Note chaque appel (date,
  adresse, réponse) ; garde les 200 derniers par clé.
- **Reprise de l'existant**, pour ne rien casser au démarrage : si `INTEGRATION_API_KEY` ou des
  `SERVICE_JETONS` existent, crée une clé par valeur (nom « Ancienne clé (Home Assistant) », « Ancien jeton
  1 »…), avec tous les droits, en ne gardant que l'empreinte. Noë les régénérera ensuite.

### 1.2 L'écran « Appareils connectés »

Dans Paramètres → Intégrations (voir le chantier 2 pour la nouvelle page Paramètres) :

- Une ligne par clé : nom, état court (« Utilisée il y a 3 min », « Jamais utilisée », « Révoquée »), un
  « ? » qui donne les droits et les 10 derniers appels, et un menu « ⋯ » : Régénérer, Révoquer, Supprimer
  (avec confirmation).
- Un bouton « Ajouter un appareil » : nom + droits, puis la clé montrée une seule fois avec un bouton Copier.
- Un « ? » sur le titre : « La Passerelle a sa propre clé : c'est par elle que passent tous les sites. Home
  Assistant et Proxmox ont chacun la leur. »

### 1.3 Créer une notification par machine : `POST /api/integration/notifications`

Droit `notifications`. La Passerelle montre, pour chaque site, les notifications qu'il déclare, avec un bouton
« Créer dans BotPanel ».

- Corps reçu :
  ```json
  {"slug": "essai_tache_ajoutee", "title": "Nouvelle tâche",
   "message": "📝 **{var:titre}** pour {var:pour} (tâche n° {var:id})",
   "buttons": [{"label": "Marquer faite", "style": "primary", "action": "webhook",
                "url": "https://super-nono.cc/api/botpanel/action/essai/tache_faite",
                "ha_data_json": "{\"id\": \"{var:id}\"}"}],
   "channel_id": null}
  ```
- Valide avec les modèles existants (`NotificationIn`, `NotificationButton` de `app/db/models.py`) : même slug
  (`^[a-z0-9_]+$`), mêmes limites, boutons validés pareil.
- Si `channel_id` manque, prends le **salon par défaut des notifications de la Passerelle** : un nouveau
  réglage dans Intégrations (liste des salons, comme ailleurs). S'il est vide : 422, « Choisis le salon par
  défaut dans BotPanel → Paramètres → Intégrations ».
- Si le slug existe déjà : ne touche à rien (Noë a pu la retoucher) et réponds 200 `{"ok": true, "existe":
  true}`. Sinon crée-la et réponds 201 `{"ok": true, "id": …}`.
- Range-la dans le groupe de liste « Passerelle » (`list_group`). Note l'appel dans le journal (source
  « passerelle »).
- `GET /api/integration/notifications` (la liste des slugs) existe déjà : garde-la, avec le droit
  `notifications`.

### 1.4 Une commande slash qui appelle un webhook

Ajoute l'action **`webhook`** aux commandes slash (`ActionType` de `app/db/models.py`) :

- Champs : `url` (http:// ou https://) et des données JSON (comme `ha_data_json` des boutons), qui peuvent
  utiliser les options de la commande (`{var:nom_option}`).
- À l'appel : le même POST signé que les boutons webhook (`app/bot/webhooks.py`, `call_webhook` :
  `X-BotPanel-Signature`, `X-BotPanel-Timestamp`, corps `{event, source, user, vars, data}` avec `event:
  "slash_command"`). Réutilise ce code, ne le recopie pas.
- La réponse `{"message": "…"}` du site s'affiche à la personne (message éphémère) ; une erreur aussi, en
  clair (« le site a répondu 404 »).
- Dans la page des commandes : le choix « Webhook » avec les champs URL et données, et un « ? » : « Pour une
  action d'un site de la Passerelle : copie l'adresse et les données depuis Paramètres → BotPanel du site ».

### 1.5 L'intégration Home Assistant reste toujours connectée

Le dépôt a une intégration Home Assistant (`custom_components/botpanel/`, installée par HACS) et un exemple de
`rest_command` (`deploy/homeassistant_rest_command.yaml`). Home Assistant doit rester connecté à BotPanel
avec les nouvelles clés. Refaire la connexion une fois, c'est permis ; ensuite, plus de coupure.

- **Aucune coupure au passage** : grâce à la reprise de `INTEGRATION_API_KEY` (1.1), la clé que Home Assistant
  a déjà marche encore le jour de la mise à jour, sans rien toucher.
- `api.py` : envoie la clé dans `Authorization: Bearer …` **et** `X-API-Key` (les deux sont acceptés). 401
  (clé fausse ou révoquée) → lève `ConfigEntryAuthFailed` pour que Home Assistant ouvre tout seul sa fenêtre
  « Reconnecter » ; 403 → message clair « cette clé n'a pas le droit … (BotPanel → Appareils connectés) » ;
  429 → on réessaie au tour suivant, sans erreur rouge.
- `config_flow.py` : ajoute `async_step_reauth` / `async_step_reauth_confirm` (ne redemande que la clé) et
  `async_step_reconfigure` (changer l'adresse ou la clé sans supprimer l'intégration). La clé est vérifiée
  par `/api/integration/ping` avant d'être gardée ; un « ? » (description du champ) dit où la créer : « BotPanel
  → Paramètres → Intégrations → Appareils connectés → Ajouter un appareil « Home Assistant », droits
  notifications et integration ».
- `/api/integration/ping` répond aussi le nom de la clé et ses droits ; l'intégration montre un capteur de
  diagnostic « Clé BotPanel » (nom, droits) pour voir d'un coup d'œil laquelle est utilisée.
- Textes (`strings.json`, `translations/fr.json` et `en.json`) pour la reconnexion ; version de
  `manifest.json` augmentée (1.3.0) pour que HACS propose la mise à jour ; `GUIDE.md` mis à jour (créer la clé,
  la coller, que faire si Home Assistant demande de se reconnecter).
- `deploy/homeassistant_rest_command.yaml` : ajoute l'en-tête `Authorization: "Bearer !secret botpanel_cle"`
  (et `botpanel_cle: bp_…` dans `secrets.yaml`), puisque `/api/notify` demande maintenant une clé.
- Tests : la reconnexion est proposée sur 401, la nouvelle clé est vérifiée puis gardée, les en-têtes sont
  envoyés.

### 1.6 Ce qui ne change pas

- Les webhooks sortants signés (boutons) restent tels quels : la Passerelle vérifie déjà leur signature.
- BotPanel envoie lui-même vers Discord : c'est lui le service de notifications.
- Le hub appelle BotPanel par son adresse locale (http://192.168.0.170:8080). Rien n'a besoin d'être ouvert
  sur internet pour ces adresses machine.

Tests (pytest) : sans clé → 401 sur `/api/notify` et `/api/integration/*` ; clé révoquée → 401 ; clé sans le
droit → 403 ; la 121e requête de la minute → 429 ; la clé n'est jamais gardée en clair (lis la base) ;
reprise de `INTEGRATION_API_KEY` ; création de notification (créée, déjà là, salon absent → 422, bouton
webhook sans URL → 422) ; la commande webhook appelle l'URL avec la bonne signature.

## Chantier 2 : BotPanel rejoint le panel de la Passerelle

### 2.1 Récupère le kit

```bash
mkdir -p app/passerelle_kit && cd app/passerelle_kit
for f in passerelle_kit.py passerelle_auth.py LISEZMOI.md cas.json; do curl -fsSLO https://super-nono.cc/kit/python/$f; done
```

Si l'adresse ne répond pas, demande les fichiers à Noë (ils sont dans le dépôt SuperNon0/site, branche
`claude/project-thread-8luml2`, dossier `passerelle/kits/python/`, et `passerelle/hub/hub/static/kit/` pour
`passerelle_auth.py`). Exemple complet d'un site : `passerelle/site-essai/python/app.py` du même dépôt.
**Ne modifie pas les fichiers du kit** : s'il manque quelque chose, dis-le à Noë. Lis le `LISEZMOI.md` en
entier avant de coder.

Remplace `app/passerelle_auth.py` par la nouvelle version du kit : elle sait lire la clé propre au site dans
`site.json` (écrit par l'agent). L'identité ne se lit toujours **que** par `passerelle_auth` : un en-tête
`X-Authentik-*` n'est cru que si `X-Passerelle-Cle` est une clé acceptée (`cles_acceptees()` : celle de
`site.json`, sinon `PASSERELLE_CLE`). Ne jamais affaiblir ce contrôle. `tests/test_access_regressions.py`
doit continuer de passer.

### 2.2 Branche le kit dans FastAPI

Le kit est écrit pour Flask. BotPanel reste en FastAPI ; fais comme dit le LISEZMOI (« Notes FastAPI ») :

- Une petite appli Flask qui ne porte **que** le kit : `kit = Kit(flask_kit, id="botpanel", nom="BotPanel",
  donnees="data", identite="seul")` (BotPanel est pour Noë seul, réservé aux admins).
- Déclare d'abord toutes les routes FastAPI, puis monte la Flask **en dernier**, à la racine :
  `app.mount("/", WSGIMiddleware(flask_kit))` avec `from a2wsgi import WSGIMiddleware` (ajoute `a2wsgi` à
  `requirements.txt`).
- Les adresses communes passent ainsi par le kit : `/parametres` (et `/reglages` qui y renvoie),
  `/commun/v1/…`, `/manifest.webmanifest`, les icônes, `/sw.js`, `/sante`, `/statut`, `/api/commun/…`,
  `/api/mcp` et son guichet OAuth. Retire les routes FastAPI qui faisaient la même chose, sinon elles passent
  avant le kit.
- Le garde `_auth_guard` laisse passer ces adresses communes vers le kit, qui fait son propre contrôle.
- Le code du kit tourne dans un fil à part (WSGI). Pour appeler le code asynchrone de BotPanel depuis le kit
  (réglages, export, outils Claude), garde la boucle principale au démarrage et passe par
  `asyncio.run_coroutine_threadsafe(coro, boucle).result(timeout=20)`. Une seule petite fonction pour ça.

### 2.3 Ajoute `passerelle.json` à la racine du dépôt

```json
{
  "format": 1,
  "nom": "BotPanel",
  "langage": "python",
  "utilisateur": "botpanel",
  "service": {"type": "systemd", "nom": "botpanel"},
  "installer": [".venv/bin/pip install --quiet -r requirements.txt"],
  "sante": "http://127.0.0.1:8080/sante",
  "sauvegarde": {"chemins": ["data/"], "exclure": []},
  "modules": ["parametres", "apparence", "identite", "compte", "ecran_accueil", "donnees", "maj", "version", "journal", "statut", "aide", "maintenance", "mcp"],
  "nouveautes": "nouveautes.json",
  "idees": "docs/V2-ROADMAP.md"
}
```

Adapte `installer` si BotPanel s'installe autrement (rappel : `audioop-lts` ne s'installe pas avant Python
3.13). Le `.env` reste où il est : l'agent n'y touche jamais.

### 2.4 Retire ce qui fait doublon avec la Passerelle

Le panel fait désormais ces choses pour tous les sites de la même façon. Retire-les de BotPanel :

- **La mise à jour maison** : la carte « Mise à jour » de Général (bouton, barre de progression, journal),
  ses routes, `deploy/update.sh`, et les outils Claude `check_update`, `update_site`, `rollback_site`,
  `restart_site`. À la place : la section commune Mise à jour du kit (le site se met à jour depuis ses
  propres Paramètres ou depuis le panel, par l'agent, avec sauvegarde avant et retour tout seul si ça ne
  redémarre pas) et l'outil Claude commun `site` du kit (`etat`, `journal`, `verifier`, `mettre_a_jour`,
  `revenir`).
- **La sauvegarde maison** (Paramètres → Sauvegarde, export/import) : branche-la sur « Mes données » du kit
  (`kit.donnees(exporter, importer)`), au format commun `botpanel-export/1`, en reprenant ce que fait l'export
  actuel. Garde la lecture des anciens fichiers d'export à l'import.
- **Apparence, Mon compte, Sur le téléphone, Comptes** : ce sont des sections communes du kit. Supprime les
  sections de BotPanel. Les personnes se gèrent dans Authentik (groupe « authentik Admins »).
- **Claude (MCP)** : le module commun « Claude (MCP) » du kit (bouton « Se connecter à Claude », ce que Claude
  peut faire rangé en Lire / Modifier / Supprimer, bouton rouge « Déconnecter Claude »). Porte chaque outil
  MCP de BotPanel en `@kit.outil(nom, description, …, genre="lire"|"modifier"|"supprimer", titre="…")`, mêmes
  noms et mêmes paramètres, pour que Claude ne voie aucune différence. Garde la règle actuelle : confirmation
  `confirm="OUI"` avant une suppression.
- **Le thème** : la copie d'Encre (`design-encre/`, `app/web/static/encre/`) laisse la place à l'interface
  commune servie par le kit. Chaque page HTML met dans son `<head>`, comme l'exemple :
  `<link rel="stylesheet" href="/commun/v1/commun.css?v=…">` et `<script src="/commun/v1/commun.js?v=…"></script>`.
  `botpanel.css` garde ce qui est propre à BotPanel. Le menu de gauche et la barre du bas sur téléphone
  restent ceux de BotPanel.

### 2.5 La page Paramètres

`/parametres` est la page commune du kit. BotPanel y déclare ses propres sections :

- **Général** : l'adresse de la page d'accueil, en `Reglage(...)` (une ligne par réglage).
- **Couleurs**, **Channels Discord**, **Intégrations** (avec « Appareils connectés » et le salon par défaut de
  la Passerelle) : des sections `libre=True`, dessinées par le JavaScript de BotPanel avec
  `Commun.section(id, dessiner)` (voir le LISEZMOI), en reprenant ce qui existe.

### 2.6 Règles de l'interface (Noë y tient beaucoup)

- **Toute explication va dans un « ? »** (bulle d'aide : `<button type="button" class="q" data-t="Titre"
  data-d="Texte">?</button>`), jamais en texte affiché sous un élément : descriptions, variables, adresses,
  détails techniques. Un écran = un titre, un état court, un « ? », et les boutons rangés (un bouton principal
  au plus, le reste dans un menu « ⋯ » avec `Encre.menu`).
- Le thème Encre tel quel : aucun vert, pas d'effet verre ; un peu de flou permis pour UNE seule chose.
- Jamais `alert()`, `confirm()`, `prompt()` : `Encre.toast`, `Encre.confirmer`, `Encre.demander`.
- Les messages envoyés sur Discord peuvent avoir des emoji ; l'interface du site, non.
- Textes en français simple.

### 2.7 Nouveautés et idées

- `nouveautes.json` à la racine : la liste des versions, la plus récente d'abord
  (`[{"version": "2.0.0", "date": "2026-12-10", "titre": "…", "points": ["…"]}]`), en français simple. La
  première entrée décrit ce chantier.
- Les idées pour plus tard restent dans `docs/V2-ROADMAP.md` (une par ligne « - … »).

## Vérifie, puis livre

- Lance BotPanel en local avec `PASSERELLE_DEV_EMAIL=moi@exemple.fr PASSERELLE_DEV_ADMIN=1` et ouvre
  `/parametres`, `/sante`, `/statut`, `/api/commun/contrat`, `/commun/v1/manifeste.json`.
- Un appel avec de faux en-têtes `X-Authentik-Email` sans la bonne clé est refusé (401).
- Tous les tests passent (`pytest`), les nouveaux compris.
- Mets à jour `README.md`, `custom_components/botpanel/GUIDE.md`, `docs/API.md` (clés, droits, limite, nouvelles adresses), `docs/CONNEXION.md`,
  `.env.example` et `CLAUDE.md` (le kit, l'agent, la mise à jour par le panel, les clés par appareil).
- Pousse la branche `panel-passerelle`, ouvre une pull request en **brouillon**, et donne à Noë la liste de ce
  qui a changé, en phrases simples. Ne fusionne pas.

## Pour Noë, après (ne rien faire de ça toi-même)

1. Dans la Passerelle : Panel → BotPanel → onglet Clé → brancher l'agent, en mettant la branche
   `panel-passerelle` ; coller la commande donnée dans le LXC de BotPanel. L'agent installe la branche.
2. Dans BotPanel : Paramètres → Intégrations → Appareils connectés → « Ajouter un appareil » nommé
   « Passerelle », avec tous les droits ; copier la clé dans la Passerelle (Paramètres → Notifications → Régler →
   Clé de l’appareil).
3. Home Assistant : mettre à jour l'intégration BotPanel dans HACS, puis redémarrer HA (elle marche encore
   avec l'ancienne clé). Dans BotPanel, ajouter un appareil « Home Assistant » (droits notifications et
   integration), puis révoquer l'ancienne clé : HA affiche « Reconnecter » sur l'intégration BotPanel ; y
   coller la nouvelle clé. Si un `rest_command` appelle `/api/notify`, ajouter la clé dans `secrets.yaml`.
4. Essayer : Paramètres → Mise à jour de BotPanel, depuis BotPanel lui-même puis depuis le panel.
