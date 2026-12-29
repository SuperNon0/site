# Les modules d'un nouveau site : les questions à poser à Noë

> Décidé par Noë le 17/12/2026 : le panel n'a plus d'onglet « Modules ». Les choix (un ou plusieurs comptes, Claude,
> BotPanel…) se font **à la création du site**, par Claude, qui pose des questions simples à Noë puis code avec ses
> réponses. Ce guide est la référence pour tous les futurs projets : lis-le en entier avant de coder.

Le prompt donné par l'assistant « Nouveau site » du hub (Sites → Ajouter → Nouveau site) commence par ces
questions. Pose-les **une à la fois**, en français simple, sans jargon, et propose toujours une réponse par défaut.
Écris ses réponses en haut de `docs/IDEES.md` (section « Décidé avec Noë ») avant de coder.

## Ce qui est toujours là (rien à demander)

Le kit donne à chaque site, sans question et sans interrupteur : la page Paramètres commune, l'Apparence (partagée
par tous les sites), Mon compte, l'Écran d'accueil (installer en appli), Mes données (export / import), la Mise à
jour, Version et Quoi de neuf, le Journal des erreurs, le Statut (surveillé par le hub), les bulles d'aide « ? », la
Maintenance, les **animations** (boutons, menus, pages, chargements : [`animations.md`](animations.md) ; il en manque une ? on la
demande au projet Hub), et la **barre** (dessinée par le hub : le site déclare seulement ses pages). Ne les recode jamais.

Ce qui ne se règle pas dans le site :

- **Qui peut ouvrir le site** (Moi seul / Moi et ces personnes) : dans le hub, Personnes ou fiche du site → Accès.
  Le site ne garde aucune liste de personnes autorisées.
- **Les sauvegardes** : Proxmox Backup Server et GitHub s'en chargent. Le site n'a pas de bouton Sauvegarder.
- **La vérification** du site : le hub la fait seul une fois par jour et ne montre que les problèmes.

## Les 7 questions

### 1. « Qui utilise ce site ? Toi seul, ou plusieurs personnes, chacune avec ses données ? »

Défaut : **toi seul** (la plupart des sites de Noë sont pour lui).

| Réponse | Code |
|---|---|
| Toi seul | `identite="seul"` : le site ne lit pas qui est connecté, une seule série de données. |
| Plusieurs | `identite="plusieurs"` : chaque personne a ses données ; `kit.moi()`, `kit.comptes()` donnent qui est là. |

Python : `kit = Kit(app, id="recettes", nom="Recettes", identite="seul")`
Node : `const kit = creerKit(app, { id: "recettes", nom: "Recettes", identite: "seul" })`

Dans les deux cas, Noë est administrateur ; les autres personnes sont de simples utilisateurs. Pas de groupes ni de
rôles dans le site (un autre admin se règle dans Authentik si Noë le veut).

### 2. « Veux-tu piloter ce site depuis Claude ? Si oui, que doit-il pouvoir faire ? »

Défaut : **oui, lire et ajouter** ; supprimer seulement s'il le demande.

Chaque geste devient un outil, rangé en Lire / Modifier / Supprimer. Une description courte (elle coûte des crédits à
chaque conversation). Toute suppression demande `confirm="OUI"`. Le module `mcp` reste dans `passerelle.json`.

```python
@kit.outil("chercher", "Cherche une recette.", {"texte": {"type": "string"}}, requis=["texte"],
           genre="lire", titre="Chercher une recette")
def chercher(texte):
    return {"resultats": [...]}
```

```ts
kit.outil("chercher", "Cherche une recette.", { texte: { type: "string" } }, ["texte"],
  (a, req) => ({ resultats: [] }), { genre: "lire", titre: "Chercher une recette" });
```

Pas de Claude du tout : retire `"mcp"` de la liste `modules` de `passerelle.json` et ne déclare aucun outil.

### 3. « Veux-tu être prévenu sur Discord ? De quoi, et avec quels boutons ? »

