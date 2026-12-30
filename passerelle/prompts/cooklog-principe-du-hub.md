# Le principe du hub, pour le projet CookLog (Monsieur cuisine)

À donner au projet **Monsieur cuisine** (dépôt `SuperNon0/CookLog`). Écrit le 30/12/2026 par le projet Hub, après lecture du code de
CookLog (`claude/style-encre`), de RecipeLog (`claude/project-thread-sv4k2u`) et du hub. Rien n'est encore construit ni créé.

Demande de Noë : CookLog, RecipeLog et le hub marchent ensemble, « un peu comme un seul projet », avec la même allure partout, un suivi du
robot et des messages sur Discord. Réponds et écris en français simple.

Noë a donné carte blanche au projet Hub le 30/12 pour s'arranger avec vous et RecipeLog. Les choix ci-dessous sont donc les nôtres, et il peut
les changer. Une remarque sur l'un d'eux ? Dis-le-nous avant de coder.

## 1. Ce que Noë a déjà

| Pièce | Rôle | Où |
|---|---|---|
| **Le hub** (« la Passerelle ») | La porte d'entrée de tous ses sites, et le panneau qui les gère | https://super-nono.cc, dépôt public `SuperNon0/site`, dossier `passerelle/` |
| **Authentik** | La connexion, une seule fois pour tous les sites. Un site n'a jamais sa page de connexion | dans la Passerelle |
| **BotPanel** | Écrit tous les messages Discord de Noë (plus de 80 notifications) : c'est son système d'alertes | https://botpanel.super-nono.cc |
| **RecipeLog** | Ses recettes, dont le dossier CookLog. Son instance à lui rejoint le hub en ce moment | aujourd'hui `noe.recipelog.cc`, bientôt `recipelog.super-nono.cc` |
| **Home Assistant** | La maison. Il envoie déjà ses alertes par BotPanel | chez Noë |
| **FuelLog, Ciné, Multi-outils, Jeux…** | Ses autres sites, déjà derrière le hub | `*.super-nono.cc` |

## 2. Comment un site travaille avec le hub

C'est ce que fait FuelLog, que Noë donne en exemple. Un site du hub a :

- son conteneur sur le serveur de la maison, avec son code pris sur GitHub ;
- un **kit** (Python ou Node) qui donne Paramètres, connexion, version, journal des erreurs, notifications ;
- un **agent**, petit programme qui met à jour le site, le redémarre ou revient en arrière quand Noë appuie dans le hub ;
- la **barre et le style du hub** : quand le hub change, tous les sites changent seuls.

Multi-outils a en plus un **logiciel** sur PC, et un site. CookLog lui ressemble : une appli dans un appareil, et un site qui parle pour elle.

**CookLog lui-même n'est pas un site.** C'est une appli Android : pas de kit, pas d'agent (il existe pour Linux et Windows seulement). Elle
suit donc les mêmes règles, et passe par un site pour parler au hub.

## 3. Le plan : RecipeLog est la porte du robot

```
Robot (CookLog)  ──►  RecipeLog  ──►  hub  ──►  BotPanel  ──►  Discord (téléphone de Noë)
      │                recettes, suivi, historique
      └──►  Home Assistant (MQTT) : affichage dans la maison, automatisations
```

Pourquoi RecipeLog, et pas un nouveau site : **la liaison existe déjà des deux côtés.** Vous avez `RecipeLogLink.kt` et `RlClient.kt`, RecipeLog
a `/api/cooklog/v1` (QR code, recettes, état du robot, ordres) et une page qui montre le robot en direct. Un site CookLog à part referait
tout ça une deuxième fois. Le robot garde une seule liaison et une seule clé.

| Qui | Fait quoi |
|---|---|
| **CookLog** | Cuisiner, la sécurité, marcher sans Internet, envoyer son état et ses évènements |
| **RecipeLog** | Les recettes, la page du robot, l'historique des cuissons, donner les évènements au hub |
| **Hub** | La connexion, le style, faire suivre les notifications à BotPanel, mettre RecipeLog à jour |
| **BotPanel** | Le texte, le salon et la sonnerie de chaque message Discord |
| **Home Assistant** | Montrer le robot dans la maison ; lumières, voix… jamais une deuxième alerte pour la même chose |

## 4. Les notifications : par BotPanel, pas par Home Assistant

Noë veut recevoir les alertes du robot sur Discord. Toutes passent par BotPanel. **Oublie l'exemple `notify.notify` de
`docs/HOME-ASSISTANT.md`.**

