# CookLog : envoyer une alerte sur le téléphone de Noë

Réponse du projet Hub, 30/12/2026. Tirée du code et des réglages de la Passerelle et de BotPanel 2.11.0.
Rien n'est encore créé : ni la clé du robot, ni ses notifications. Aucun envoi d'essai n'a été fait.

## 1. Comment les notifications arrivent aujourd'hui

BotPanel (le site de Noë) les envoie dans son serveur Discord, et c'est l'appli Discord qui prévient sur son téléphone.
Les sites passent par le hub, qui les donne à BotPanel. Home Assistant et Proxmox appellent BotPanel directement, chacun avec sa clé.

Pour CookLog : oui, passez par ce service existant. Le relais du hub ne convient pas en l'état, il est réservé aux sites
qui ont l'agent du panel. Le plus simple est que le robot ait sa propre clé BotPanel, comme Home Assistant.
Rien à construire côté hub ni BotPanel. **C'est la solution retenue pour commencer (30/12) ; elle pourra changer plus tard.**
Jamais de Discord en direct, ni d'autre service.

**Si CookLog a plus tard son site dans le hub** (demande de Noë du 30/12, plan à part), les alertes pourront passer par ce site, puis
par le hub, comme celles des autres sites. Les noms `cooklog_…` et les variables resteront les mêmes : seules l'adresse et la clé
changeront. Rangez donc l'envoi dans une seule classe, et ne mettez l'adresse qu'à un seul endroit.

**Home Assistant** : le robot lui donne déjà son état (MQTT), et il a déjà sa clé BotPanel. Il peut donc prévenir pour autre chose, avec
des notifications créées elles aussi dans BotPanel. Mais les évènements du §5 partent du robot seul, sinon Noë serait
prévenu deux fois.

## 2. Envoyer une alerte

```
POST https://botpanel.super-nono.cc/api/notify
Authorization: Bearer <clé du robot>
Content-Type: application/json; charset=utf-8
User-Agent: CookLog/<version>

{"id": "cooklog_fin", "vars": {"plat": "Risotto", "detail": "Cuisson de 18 min terminée", "heure": "19 h 42"}}
```

- `id` : le nom de la notification, créée une fois dans BotPanel (§5). Titre, couleur, salon et sonnerie se règlent là-bas, sans toucher à l'appli.
- `vars` : des textes. Une variable absente reste vide.
- Cette adresse est ouverte sans connexion dans la Passerelle ; seule la clé fait entrer.
- Délai d'attente : 20 s (BotPanel réessaie lui-même deux fois si Discord ne répond pas).
- Ne suivez pas les redirections, pour ne jamais envoyer la clé ailleurs.

| Réponse | Sens | Que faire |
|---|---|---|
| 200 | Envoyée | Rien |
| 401 ou 403 | Clé absente, fausse, révoquée, ou sans le droit | Ne pas réessayer ; le dire dans les réglages |
| 404 | Notification pas créée dans BotPanel | Ne pas réessayer ; le dire dans les réglages |
| 422 | Demande mal écrite | Ne pas réessayer |
| 429 | Plus de 120 appels par minute | Réessayer après 1 min |
| 502, 503, 504, 52x, 530 | BotPanel, la Passerelle ou Discord ne répond pas | Réessayer (§4) |
| Redirection (302) | La demande a pris le chemin de connexion | Ne pas réessayer ; prévenir le projet Hub |

`Http.kt` ne sait faire que des GET : il faudra y ajouter le POST.

## 3. La clé du robot

Noë la crée, puis la saisit lui-même sur le robot :
1. BotPanel → Paramètres → Intégrations → Appareils connectés → Ajouter un appareil.
2. Nom « CookLog », droit **Notifications** seulement.
3. Copier la clé tout de suite : elle n'est montrée qu'une fois. Perdue : « ⋯ » → Régénérer.

Ce qu'elle permet : déclencher n'importe quelle notification déjà créée dans BotPanel, pas seulement celles de CookLog.
Sur le réseau de la maison, elle permet aussi de lire la liste de leurs noms. Elle ne permet ni d'en créer ou modifier, ni de lire
l'historique, ni de commander la maison. BotPanel ne sait pas encore limiter une clé aux seules notifications `cooklog_…`.
Noë peut la révoquer à tout moment sans toucher aux autres appareils.

Dans l'appli : un champ masqué dans les réglages, la clé dans les données privées, jamais dans le dépôt (il est public), un journal,
un export, un QR code ou l'éditeur web. Prévoir un interrupteur et un bouton « Envoyer un essai » (`cooklog_essai`).

## 4. Pas d'Internet, ou service arrêté

