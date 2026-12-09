# Prompt : BotPanel apprend à créer une notification par machine, et une commande « webhook »

À coller dans le projet **BotPanel** (dépôt SuperNon0/botpanel). Deux petits ajouts, pour le module à la carte
« BotPanel » de la Passerelle : le bouton « Créer dans BotPanel » des Paramètres de chaque site, et une commande
slash qui lance une action d'un site d'un coup.

---

Bonjour Claude. Deux ajouts à BotPanel, sans rien casser de ce qui existe. Réponds et écris en français simple.

## 1. Créer une notification par machine : `POST /api/integration/notifications`

La Passerelle (le hub de super-nono.cc) montre, pour chaque site, les notifications que ce site déclare : nom,
slug, variables, message proposé, boutons. Elle a un bouton « Créer dans BotPanel ». Aujourd'hui une
notification ne se crée que par une personne admin connectée (`/api/notifications`). Ajoute la même chose pour
les machines, dans `app/api/routes/integration.py` (déjà protégé par le garde de `app/api/server.py` : clé
`X-API-Key` de BotPanel ou jeton `SERVICE_JETONS` ; ne change pas ce garde).

- Corps reçu (JSON) :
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
- **Le salon** : si `channel_id` manque, prends un salon par défaut. Ajoute un réglage « Salon des notifications
  créées par la Passerelle » dans Paramètres → Intégrations (liste des salons, comme ailleurs). S'il est vide,
  réponds 422 avec un message clair : « Choisis le salon par défaut dans BotPanel → Paramètres → Intégrations ».
- **Si le slug existe déjà** : ne touche à rien (la personne a pu la retoucher à la main) et réponds 200
  `{"ok": true, "existe": true}`. Sinon crée-la et réponds 201 `{"ok": true, "id": …}`.
- Range-la dans un groupe de liste « Passerelle » (`list_group`), pour la retrouver facilement.
- Note l'appel dans le journal de BotPanel (source « passerelle »).
- Tests : création, slug déjà là (rien ne change), sans clé (401), salon par défaut absent (422), bouton webhook
  sans URL (422).

## 2. Une commande slash qui appelle un webhook

Les commandes slash ont aujourd'hui les actions `service`, `script`, `scene`, `notification`, `message`
(`ActionType` dans `app/db/models.py`). Ajoute l'action **`webhook`** :

- Champs : `url` (http:// ou https://) et des données JSON (comme `ha_data_json` des boutons), qui peuvent
  utiliser les options de la commande (`{var:nom_option}`).
- À l'appel : le même POST signé que les boutons webhook (`app/bot/webhooks.py`, `call_webhook` : en-têtes
  `X-BotPanel-Signature` et `X-BotPanel-Timestamp`, corps `{event, source, user, vars, data}` avec
  `event: "slash_command"`). Réutilise ce code, ne le recopie pas.
- La réponse `{"message": "…"}` du site s'affiche à la personne qui a tapé la commande (message éphémère) ;
  une erreur s'affiche aussi, en clair (« le site a répondu 404 »…).
- Dans la page des commandes : le choix « Webhook » avec les champs URL et données JSON, et une phrase d'aide :
  « Pour une action d'un site de la Passerelle : copie l'adresse et les données depuis Paramètres → BotPanel du
  site ».
- Tests : la commande appelle l'URL avec la bonne signature, la réponse du site est montrée.

## À la fin

- Mets à jour `docs/API.md` (la nouvelle adresse) et le journal des nouveautés de BotPanel.
- Donne-moi la liste de ce qui a changé et comment l'essayer.
