# Prompt : Ciné rejoint le panel de la Passerelle

À coller dans le projet **Ciné** (dépôt SuperNon0/Biblioth-que-de-filme). Ciné est le dernier site à rejoindre le
panel. Tout se fait sur une branche à part, et rien n'est fusionné avant que Noë l'ait essayée.

---

Bonjour Claude. Tu travailles sur **Ciné**, la cinéthèque de Noë (dépôt SuperNon0/Biblioth-que-de-filme, Flask,
Python 3 du système, SQLite, LXC Proxmox, adresse https://cine.super-nono.cc, service systemd `cinetheque-panel`,
compte `cinetheque`, port 8080). Réponds et écris en français simple.

**Travaille uniquement sur une nouvelle branche `panel-passerelle`**, partie de `main`. Pousse-la, ouvre une pull
request en **brouillon**, et ne fusionne jamais toi-même : Noë va installer cette branche pour l'essayer.

Lis d'abord `CLAUDE.md` du dépôt. Ses règles restent vraies, sauf ce que ce prompt change explicitement. Deux
d'entre elles changent :
- « Style : NE PAS CHANGER » est **remplacée** : Ciné prend la charte commune de tous les sites de Noë
  (décision de Noë du 6 décembre 2026, voir le §6) ;
- « Code et scripts appartiennent à root » est **remplacée** : le code appartient au compte `cinetheque`,
  comme sur tous les sites du panel (voir le §3).

Avant de toucher au code, fais une liste de tout ce que Ciné sait faire aujourd'hui (pages, boutons, réglages,
outils Claude, notifications). À la fin, **tout doit encore marcher**, sauf ce que ce prompt retire exprès.

## 0. Ce qu'il faut savoir avant de commencer