Règles de Noë, valables pour tous ses projets :
- jamais de Discord en direct, ni d'autre service de messages ;
- une appli ou un site **ne crée jamais** une notification dans BotPanel : elle s'en sert par son nom. C'est le projet BotPanel qui les crée,
  après l'accord de Noë, à partir de nos fiches ;
- salon « urgences » : seulement ce que Noë doit aller voir tout de suite. « Alertes » : un problème, ou quelque chose qu'il attend.
  « Passif » : comme un journal.

**Le détail (évènements, textes, nouveaux essais, réponses, fiches) est déjà écrit :**
[`cooklog-alertes-telephone.md`](https://github.com/SuperNon0/site/blob/claude/project-thread-9g8ctp/passerelle/prompts/cooklog-alertes-telephone.md).
Il décrit le chemin qui marche sans rien construire : le robot appelle BotPanel avec sa propre clé. C'est le chemin pour commencer.

Quand RecipeLog sera dans le hub, les alertes pourront passer par lui. Voici ce qui change alors :

| | Directement (possible tout de suite) | Par RecipeLog (ensuite) |
|---|---|---|
| Adresse | `botpanel.super-nono.cc/api/notify` | `<site RecipeLog>/api/cooklog/v1/evenements` (à créer, voir §7) |
| Clé | une clé BotPanel saisie sur le robot | la clé `clk_…` que le robot a déjà |
| Nom | `cooklog_fin` | `recipelog_cooklog_fin` : le hub oblige un site à commencer par son nom. RecipeLog l'ajoute, le robot n'en sait rien |
| BotPanel arrêté | l'appli réessaie | le hub garde le message et le renvoie, 24 h au plus |

Prépare donc **une seule classe d'envoi**, avec l'évènement (`fin`, `minuteur`, `temperature`, `arret`) d'un côté et le chemin de l'autre. Un seul
chemin à la fois, sinon Noë est prévenu deux fois.

## 5. Home Assistant

Votre envoi MQTT est bon et reste tel quel : lecture seule, capteurs trouvés tout seuls. Il sert à **montrer** le robot et à lancer des
automatisations (« la cuisson finit, allume la cuisine »). Vu le 30/12 : Home Assistant n'a encore aucune entité `camybrith` ni
`cooklog`, donc ce n'est pas branché chez Noë. À régler avec lui sur le robot : Réglages → Home Assistant.

Si Noë veut une alerte de plus faite par Home Assistant, elle passe aussi par BotPanel (Home Assistant y est déjà relié), et seulement pour
un évènement que le robot n'envoie pas. Fin de cuisson, minuteur, température et arrêt partent toujours du robot.

## 6. Ce que CookLog reprend du hub

- **Le style** : déjà prêt pour Android, avec le logo, les animations et les règles, dans `passerelle/style-android/`
  ([branche](https://github.com/SuperNon0/site/tree/claude/project-thread-hqjps2/passerelle/style-android)). Une animation, une icône ou une couleur
  qui manque se demande au projet Hub. Aucun vert (reste à voir avec Noë : la lumière verte de la molette).
- **La couleur et le thème de Noë** : il les choisit une fois et tous ses sites suivent. Vos noms sont déjà les mêmes (`lavande`, `or`,
  `ambre`, `corail`, `rose`). RecipeLog les donnera au robot (§7). Un réglage « Suivre mes sites », avec le choix sur place toujours
  possible. Le thème « auto » du robot garde ses heures à lui.
- **Les mêmes mots** : Paramètres (et pas Réglages), Apparence, Mise à jour, Quoi de neuf, Mes données, Journal des erreurs, Aide.
- **Les explications dans une bulle « ? »**, jamais en texte sur la page. Une consigne de sécurité, elle, reste visible.
- **Les versions** : trois nombres. +0.1.0 pour une nouveauté, +0.0.1 pour une correction, jamais deux envois avec le même numéro. Une liste « Quoi de
  neuf » en français simple, à lire avant d'installer.
- **Les secrets** : jamais dans le dépôt, qui est public, ni dans un journal, un export ou un QR code.

**Les mises à jour de l'appli.** Elles restent comme aujourd'hui : GitHub, puis Noë accepte **sur le robot**. Le hub ne peut pas installer une
appli Android, et une mise à jour pendant une cuisson serait dangereuse. En revanche, la page du robot dans RecipeLog peut dire « CookLog 1.7.0,
la 1.8.0 est sortie ». Votre code est toujours en branche ; `main` est encore l'appli d'origine : le hub ne suit rien tant qu'il n'y a pas de
version publiée sur `SuperNon0/CookLog`.

## 7. Ce qu'il faut ajouter à la liaison

Le contrat actuel (`/api/cooklog/v1`) ne change pas. Trois ajouts, facultatifs : un ancien robot ou un ancien site continue de marcher.

**a. Les évènements.** L'état envoyé toutes les 5 s ne suffit pas : « cuisson » puis « repos » peut vouloir dire fini, ou arrêté par Noë. Seul le robot le
sait, donc il le dit :

```
POST /api/cooklog/v1/evenements      Authorization: Bearer clk_…      droit « etat »
{"id": "3f0c…", "type": "fin", "plat": "Risotto", "recette": 128, "detail": "Cuisson de 18 min terminée",
 "dureeS": 1080, "voulueC": 95, "mesureeC": 94, "quand": "2026-12-30T18:42:00Z"}
```
- `type` : `fin`, `minuteur`, `temperature`, `arret`, ou `annulee` (historique seulement, aucune alerte).
- `id` : tiré au hasard par le robot. Le même envoyé deux fois ne compte qu'une fois, donc le robot peut réessayer sans crainte.
- Réponse : 204. Un 404 veut dire « site pas encore à jour » : ne pas réessayer. Les autres règles d'essai sont celles du texte des alertes.
- `quand` absent si l'heure du robot n'est pas réglée.

**b. L'historique des cuissons**, dans RecipeLog, fait avec ces évènements : quel plat, quand, combien de temps, bien fini ou non.

**c. L'apparence et la version**, dans la réponse de `GET /moi`, que le robot lit déjà à chaque synchronisation :

```
"apparence": {"accent": "lavande", "theme": "sombre"},      theme : auto, clair ou sombre
"cooklog": {"derniere": "1.8.0"}
```
Absent ou inconnu : le robot garde ses réglages.

**Le changement d'adresse.** RecipeLog passe de `noe.recipelog.cc` à `recipelog.super-nono.cc`. Le robot ne suit pas les redirections (à garder), et sa clé
est copiée avec les données. Le plus simple : Noë refait la liaison par QR code sur la nouvelle adresse ; les recettes sont alors
rechargées. **À corriger chez vous avant** : `RlStore.useSite()` efface les brouillons du robot (`drafts`) dès que le site change, sans prévenir.
Gardez-les, ou refusez de changer de site tant qu'il en reste.
L'ancien robot se coupe ensuite dans RecipeLog.

**La sécurité ne bouge pas.** C'est toujours le robot qui appelle. Ni le hub, ni BotPanel, ni Home Assistant ne démarrent le moteur ou la chauffe. Un
bouton sur Discord, si Noë en veut un jour, ne fera qu'ouvrir une page.

## 8. Qui fait quoi, dans l'ordre

| | CookLog | RecipeLog | Hub et BotPanel |
|---|---|---|---|
| 1. Maintenant | Finir et publier la version avec le style ; la classe d'envoi des alertes | Entrer dans le hub | Les 5 notifications créées dans BotPanel |
| 2. RecipeLog est dans le hub | Refaire la liaison ; envoyer les évènements | Recevoir les évènements, l'historique, `kit.notification(…)` | Donner l'apparence de Noë au kit |
| 3. Ensuite | « Suivre mes sites » | La page du robot : version, dernières cuissons | |

Tu peux tout de suite : préparer la classe d'envoi, renommer les mots du §6, et noter ces règles dans ton `CLAUDE.md` (aujourd'hui il parle
seulement de l'appli d'origine), avec un lien vers ce texte.

## 9. À lire dans `SuperNon0/site`

- [`passerelle/DECISIONS.md`](https://github.com/SuperNon0/site/blob/main/passerelle/DECISIONS.md) : tous les choix de Noë, datés.
- [`passerelle/README.md`](https://github.com/SuperNon0/site/blob/main/passerelle/README.md) : le hub en entier.
- [`passerelle/charte/CHARTE.md`](https://github.com/SuperNon0/site/blob/main/passerelle/charte/CHARTE.md) : ce que tous les sites ont en commun.
- [`passerelle/hub/hub/modules/botpanel/LISEZMOI.md`](https://github.com/SuperNon0/site/blob/main/passerelle/hub/hub/modules/botpanel/LISEZMOI.md) : le trajet d'une notification.

**Une question, ou quelque chose qui manque ?** Demande au projet Hub, ne contourne pas. Un changement de la liaison se décide avec le projet RecipeLog, des deux
côtés à la fois.
