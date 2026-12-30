# Les alertes de CookLog sur le téléphone de Noë

Écrit par le projet Hub le 30/12/2026, pour les projets RecipeLog, Monsieur cuisine et BotPanel. Rien n'est encore construit ni essayé en vrai.

**Chemin choisi par Noë** : robot → RecipeLog → hub → BotPanel → Discord, qui prévient sur son téléphone.
Le robot garde sa clé RecipeLog (`clk_…`) et **n'a aucune clé BotPanel**. Les réglages sont dans la partie CookLog de RecipeLog.
Le reste de la liaison est décrit dans `cooklog-principe-du-hub.md` (branche `claude/project-thread-421l60`), §7.

**Condition** : RecipeLog doit être entré dans le hub (`recipelog.super-nono.cc`), avec son agent. Sur `noe.recipelog.cc`, le site ne parle pas au hub :
les évènements peuvent aller dans l'historique, mais aucune alerte ne part.

## 1. Ce que le robot envoie (Monsieur cuisine)

```
POST https://<site RecipeLog>/api/cooklog/v1/evenements
Authorization: Bearer clk_…            droit « etat », déjà donné à la liaison

{"id": "3f0c…", "type": "fin", "plat": "Risotto", "recette": 128, "detail": "Cuisson de 18 min terminée",
 "quand": "2026-12-30T18:42:00Z", "ilYaS": 0}
```

| `type` | Champs utiles, en plus de `id`, `quand`, `ilYaS` | Alerte |
|---|---|---|
| `fin` | `plat`, `recette`, `detail`, `dureeS` | oui |
| `minuteur` | `nom` (plusieurs noms possibles : « Riz et œufs »), `detail` | oui |
| `temperature` | `plat`, `detail`, `voulueC`, `mesureeC` | oui |
| `arret` | `plat`, `raison`, `conseil` | oui |
| `annulee` | `plat`, `recette` | non, historique seulement |

- `id` : tiré au hasard une fois par évènement, gardé pour les nouveaux essais. Le même reçu deux fois ne compte qu'une fois.
- `ilYaS` : depuis combien de secondes c'est arrivé, compté avec l'horloge interne (`elapsedRealtime`). Le robot se croit en 1970 au démarrage :
  `quand` est absent tant que l'heure n'est pas réglée. Après un redémarrage, `ilYaS` ne peut plus être compté : il est absent aussi.
- Textes : 300 caractères au plus chacun, en français simple. Le robot n'écrit ni l'heure ni le titre : RecipeLog et BotPanel s'en chargent.

| Réponse | Que faire |
|---|---|
| 204 | Reçu, c'est fini (même si Noë a éteint cette alerte) |
| 400, 413 | Demande mal écrite : ne pas réessayer |
| 401, 403 | Clé coupée ou droit retiré : ne pas réessayer, le dire comme pour le reste de la liaison |
| 404 | RecipeLog pas encore à jour : ne pas réessayer |
| 429, 5xx, ou pas de réponse | Réessayer |

**Règles du robot**
- **Le son et l'écran du robot préviennent toujours.** Le téléphone est un plus, jamais une sécurité.
- L'envoi se fait dans un fil à part : il ne retarde ni ne bloque jamais la machine, surtout un arrêt de sécurité.
- Réessayer après 10 s, 1 min, 5 min, puis toutes les 5 min. Abandonner après 15 min, sauf `arret` : gardé 24 h sur le robot, même après un redémarrage.
- Une alerte par évènement. À la fin d'une recette, `fin` seule, pas aussi `minuteur`. Rien à chaque étape. Si Noë arrête lui-même : `annulee`.
- `temperature` : une fois par cuisson. Une erreur qui se répète : une seule fois. Minuteurs finis dans la même minute : un seul évènement.
- Home Assistant montre le robot (MQTT), mais n'envoie pas d'alerte pour ces évènements, sinon Noë est prévenu deux fois.

## 2. Ce que RecipeLog fait

Vu dans `claude/project-thread-sv4k2u` : la façade `hub/serveur.ts` a le kit, mais Next.js tourne dans **un autre processus**. Une route Next.js ne peut
donc pas appeler `kit.notifier(…)` directement.

1. **Route** `POST /api/cooklog/v1/evenements`, avec `robotDeLaRequete(req, "etat")` et `corpsJson(req, 8000)`. L'adresse est déjà ouverte (`/api/cooklog`).
   L'évènement est **enregistré d'abord** (table à part, `robotId` + `id` uniques), puis 204, sans attendre le hub. Un doublon répond aussi 204, sans
   nouvelle alerte. Cette table sert aussi à l'historique des cuissons.
2. **Passage à la façade** : une adresse interne de `serveur.ts`, posée avant le kit et hors des chemins publics, appelée sur `127.0.0.1` avec la clé
   `RECIPELOG_FRONT_CLE` (comparée à temps constant, sinon 404). Elle n'accepte que les cinq noms ci-dessous.
3. **Déclarer** dans `serveur.ts`, avant `kit.terminer()` : `kit.notification("cooklog_fin", "Cuisson terminée", { variables: {…}, message: … })`, puis pareil pour
   `cooklog_minuteur`, `cooklog_temperature`, `cooklog_arret`, `cooklog_essai`. Le kit ajoute `recipelog_` devant. Mêmes variables que dans les fiches du §3.