La **Passerelle** (https://super-nono.cc, dépôt SuperNon0/site) gère tous les sites de Noë :
- la connexion (Authentik), qui existe déjà pour Ciné depuis la v30 ;
- les mises à jour, les sauvegardes, le retour en arrière, la maintenance et la surveillance.

Elle donne à chaque site la **même interface** : thème Encre, page Paramètres, modules communs. Pour ça, il y a deux
morceaux :
- un **kit** : une bibliothèque Python à mettre dans le site, qui ajoute les adresses et les écrans communs ;
- un **agent** : un petit programme installé dans le LXC du site, qui reçoit les ordres du hub (mettre à jour,
  sauvegarder, redémarrer, revenir en arrière).

BotPanel est déjà passé par là. Tu peux t'en inspirer : dépôt SuperNon0/botpanel, branche `main`, dossier
`app/passerelle_kit/`.

Règles qui ne bougent jamais :
- **Pas de page de connexion ni de mot de passe dans Ciné** : c'est Authentik.
- L'identité se lit **uniquement** par le kit (`passerelle_auth`). Un en-tête `X-Authentik-*` n'est cru que si
  `X-Passerelle-Cle` est une clé acceptée : celle de `site.json`, sinon `PASSERELLE_CLE`. Ne jamais affaiblir ce
  contrôle.
- Ciné ne parle **jamais** à BotPanel directement : ses notifications passent par le hub (§7).
- Les secrets (`.env`, `config.json`, la base) ne sont jamais committés.
- Ne supprime ni ne réécris aucune donnée de la base sans l'accord de Noë. Une colonne ou une table qui ne sert
  plus reste là.

## 1. Récupère le kit

```bash
mkdir -p panel/passerelle_kit && cd panel/passerelle_kit
for f in passerelle_kit.py passerelle_auth.py LISEZMOI.md cas.json; do curl -fsSLO https://super-nono.cc/kit/python/$f; done
```

Si l'adresse ne répond pas, demande les fichiers à Noë. Ils sont aussi dans le dépôt SuperNon0/site, branche
`claude/project-thread-8luml2` :
- `passerelle/kits/python/` pour le kit ;
- `passerelle/hub/hub/static/kit/passerelle_auth.py` pour l'identification ;
- `passerelle/site-essai/python/app.py` pour un **exemple complet de site** : lis-le en entier, c'est le modèle à
  suivre.

**Ne modifie pas les fichiers du kit.** S'il manque quelque chose, dis-le à Noë. Lis `LISEZMOI.md` en entier
avant de coder.

**Vérifie que c'est la bonne version** : `grep -c "commun-secours" panel/passerelle_kit/passerelle_kit.py` doit
donner au moins 1.

L'ancien `panel/passerelle_auth.py` est remplacé par celui du kit. La nouvelle version sait lire la clé propre au
site dans `site.json` (écrit par l'agent).

## 2. Branche le kit

Ciné est déjà en Flask : le kit se branche directement sur l'appli, dans `panel/app.py`.

```python
from passerelle_kit import Kit, Reglage, Champ

kit = Kit(app, id="cine", nom="Ciné", donnees=<data_dir>/kit, identite="plusieurs",
          nouveautes="../nouveautes.json", icones="static/icones")
```

Ce que veulent dire ces réglages :
- `id="cine"` : le nom court du site, comme son sous-domaine. Les notifications s'appelleront `cine_…` (voir le §7 : elles existent déjà, on les renomme).
- `identite="plusieurs"` : Ciné a plusieurs personnes, chacune avec **sa** bibliothèque.
- `donnees` : le sous-dossier `kit/` du dossier de données (`data_dir` de `config.json`). Il part ainsi dans les
  sauvegardes.

Le kit apporte les adresses communes. Pour chacune, retire la route de Ciné qui faisait la même chose, sinon elle
passe avant celle du kit :
- `/parametres` (`/reglages` y renvoie) ;
- `/commun/v1/…` ;
- `/manifest.webmanifest`, les icônes, `/sw.js` ;
- `/sante`, `/statut` ;
- `/api/commun/…` ;
- `/api/mcp` et son guichet OAuth.

Mets les icônes de Ciné (son logo, à la couleur d'accent lavande) dans `panel/static/icones/` :
- `icon-192.png` et `icon-512.png` ;
- `icon-maskable-512.png`, avec une marge de sécurité ;
- `apple-touch-icon.png`, 180×180, sans transparence ;
- `favicon.svg`.

**Le garde anti-CSRF de Ciné** (`_anti_csrf` dans `panel/app.py`) doit laisser passer :
- les appels du hub : ils n'ont ni `Sec-Fetch-Site` ni `X-Cinetheque`, mais portent `Authorization: Bearer …`
  (le kit vérifie lui-même le jeton). Sans ça, le bouton Discord « Marquer vu », relayé par le hub vers
  `/api/commun/botpanel/action/…`, serait refusé (403) ;
- le guichet OAuth de Claude (`/api/mcp`, `/api/mcp/oauth/…`, `/.well-known/…`), comme aujourd'hui.
Un formulaire d'un autre site ne peut pas poser d'en-tête `Authorization` : laisser passer ces appels ne rouvre
pas la faille. Tout le reste garde le contrôle actuel. Vérifie aussi que les écrans communs (`/parametres`,
fenêtre de mise à jour, Mes données) marchent avec ce garde : leurs appels partent de la même origine.

Les icônes et le manifeste doivent rester ouverts sans connexion. Le kit s'en charge (`SKIP_APPLI` côté hub).
Retire les icônes « à la couleur d'accent » générées à la volée : la couleur se choisit maintenant dans
l'Apparence commune.

## 3. `passerelle.json`, et le site qui tourne depuis son dépôt

Aujourd'hui, le dépôt est cloné dans `/opt/cinetheque-src`, puis `install.sh` et `update-panel.sh` **copient**
`panel/` et `scripts/` dans `/opt/cinetheque`. L'agent du panel, lui, travaille directement dans un dépôt git :
- il fait le `git fetch`, puis la mise à jour ;
- il lance les commandes d'installation ;
- il redémarre le service et attend `/sante` ;
- il revient tout seul à la version d'avant si le site ne redémarre pas.

Ciné doit donc tourner **depuis son dépôt** : `/opt/cinetheque` devient le dépôt git lui-même.
- Les données restent dans `/opt/cinetheque/data/`, qui doit être dans `.gitignore`.
- `config.json` et `.env` restent dans `/etc/cinetheque/`.
- Le code appartient au compte `cinetheque`. L'agent lance git et les commandes d'installation sous ce compte, et
  écrit `site.json` lisible par son groupe.

Ajoute `passerelle.json` à la racine du dépôt :

```json
{
  "format": 1,
  "nom": "Ciné",
  "langage": "python",
  "utilisateur": "cinetheque",
  "service": {"type": "systemd", "nom": "cinetheque-panel"},
  "installer": [],
  "sante": "http://127.0.0.1:8080/sante",
  "sauvegarde": {"chemins": ["data/"], "exclure": ["data/posters/", "data/sauvegardes/"]},
  "modules": ["parametres", "apparence", "identite", "compte", "ecran_accueil", "donnees", "maj", "version", "journal", "statut", "aide", "maintenance", "mcp", "botpanel"],
  "nouveautes": "nouveautes.json",
  "idees": "docs/idees-futures.md"
}
```

À vérifier en passant :
- **`installer`** : Ciné s'installe avec les paquets `apt` (`python3-flask`, `python3-waitress`…), donc il n'y a
  rien à lancer à chaque mise à jour. Si une dépendance nouvelle arrive, `install.sh` l'installe, et le prompt de
  la version qui l'apporte le dit à Noë.
- **`modules`** : seulement les noms que le panel connaît (ceux ci-dessus). « Plusieurs personnes » n'est pas un
  module de cette liste : c'est `identite="plusieurs"` dans `Kit(...)` (§2), réglable dans le panel.
- **`sauvegarde`** : on exclut `data/posters/`, des affiches retéléchargeables, pour garder des sauvegardes
  légères. Vérifie que c'est bien le cas, sinon garde-les.

Écris **`scripts/passer-au-panel.sh`**, à lancer **une seule fois** en root dans le LXC. Il fait passer
l'installation actuelle au nouveau modèle, sans perdre une donnée :
1. Arrêter le service.
2. Faire une sauvegarde complète de `/opt/cinetheque/data` dans `/root/cine-avant-panel-<date>.tar.gz`.
3. Cloner le dépôt (branche donnée par `BRANCHE`, `main` par défaut) dans un dossier neuf.
4. Y **déplacer** `data/`.
5. Renommer l'ancien `/opt/cinetheque` en `/opt/cinetheque.avant-panel`, et le neuf en `/opt/cinetheque`.
6. Faire `chown -R cinetheque:cinetheque /opt/cinetheque`.
7. Remettre l'unité systemd, avec le même nom (`ExecStart=/usr/bin/python3 /opt/cinetheque/panel/app.py`).
8. Retirer l'ancienne règle `sudoers` de mise à jour.
9. Redémarrer, puis vérifier `/sante`.

Le script s'arrête au premier problème et remet l'ancien dossier en place. Il est **relançable**, et dit à la fin,
en clair, ce qu'il reste à faire. `/opt/cinetheque-src` et `/opt/cinetheque.avant-panel` ne sont pas supprimés :
Noë le fera lui-même quand tout marchera.

`install.sh` (installation neuve) clone maintenant directement dans `/opt/cinetheque`, au même modèle. Mets
aussi à jour, au même modèle :
- `proxmox/cinetheque-lxc.sh` (création du LXC) ;
- `systemd/cinetheque-panel.service` (lancé depuis `/opt/cinetheque`, compte `cinetheque`) ;
- `scripts/verifier-site.sh` : garde-le s'il sert encore, sinon renvoie à l'outil Claude commun `site`
  (action `verifier`) ;
- `scripts/generer-icones.py` : il peut servir à produire une fois les icônes de `panel/static/icones/`.

L'agent ne touche **jamais** à `/etc/cinetheque/` (`.env`, `config.json`).

## 4. Retire ce qui fait doublon avec la Passerelle

Le panel fait désormais ces choses pour tous les sites, de la même façon. Retire-les de Ciné :

- **La mise à jour maison** :
  - à retirer : `scripts/update-panel.sh`, `scripts/restart-check.sh`, la route `/api/update`, la carte Mise à
    jour des Paramètres, `cap_site_update` ;
  - à la place : la section commune **Mise à jour** du kit. Le site se met à jour depuis ses propres Paramètres ou
    depuis le panel, par l'agent, avec une sauvegarde avant et un retour tout seul si ça ne redémarre pas.
- **La sauvegarde maison** :
  - à retirer : `scripts/backup.sh`, `scripts/restore.sh`, Paramètres → Sauvegarde ;
  - à la place : le module commun **Mes données**. Branche-le avec `kit.donnees(exporter, importer)`, au format
    commun `cine-export/1`, en reprenant ce que font `/api/export` et `/api/import` aujourd'hui. L'import sait
    encore lire les anciens fichiers d'export. Les sauvegardes de la machine entière, c'est l'agent.
- **Comptes et accès** :
  - Qui peut entrer, c'est Authentik. Admin = groupe « authentik Admins » (`u.admin` du kit). Les rôles
    `super_admin` / `membre` de Ciné ne décident plus rien.
  - À retirer : les écrans d'attente (`demande`, `attente`, `refus`, `bloque`, `bienvenue`), les boutons
    valider / refuser / bloquer / débloquer / supprimer / changer de rôle, Paramètres → Accès (`cap_*`), et
    `/parametres/comptes`.
  - Les personnes du site s'affichent dans la section commune **Personnes** (module `comptes`, `kit.comptes()`).
  - **Ce qui reste** : chaque personne a toujours **sa** bibliothèque. Le compte de Ciné est retrouvé par
    l'e-mail du kit, en minuscules, et créé à la première visite. `compte_id`, `compte_courant_id()` et `_owns()`
    ne bougent pas.
  - « Voir en tant que » reste pour les admins (liste tirée de `kit.comptes()`), s'il reste simple.
  - Ne supprime aucun compte ni aucune donnée de la base.
- **Plusieurs comptes : Noë y tient, Ciné reste multi-compte.** Seule la façon de gérer les personnes change
  (Authentik au lieu des rôles de Ciné). Le reste ne bouge pas :
  - toute personne qui entre par Authentik a **son propre** compte Ciné, créé à sa première visite ;
  - chaque compte a ses titres, ses visionnages, ses épisodes vus, ses listes, ses alertes et ses préférences
    d'affichage, et ne voit jamais ceux des autres ;
  - Claude (MCP) agit pour la personne connectée à Claude, sur **son** compte ;
  - « Mes données » exporte et importe les données de **la personne connectée** ;
  - une notification dit pour qui elle est (variable `personne`) ; le bouton « Marquer vu » agit sur le compte
    de cette personne ;
  - teste-le avec deux comptes (`PASSERELLE_DEV_EMAIL` différent) : chacun ne voit que sa bibliothèque.
- **Apparence, Mon compte, Sur le téléphone, Journal, Version** : ce sont des sections communes du kit. Retire
  celles de Ciné :
  - Apparence : thème, accent, taille du texte. Le choix est maintenant partagé par tous les sites de Noë.
  - Les préférences d'affichage propres à Ciné, dans `/api/prefs` (tri, vues…), restent à Ciné.
- **Claude (MCP)** : le module commun « Claude (MCP) » du kit. Il donne le bouton « Se connecter à Claude », ce
  que Claude peut faire rangé en Lire / Modifier / Supprimer, et le bouton rouge « Déconnecter Claude ». Pour le
  détail, voir le §8.

## 5. La page Paramètres

`/parametres` est la page commune du kit (un seul élément `<div data-commun-parametres></div>`). Ciné y déclare
ses propres sections :

- **TMDB** : une section de `Reglage(...)`, un réglage par ligne :
  - la clé API TMDB (secrète) ;
  - la langue (`fr-FR`) ;
  - le pays (`FR`) ;
  - le fuseau horaire (`Europe/Paris`).

  Reprends les textes d'aide actuels (`BULLES.region`, `BULLES.langue`, `BULLES.fuseau`) dans `aide=`, et le
  bouton « Tester la clé » (`/api/settings/tmdb-test`).

  Les valeurs déjà enregistrées (`app_settings`, `settings.json`, `.env`, `config.json`) sont reprises au premier
  démarrage, sans rien perdre.
- **Plateformes** et **Page d'accueil** : des sections `libre=True`, dessinées par le JavaScript de Ciné avec
  `Commun.section(id, dessiner)` (voir le LISEZMOI), en reprenant ce qui existe.
- **Entretien** : « Réparer les données » et « Tout remettre à zéro ». Pour remettre à zéro : bouton rouge,
  `Encre.confirmer(..., {danger: true})`, et une sauvegarde faite d'abord.

Les réglages de notification (adresse de BotPanel, slugs) **disparaissent** : voir le §7.

## 6. L'interface : la charte commune (Encre)

Décision de Noë : **tous ses sites ont la même charte**, Ciné compris. Elle remplace le style de la refonte v29.

- Chaque page met dans son `<head>`, comme le site d'exemple :
  `<link rel="stylesheet" href="/commun/v1/commun.css">` et `<script src="/commun/v1/commun.js"></script>`.
  Le kit garde une **copie de secours** de cette interface : le site s'affiche même sans agent. Pour ça :
  - `PASSERELLE_URL_SITE=https://cine.super-nono.cc` doit être dans le `.env` (le kit en déduit l'adresse du hub,
    `https://super-nono.cc`). `install.sh` l'écrit, et le modèle de `.env` ajoute en commentaire
    `# PASSERELLE_HUB_URL=` (vide = déduite de `PASSERELLE_URL_SITE`) ;
  - la copie va dans le dossier de données du kit (`commun-secours/`) : le compte `cinetheque` doit pouvoir y
    écrire ;
  - **aucune copie maison** du style dans le dépôt : il vient toujours de `/commun/v1/`, par l'agent ou par le
    hub ;
  - test : sans `site.json` ni agent, `GET /commun/v1/commun.css` répond 200. Si ta machine ne joint pas
    super-nono.cc, dis-le simplement à Noë, sans contourner.
- `style.css` perd ses propres jetons de couleur, ses accents `data-accent` et son thème clair/sombre maison :
  Encre les donne (`--bg`, `--card`, `--line`, `--soft`, `--accent`, `--f-title`…). Il ne garde **que** les
  composants propres à Ciné (grille d'affiches, cartes, fiche d'un titre, épisodes), réécrits avec les variables
  d'Encre.
- Les outils maison de `js/commun.js` (`toast`, `confirmer`, `demander`, `Couches`, menus, feuilles) laissent la
  place à ceux d'Encre : `Encre.toast`, `Encre.confirmer`, `Encre.demander`, `Encre.menu`, `Encre.feuille`,
  `Encre.Couches`. Garde « Annuler » sur les actions réversibles (`Encre.toast(…, {annuler})`).
- Le menu de Ciné et la barre du bas sur téléphone restent ceux de Ciné, dessinés avec les classes d'Encre. La barre
  du bas (`.tabbar`, `.tab`) vient **telle quelle** d'Encre : flottante, un peu transparente et floue (la seule
  chose floue de la charte). Ne la surcharge pas dans `style.css` (BotPanel l'avait fait, il a fallu le retirer).
- Fais-le **écran par écran** : accueil, bibliothèque, découvrir, futur, listes, fiche, profil. Vérifie chacun sur
  ordinateur (aussi en 2560 px : les pages prennent toute la largeur, sans largeur maximale fixe) et sur
  téléphone, en clair et en sombre. Une capture de chaque écran va dans la pull request.

**Règle ferme de Noë (10/12/2026) : un site ne redéfinit JAMAIS l'interface commune.** Une modification faite
sur le hub doit changer tous les sites, sans prompt par site. Le style commun (Encre, servi par `/commun/v1/`) est
la base de chaque page ; le site ajoute **par-dessus**, jamais à la place :
- aucune règle CSS sur une classe commune seule (`.tabbar`, `.tab`, `.side`, `.side-it`, `.top`, `.pages`,
  `.feuille`, `.voile`, `.toasts`, `.toast`, `.q`, et les autres briques : `.btn`, `.carte`, `.liste-r`…) ;
- aucun jeton d'Encre redéfini (`--bg`, `--card`, `--pop`, `--line`, `--text`, `--accent`, `--ok`, `--prog`,
  `--danger`, `--warn`, `--glass`, `--tab-h`, `--tt`, polices…) ;
- aucun flou : le seul flou de la charte est celui de la barre du bas, réglé par Encre (pas de `backdrop-filter`
  dans un site).
Le site écrit ses propres composants avec ses propres classes (un préfixe à lui), avec les jetons d'Encre. Pour une
variante d'un élément commun : une classe à soi posée sur l'élément (`.feuille.bp-aide`), jamais une règle sur la
classe commune seule. S'il manque quelque chose dans Encre, on le demande à Noë : c'est ajouté au hub, pour tous.
Contrôlé tout seul par le hub : Vérification, point **B17**.
Les `backdrop-filter` de `style.css` (barres, toasts, fiche…) partent tous. Le point B17 de Sites → Vérification
doit être coché à la fin.

Règles de Noë sur l'interface (il y tient beaucoup) :
- **Toute explication va dans un « ? »** : descriptions, variables, adresses, détails techniques. On utilise la
  bulle d'aide `<button type="button" class="q" data-t="Titre" data-d="Texte">?</button>`, jamais du texte affiché
  sous un élément. Un écran = un titre, un état court, un « ? », et les boutons rangés : un bouton principal au
  plus, le reste dans un menu « ⋯ ».
- **Aucun vert, nulle part.** Pas d'effet verre. Un peu de flou est permis pour **une seule** chose.
- Jamais `alert()`, `confirm()` ni `prompt()`.
- Textes en français simple. Les messages envoyés sur Discord peuvent avoir des emoji, l'interface du site non.

## 7. Les notifications : par le hub, déclarées par le kit

Aujourd'hui, `panel/services/notifications.py` appelle BotPanel directement (`/api/notify`), avec une adresse et
trois slugs réglés dans Ciné. C'est fini : **seul le hub parle à BotPanel**. Le module à la carte « BotPanel » du
kit fait le lien.

**Les trois notifications existent déjà dans BotPanel**, sous les noms `cinetheque_episode`, `cinetheque_cine` et
`cinetheque_streaming`. Noë ne veut pas en recréer : il les **renommera et les mettra à jour** lui-même. Pour que ce
soit simple pour lui :
- garde les mêmes noms courts : `episode`, `cine` et `streaming`. Dans BotPanel, elles deviendront `cine_episode`,
  `cine_cine` et `cine_streaming` (le début vient du nom du site dans la Passerelle ; Paramètres → BotPanel montre le
  nom complet) ;
- garde **toutes les variables d'aujourd'hui avec les mêmes noms** (`serie`, `code`, `titre`, `saison`, `episode`,
  `affiche`, `image`, `canal`, `plateformes`) : on peut en ajouter, jamais en retirer ni en renommer. Les messages
  déjà écrits dans BotPanel continuent donc de marcher ;
- relis `panel/services/notifications.py` pour reprendre exactement les variables envoyées aujourd'hui.

Déclare-les avec `kit.notification(...)`. Par exemple :

```python
kit.notification("episode", "Nouvel épisode",
                 variables={"serie": "Nom de la série", "code": "S01E05", "titre": "Titre de l'épisode",
                            "saison": "Numéro de saison", "episode": "Numéro de l'épisode",
                            "personne": "La personne qui suit la série",
                            "affiche": "Affiche de la série (adresse)", "image": "Image de l'épisode (adresse)",
                            "id": "Numéro de l'épisode dans Ciné"},
                 message="📺 **{var:serie}** : nouvel épisode {var:code}",
                 champs=[("Épisode", "{var:titre}", False), ("Saison", "{var:saison}"), ("Pour", "{var:personne}")],
                 boutons=[("Marquer vu", "episode_vu")])

kit.notification("cine", "Film au cinéma",
                 variables={"titre": "Titre du film", "canal": "Où il sort (cinéma)",
                            "personne": "La personne qui a posé l'alerte", "affiche": "Affiche (adresse)"},
                 message="🎬 **{var:titre}** est sorti, maintenant au {var:canal}",
                 champs=[("Pour", "{var:personne}")])

kit.notification("streaming", "Film en streaming",
                 variables={"titre": "Titre du film", "plateformes": "Où le voir",
                            "personne": "La personne qui a posé l'alerte", "affiche": "Affiche (adresse)"},
                 message="📺 **{var:titre}** est disponible en streaming",
                 champs=[("Où", "{var:plateformes}"), ("Pour", "{var:personne}")])
```

Et l'action du bouton :

```python
@kit.action("episode_vu", "Marquer l'épisode vu", donnees={"id": "Numéro de l'épisode"})
def episode_vu(d, qui):
    ...   # comme le bouton « vu » de la fiche, sur le compte du propriétaire de l'épisode
    return "Épisode marqué vu."
```

Le planificateur appelle `kit.notifier("episode", **variables)` (et les deux autres) au lieu de
`notifications.notify(...)`. Le reste ne change pas :
- l'anti-doublon (`episodes.notifie`, `alertes.vue`) ;
- toutes les 6 heures ;
- une erreur ne casse jamais le cycle.

Garde le principe actuel : on marque « notifié » seulement si l'envoi a marché. `kit.notifier` le dit.

**Pour qui on envoie.** BotPanel et Discord sont pour Noë seul. Aujourd'hui, seuls les titres et alertes des
comptes `super_admin` sont notifiés (`notifiable` dans `services/scheduler.py`). Les rôles de Ciné disparaissent :
garde la même règle avec les admins d'Authentik. Un compte est « notifiable » si sa personne est admin dans
`kit.comptes()` (`admin: true`). Les bibliothèques des autres personnes ne déclenchent aucune notification.

Le kit envoie au hub, qui envoie à BotPanel. Les dates éventuelles sont écrites à l'heure de Paris, lisibles
(« aujourd'hui à 15 h 41 »), jamais en UTC brut.

**Ciné ne crée jamais une notification dans BotPanel** : c'est Noë qui les crée. Paramètres → BotPanel (section
commune) lui montre, pour chacune, « Exemple » : un aperçu façon Discord, puis le nom, le titre, le message, les
champs, les boutons et les variables, chacun avec un bouton Copier.

À retirer : l'adresse de BotPanel, les trois slugs, `send_discord`, et `/api/settings/notif-test` (le module commun
a « Envoyer un essai »).

## 8. Claude (MCP) : les mêmes outils, par le kit

Ciné a déjà un serveur MCP (`panel/routes/mcp.py`, `panel/services/mcp_tools.py`) et Noë l'utilise tous les jours.
**Claude ne doit voir aucune différence** dans les outils propres à Ciné.

- Porte chaque outil en `@kit.outil(nom, description, proprietes, requis, genre=..., titre=...)`, avec **les
  mêmes noms et les mêmes paramètres** :
  `chercher`, `ajouter_titre`, `apercu_tmdb`, `voir_titre`, `modifier_titre`, `supprimer_titre`,
  `lister_bibliotheque`, `enregistrer_visionnage`, `marquer_episodes`, `decouvrir`, `suggestions`,
  `sorties_a_venir`, `statistiques`, `creer_alerte`, `creer_liste`, `lister_listes`, `voir_liste`,
  `ajouter_a_liste`, `retirer_de_liste`, `reparer_donnees`, `appel_api`…
- `genre` dit ce que fait l'outil : `"lire"`, `"modifier"` ou `"supprimer"`. Paramètres → Claude (MCP) les range
  ainsi. `appel_api` peut tout faire : range-le en `"supprimer"`, et il refuse un DELETE sans `confirm="OUI"`.
- Garde la règle actuelle : `confirm="OUI"` avant une suppression.
- Chaque outil agit pour **la personne connectée à Claude**, sur **sa** bibliothèque, comme aujourd'hui.
- `etat_du_site`, `verifier_site`, `mettre_a_jour_site` et `journal` sont remplacés par l'outil commun **`site`** du
  kit (`etat`, `journal`, `verifier`, `comptes`, `mettre_a_jour`, `revenir`). Mets les pages de Ciné à ouvrir par
  « verifier » dans `kit.parcours`.
- **Claude doit rester connecté.** Aujourd'hui, la clé du guichet OAuth est tirée de `PASSERELLE_CLE` (variable
  `PASSERELLE_MCP_SECRET` vide). Le kit, lui, tire une clé neuve si `PASSERELLE_MCP_SECRET` est vide : les jetons de
  Claude ne vaudraient plus rien. Fais comme BotPanel (`app/kit.py` du dépôt SuperNon0/botpanel) : avant de créer le
  `Kit`, si `PASSERELLE_MCP_SECRET` est vide et que `PASSERELLE_CLE` (nettoyée comme dans `_cle_passerelle()`) fait 32
  caractères ou plus, mets-la dans `PASSERELLE_MCP_SECRET`. Garde aussi le même `PASSERELLE_MCP_FICHIER`
  (`<data_dir>/mcp-oauth.json`, réglé dans `config.py`).
