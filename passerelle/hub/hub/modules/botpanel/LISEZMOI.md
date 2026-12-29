# Module « botpanel » (à la carte, modules qui se parlent, brique 3)

Les notifications et les actions BotPanel que chaque site déclare avec son kit. Le hub est le seul à parler
à BotPanel : aucun site n'a d'adresse ni de secret BotPanel.

- **Déclarer** (côté site) : `kit.notification(slug, titre, variables={…}, sur="tache.ajoute", message=…,
  boutons=[("Marquer faite", "tache_faite")])` et `@kit.action("tache_faite", "Marquer la tâche faite",
  donnees={"id": "Numéro"})` (Node : `kit.notification(slug, titre, {…})`, `kit.action(nom, titre, donnees, f)`).
  Le slug complet commence par le nom du site : `essai_tache_ajoutee`.
  `champs=[("Pour", "{var:pour}"), ("Détail", "{var:texte}", False)]` : les champs de l'embed Discord (nom, valeur,
  en ligne ; en ligne par défaut), montrés dans « Exemple ».
- **Boutons des alertes du panel** (hub) : liens (`{var:lien}` = le site, `{var:fiche}` = sa fiche dans le panel) et
  webhooks signés `POST /api/botpanel/panel/<action>` avec `{"site": "{var:site_id}"}` → ordre pour l'agent, liste
  fermée `ACTIONS_PANEL` (redemarrer, mettre_a_jour, revenir, sauvegarder).
- **Panne de la Passerelle** : BotPanel la surveille, puis `POST /api/botpanel/passerelle` (signé, `{"debut", "fin"}`)
  la range dans l'historique des alertes.
- **Envoyer** : `sur=` l'envoie à chaque événement ; sinon `kit.notifier(slug, **variables)`. Le kit appelle
  `POST /api/site/v1/botpanel/notifier` (jeton du site) ; le hub vérifie le préfixe, que le module est allumé,
  30 envois par minute au plus, puis appelle BotPanel `/api/notify`.
- **Rien ne se perd** (27/12/2026) : BotPanel ne répond pas → la notification attend dans `botpanel_attente` et repart chaque
  minute, dans l'ordre (24 h et 200 par site au plus). Le hub ne répond pas → le kit 1.5.0 la renvoie après 10 s, 1 min et 5 min ;
  sa `cle` évite un envoi en double (`botpanel_recues`). Refusée par BotPanel : 422, rien n'est renvoyé.
- **Voir** : Paramètres → BotPanel du site (et l'onglet Paramètres de sa fiche dans le panel), dessiné par
  `Commun.botpanel` (interface commune) : slug, variables, message proposé, boutons, « Dans BotPanel » ou
  « À créer », et les boutons Exemple (aperçu façon Discord + chaque champ à copier), Copier pour BotPanel (JSON `botpanel-notification/1`, à coller dans BotPanel → « Coller une config »), Envoyer un essai ; le hub ne crée jamais de notification dans BotPanel (décision de Noë du 10/12/2026 : il les crée lui-même). Les notifications du hub
  lui-même sont décrites pareil dans Paramètres → Notifications (modèle de référence).
- **Savoir si elle existe / créer** : `GET /api/integration/notifications` et `POST /api/integration/notifications`
  de BotPanel, avec la clé API (`BOTPANEL_JETON`, Paramètres → Notifications → Régler). La création demande une version de
  BotPanel qui l'accepte (prompt `passerelle/prompts/botpanel-rejoint-le-panel.md`) ; sinon le hub le dit.
- **Actions** : un bouton webhook ou une commande BotPanel appelle
  `POST /api/botpanel/action/<site>/<action>` (chemin ouvert dans Authentik). Le hub vérifie la signature HMAC
  (`BOTPANEL_WEBHOOK_SECRET`, comme Accepter / Refuser), trouve le site, puis appelle
  `POST /api/commun/botpanel/action/<action>` sur son adresse locale avec le jeton du site. La réponse
  `{message}` s'affiche dans Discord, l'action est notée dans le Journal du hub et dans les événements du site.
- Pas d'interrupteur dans le panel (17/12/2026) : un site a BotPanel s'il l'annonce (choix fait à sa création, `docs/modules-nouveau-site.md`).