L'alerte ne part pas : ni BotPanel ni le hub ne la gardent pour le robot, c'est donc à l'appli de le faire. Règles :
- **Le son et l'écran du robot préviennent toujours**, quoi qu'il arrive. Le téléphone est un plus, jamais une sécurité.
- L'envoi se fait à part : il ne retarde ni ne bloque jamais la machine, surtout un arrêt de sécurité.
- Réessayer après 10 s, 1 min, puis 5 min.
- Abandonner une fin de cuisson, un minuteur ou une température après 15 min : l'alerte n'a plus d'intérêt.
- Garder un arrêt de sécurité 24 h, même après un redémarrage, et l'envoyer au retour du réseau. `heure` dit quand c'est arrivé.
- BotPanel ne reconnaît pas un doublon. Si la demande est partie mais que la réponse n'arrive pas, ne renvoyer que l'arrêt de sécurité.
- Le robot se croit en 1970 au démarrage : ne pas remplir `heure` tant que l'heure n'est pas réglée, et compter les délais avec
  l'horloge interne (`elapsedRealtime`).
- Si tout le serveur de la maison est arrêté, aucune alerte ne part.

## 5. Les notifications à créer dans BotPanel

L'appli n'en crée jamais. Le projet BotPanel les crée à partir de ces fiches ; Noë peut aussi les coller lui-même
(BotPanel → Notifications → Coller une config, une par une). Salons et importance sont notre proposition, modifiable dans BotPanel.
« important » mentionne Noë dans Discord, pour que ça sonne même si le salon est en sourdine.

```json
{"format": "botpanel-notification/1", "slug": "cooklog_fin", "title": "🍲 {var:plat|Ta cuisson} : c'est prêt", "message": "{var:detail}", "color": "#b9a7f0", "channel": "alertes", "destination": "thread", "thread_name": "CookLog", "importance": "important", "footer": "CookLog", "show_timestamp": true, "list_group": "CookLog", "fields": [{"name": "Heure", "value": "{var:heure|--}", "inline": true}]}
```
```json
{"format": "botpanel-notification/1", "slug": "cooklog_minuteur", "title": "⏰ Minuteur terminé : {var:nom|sans nom}", "message": "{var:detail}", "color": "#b9a7f0", "channel": "alertes", "destination": "thread", "thread_name": "CookLog", "importance": "important", "footer": "CookLog", "show_timestamp": true, "list_group": "CookLog", "fields": [{"name": "Heure", "value": "{var:heure|--}", "inline": true}]}
```
```json
{"format": "botpanel-notification/1", "slug": "cooklog_temperature", "title": "🌡️ {var:plat|Ta cuisson} : température pas atteinte", "message": "{var:detail}", "color": "#e8c547", "channel": "alertes", "destination": "thread", "thread_name": "CookLog", "importance": "normal", "footer": "CookLog", "show_timestamp": true, "list_group": "CookLog", "fields": [{"name": "Voulue", "value": "{var:voulue|--}", "inline": true}, {"name": "Mesurée", "value": "{var:mesuree|--}", "inline": true}, {"name": "Heure", "value": "{var:heure|--}", "inline": true}]}
```
```json
{"format": "botpanel-notification/1", "slug": "cooklog_arret", "title": "🚨 Le robot s'est arrêté", "message": "{var:raison|Raison inconnue}", "color": "#ef4444", "channel": "urgences", "destination": "thread", "thread_name": "CookLog", "importance": "important", "footer": "CookLog", "show_timestamp": true, "list_group": "CookLog", "fields": [{"name": "Plat", "value": "{var:plat|--}", "inline": true}, {"name": "À faire", "value": "{var:conseil|Va voir le robot}", "inline": false}, {"name": "Heure", "value": "{var:heure|--}", "inline": true}]}
```
```json
{"format": "botpanel-notification/1", "slug": "cooklog_essai", "title": "Essai de CookLog", "message": "Si tu lis ce message, les alertes du robot marchent.", "color": "#b9a7f0", "channel": "alertes", "destination": "thread", "thread_name": "CookLog", "importance": "normal", "footer": "CookLog", "show_timestamp": true, "list_group": "CookLog"}
```

## 6. Règles pour les textes et le nombre d'alertes

- Français simple, une phrase courte, le nom du plat d'abord. Pas de code d'erreur seul : ce qui s'est passé, puis quoi faire.
- Heures à l'heure de Paris, écrites « 19 h 42 ». Aucun vert dans les couleurs (règle de Noë).
- Une alerte par évènement. Pour la fin d'une recette, `cooklog_fin` seule, pas aussi `cooklog_minuteur`.
- Pas d'alerte à chaque étape, ni quand Noë arrête lui-même la cuisson.
- `cooklog_temperature` : une fois par cuisson au plus. Une même erreur qui se répète : une seule alerte.
- Plusieurs minuteurs finis dans la même minute : une seule alerte, avec leurs noms.
- La priorité haute (`cooklog_arret`) reste réservée à ce que Noë doit vraiment aller voir.