- Retire l'ancienne adresse `/mcp` à clé : tout passe par `/api/mcp`.
- Les descriptions restent **courtes** (elles coûtent des crédits à chaque conversation).

## 9. Versions, nouveautés, idées

Règle de Noë, la même partout : une version a **trois nombres X.Y.Z**.
- Une grosse mise à jour (nouvelles fonctions) fait +0.1.0, ou +0.2.0 si elle est très grosse.
- Une petite correction fait +0.0.1.
- Jamais deux envois avec la même version.

- Ciné est en 30.0 : ce chantier fait passer à **31.0.0**.
- `nouveautes.json` à la racine : la liste des versions, la plus récente d'abord. Format :
  `[{"version": "31.0.0", "date": "…", "titre": "…", "points": ["…"]}]`, en français simple, quelques points
  courts. Reprends les versions passées que tu retrouves (en X.Y.0).
- Le fichier `VERSION` suit la première entrée, et le cache de `sw.js` suit la version.
- Chaque correction poussée ensuite sur la branche fait monter la version : 31.0.1, 31.0.2…
- Les idées pour plus tard restent dans `docs/idees-futures.md`, une par ligne « - … ».

## 10. Vérifie, puis livre

- Lance Ciné en local avec `PASSERELLE_DEV_EMAIL=moi@exemple.fr PASSERELLE_DEV_ADMIN=1`, puis ouvre :
  - `/`, chaque écran et `/parametres` ;
  - `/sante`, `/statut` ;
  - `/api/commun/contrat` et `/api/commun/botpanel` (les trois notifications et l'action) ;
  - `/commun/v1/manifeste.json`.
- Vérifie la sécurité :
  - de faux en-têtes `X-Authentik-Email` sans la bonne clé sont refusés (401) ;
  - deux personnes différentes ne voient que leur propre bibliothèque.
- Lance les vérifications de `CLAUDE.md` (`py_compile`, `node --check`, `bash -n`). Lance aussi les cas communs du
  kit, s'ils s'appliquent, et ajoute des tests pour l'export et l'import, le portage des outils MCP (mêmes noms)
  et l'action `episode_vu`.
- Essaie `scripts/passer-au-panel.sh` dans un conteneur jetable (Debian), avec une fausse installation à
  l'ancienne : les données sont là après, le service démarre, et relancer le script ne casse rien.
- Mets à jour `README.md`, `CLAUDE.md` (le kit, l'agent, la charte, les notifications par le hub, le nouveau
  modèle d'installation), `docs/notifications.md`, `docs/mcp.md` et `install.sh`.
- Pousse la branche `panel-passerelle`, ouvre une pull request en **brouillon** avec les captures, et donne à Noë
  la liste de ce qui a changé, en phrases simples. **Ne fusionne pas.**

## Pour Noë, après (ne rien faire de ça toi-même)

1. Vérifier que `/etc/cinetheque/.env` contient `PASSERELLE_URL_SITE=https://cine.super-nono.cc`. Puis, dans le
   LXC de Ciné, en root :
   `BRANCHE=panel-passerelle bash -c "$(curl -fsSL https://raw.githubusercontent.com/SuperNon0/Biblioth-que-de-filme/panel-passerelle/scripts/passer-au-panel.sh)"`.
2. Dans la Passerelle, ouvrir Sites → Ciné → « Brancher l'agent ». Le dossier est `/opt/cinetheque`. Mettre la
   branche `panel-passerelle` pour l'essai (`main` après la fusion). Coller la commande donnée dans le LXC de Ciné.
3. Dans la Passerelle, ouvrir Sites → Ciné → Modules, et allumer « BotPanel », « Claude (MCP) » et « Plusieurs
   personnes ».
4. Les notifications existent déjà dans BotPanel : ne pas les recréer, les **mettre à jour**. Juste après l'étape 1
   (l'ancien Ciné envoyait encore aux anciens noms), dans BotPanel, renommer :
   - `cinetheque_episode` → `cine_episode` ;
   - `cinetheque_cine` → `cine_cine` ;
   - `cinetheque_streaming` → `cine_streaming`.
   (Si Ciné porte un autre nom dans la Passerelle, Paramètres → BotPanel de Ciné montre le nom exact à mettre.)
   Puis, dans Ciné, Paramètres → BotPanel, ⋯ → « Exemple » de chacune : recopier ce qui est nouveau (champs, bouton
   « Marquer vu », pied). Les anciennes variables marchent toujours. Profiter pour changer la couleur : elle est
   verte aujourd'hui (`#4ade80`). Puis « Envoyer un essai ».
5. Dans Claude, reconnecter le connecteur Ciné une fois, sur `https://cine.super-nono.cc/api/mcp`, si Claude le
   demande.
6. Essayer la mise à jour depuis Ciné (Paramètres → Mise à jour) puis depuis le panel. Quand tout est bon, dire
   « fusionne » dans le projet Ciné.