Défaut : **non**. Les notifications passent par le hub, qui parle à BotPanel : le site n'a ni clé ni adresse
BotPanel. Noë crée lui-même chaque notification dans BotPanel avec « Copier pour BotPanel » (ou l'« Exemple ») montré dans Paramètres →
BotPanel du site.

```python
kit.notification("commande_prete", "Commande prête", sur="commande.prete",
                 variables={"nom": "Nom de la commande"}, boutons=[("Marquer livrée", "livrer")])

@kit.action("livrer", "Marquer la commande livrée", donnees={"id": "Numéro de la commande"})
def livrer(d, qui):
    commandes.changer(d["id"], {"livree": True})
```

```ts
kit.notification("commande_prete", "Commande prête", { sur: "commande.prete",
  variables: { nom: "Nom de la commande" }, boutons: [["Marquer livrée", "livrer"]] });
kit.action("livrer", "Marquer la commande livrée", { id: "Numéro de la commande" }, (d, qui, req) => { /* … */ });
```

Sans notification : retire `"botpanel"` de `modules` dans `passerelle.json`.

### 4. « Quelles pages dans la barre, dans quel ordre ? »

Le hub dessine la barre ; le site donne ses pages. Sur le téléphone, les 4 premières sont en bas, le reste dans
« Plus ». Ne déclare ni Paramètres ni Se déconnecter (déjà en bas). Détails : `docs/barre-commune.md`.

```python
kit.menu("Accueil", "/", icone="home")
kit.menu("Mes listes", "/listes", icone="layers", groupe="Listes")
```

```ts
kit.menu({ nom: "Accueil", adresse: "/", icone: "home" });
```

### 5. « Y a-t-il des réglages que tu voudras changer toi-même ? »

Chaque réglage est une ligne dans une section des Paramètres (texte, nombre, interrupteur, liste, secret), avec son
explication dans la bulle « ? » (`aide=`), jamais en texte sur la page.
Une clé ou un mot de passe : toujours `secret` (kit 1.5.0). Enregistré, il ne ressort plus du site (ni la page, ni le hub) ;
`kit.reglage("ma_cle")` donne le vrai au code du site.

```python
kit.section("general", "Général", icone="gear", reglages=[
    Reglage("titre", "texte", "Bonjour", "Titre de l'accueil", aide="Le grand titre de la page d'accueil."),
])
```

```ts
kit.section({ id: "general", titre: "Général", icone: "gear",
  reglages: [reglage("titre", "texte", "Bonjour", "Titre de l'accueil", { aide: "Le grand titre de la page d'accueil." })] });
```

### 6. « Ce site a-t-il des données que Claude ou d'autres sites doivent remplir ou lire ? »

Défaut : **non**. Si oui, range-les dans le registre du kit (un type de données), qui donne tout seul l'export,
l'import, l'outil Claude `donnees` et les droits (qui voit quoi). Les événements préviennent les autres modules.

```python
taches = kit.type_donnees("tache", "Tâches", {"titre": "texte", "pour": "compte"})
kit.sur("tache.ajoute", lambda d: ...)
```

```ts
const taches = kit.typeDonnees("tache", "Tâches", { titre: "texte", pour: "compte" });
kit.sur("tache.ajoute", (d) => { /* … */ });
```

### 7. « L'IA doit-elle faire quelque chose dans ce site, comme lire une photo ou trier un texte ? »

Défaut : **non**. Si oui, le site demande au hub, qui a la seule clé : jamais de clé d'IA dans un site. L'IA remplit,
la personne vérifie avant d'enregistrer, et on peut toujours tout faire à la main (`r["message"]` dit pourquoi l'IA n'a
pas répondu). Il faut l'agent.

```python
r = kit.ia("Lis ce ticket de caisse.", images=[photo], usage="lire un ticket",
           schema={"type": "object", "properties": {"total": {"type": "number"}},
                   "required": ["total"], "additionalProperties": False})
total = r["donnees"]["total"] if r["ok"] else None
```

```ts
const r = await kit.ia("Lis ce ticket de caisse.", { images: [photo], usage: "lire un ticket", schema: { /* … */ } });
```

## Après les questions

1. Écris les réponses dans `docs/IDEES.md`.
2. Mets dans `passerelle.json` la liste `modules` qui correspond (la base + `mcp` et `botpanel` seulement si oui).
3. Code, en suivant le reste du prompt (kit, barre, version 0.1.0, `nouveautes.json`). Chaque fichier JavaScript du site est
   entouré de `(() => { … })();` et `commun.js` est en premier dans l'en-tête : c'est ce qui permet de « changer de page sans
   attendre » (détails : `hub/hub/modules/commun/LISEZMOI.md`).
4. Plus tard, pour changer un choix : Noë le demande dans le projet du site, Claude change le code et monte la
   version. Rien à faire dans le hub.