4. **Ajouter `"botpanel"`** aux `modules` de `passerelle.json` : il n'y est pas.
5. **Envoyer** avec `kit.notifier("cooklog_fin", {…})`. Il réessaie seul après 10 s, 1 min et 5 min, puis rend `[ok, message]` : le noter sur la ligne de
   l'évènement. Ces essais sont en mémoire : au démarrage, puis toutes les 5 min, reprendre les évènements enregistrés et pas partis, sans renvoyer
   un envoi encore en cours. Limites : 15 min, ou 24 h pour `arret`.
6. **Un évènement vieux de plus de 15 min** (`ilYaS`, ou `quand`) va dans l'historique sans alerte, sauf `arret`.
7. **`heure`** : heure de Paris, « 19 h 42 », calculée avec `quand`, sinon l'heure de réception moins `ilYaS`. Sans les deux : « heure inconnue » pour `arret`,
   et l'heure de réception pour les autres. `voulue` et `mesuree` : « 95 °C ». Envoyer un texte vide pour ce qui manque.

**Les réglages**, dans la page CookLog de RecipeLog (elle existe : `/settings/cooklog`), partie « Alertes sur mon téléphone » : un interrupteur par alerte (Fin de
cuisson, Minuteur, Température pas atteinte, Arrêt de sécurité), tous allumés au départ, et « Envoyer un essai ». L'essai utilise
`kit.notifier("cooklog_essai", {}, { attendre: true })` et montre la réponse. Explications dans des bulles « ? ». Pas encore dans le hub : la partie dit
« Disponible quand RecipeLog sera dans le hub ». Salon, texte et sonnerie se règlent dans BotPanel, pas ici.

## 3. Les 5 notifications (BotPanel)

Le hub n'accepte d'un site que des noms qui commencent par le sien : ici `recipelog_`. Les noms sont donc `recipelog_cooklog_…`, et **pas** `cooklog_…` comme dans la
première version de cette page. Aucune clé à créer : le hub a déjà la sienne. Ces noms ne se mélangent pas avec les `recipelog_…` du panel d'administration.

Le projet BotPanel les crée à partir de ces fiches. Salons et importance sont notre proposition, modifiable dans BotPanel. « important » mentionne Noë, pour
que ça sonne même si le salon est en sourdine. Aucun vert.

```json
{"format": "botpanel-notification/1", "slug": "recipelog_cooklog_fin", "title": "🍲 {var:plat|Ta cuisson} : c'est prêt", "message": "{var:detail}", "color": "#b9a7f0", "channel": "alertes", "destination": "thread", "thread_name": "CookLog", "importance": "important", "footer": "CookLog", "show_timestamp": true, "list_group": "CookLog", "fields": [{"name": "Heure", "value": "{var:heure|--}", "inline": true}]}
```
```json
{"format": "botpanel-notification/1", "slug": "recipelog_cooklog_minuteur", "title": "⏰ Minuteur terminé : {var:nom|sans nom}", "message": "{var:detail}", "color": "#b9a7f0", "channel": "alertes", "destination": "thread", "thread_name": "CookLog", "importance": "important", "footer": "CookLog", "show_timestamp": true, "list_group": "CookLog", "fields": [{"name": "Heure", "value": "{var:heure|--}", "inline": true}]}
```
```json
{"format": "botpanel-notification/1", "slug": "recipelog_cooklog_temperature", "title": "🌡️ {var:plat|Ta cuisson} : température pas atteinte", "message": "{var:detail}", "color": "#e8c547", "channel": "alertes", "destination": "thread", "thread_name": "CookLog", "importance": "normal", "footer": "CookLog", "show_timestamp": true, "list_group": "CookLog", "fields": [{"name": "Voulue", "value": "{var:voulue|--}", "inline": true}, {"name": "Mesurée", "value": "{var:mesuree|--}", "inline": true}, {"name": "Heure", "value": "{var:heure|--}", "inline": true}]}
```
```json
{"format": "botpanel-notification/1", "slug": "recipelog_cooklog_arret", "title": "🚨 Le robot s'est arrêté", "message": "{var:raison|Raison inconnue}", "color": "#ef4444", "channel": "urgences", "destination": "thread", "thread_name": "CookLog", "importance": "important", "footer": "CookLog", "show_timestamp": true, "list_group": "CookLog", "fields": [{"name": "Plat", "value": "{var:plat|--}", "inline": true}, {"name": "À faire", "value": "{var:conseil|Va voir le robot}", "inline": false}, {"name": "Heure", "value": "{var:heure|--}", "inline": true}]}
```
```json
{"format": "botpanel-notification/1", "slug": "recipelog_cooklog_essai", "title": "Essai de CookLog", "message": "Si tu lis ce message, les alertes du robot marchent.", "color": "#b9a7f0", "channel": "alertes", "destination": "thread", "thread_name": "CookLog", "importance": "normal", "footer": "CookLog", "show_timestamp": true, "list_group": "CookLog"}
```

## 4. Si quelque chose est arrêté

| Arrêté | Ce qui se passe |
|---|---|
| Internet, la Passerelle ou RecipeLog | Le robot garde l'évènement et réessaie (15 min, ou 24 h pour un arrêt) |
| Le hub seul | RecipeLog garde et réessaie |
| BotPanel | Le hub garde le message et l'envoie à son retour (24 h au plus). Il peut donc arriver tard : l'heure de l'évènement est dedans |
| Discord | BotPanel réessaie deux fois, puis le hub garde le message |
| Une notification pas créée dans BotPanel | Refusée tout de suite. « Envoyer un essai » le dit |
| Tout le serveur de la maison | Rien ne part. Le robot sonne quand même |
