# Prompt : FuelLog rejoint le panel de la Passerelle

À coller dans le projet **FuelLog** (dépôt SuperNon0/fuellog). Remplace l'ancien prompt « mise à niveau » du 4/12, écrit
avant le panel. Vérifié le 24/12/2026 contre le code de FuelLog, le kit Python 1.2.1 et Ciné 31.1.0 (déjà branché).

---

Bonjour Claude. Tu travailles sur **FuelLog**, le suivi des pleins et de l'entretien de Noë (dépôt SuperNon0/fuellog,
Flask, SQLite, gunicorn, LXC Proxmox, dossier `/opt/fuellog`, service systemd `fuellog`, compte `fuellog`, port 8000
par défaut, adresse https://fuellog.super-nono.cc). Réponds et écris en français simple, court, sans jargon.

But : FuelLog devient un site du panel, comme Bot Panel, Ciné et Multi Outils. Même connexion, même barre, mêmes
Paramètres, mises à jour depuis le hub. **Aucune donnée ni fonction de FuelLog ne se perd.**

## 0. Avant de commencer

**Le point de départ.**
- `main` est l'ancienne version, avec **sa propre connexion** (Cloudflare ou mot de passe). Noë veut la connexion de la
  Passerelle, comme sur ses autres sites (24/12).
- La branche `claude/project-thread-4b2p3e` (4/12, jamais fusionnée) contient déjà la moitié du travail : connexion par
  la passerelle, comptes par e-mail, style Encre 1.3. Elle est en avance de 4 commits sur `main` et contient tout `main`.
- On ne sait pas laquelle des deux tourne dans le LXC : le script du §7 doit marcher **depuis l'une comme depuis l'autre**.
- Crée **`panel-passerelle` à partir de cette branche**, pousse-la, ouvre une pull request en **brouillon** vers `main`.
  Ne fusionne jamais toi-même.

**À lire en entier**, dépôt SuperNon0/site, branche `main` :
- `passerelle/kits/python/LISEZMOI.md`, `passerelle/docs/barre-commune.md`, `passerelle/charte/CHARTE.md` ;
- `passerelle/site-essai/python/` : un exemple complet et petit, à suivre ;
- `panel/passerelle.py`, `panel/services/donnees.py` et `passerelle.json` du dépôt SuperNon0/Biblioth-que-de-filme
  (Ciné) : un vrai site à une seule page, comme FuelLog, déjà branché.

**Deux questions à poser à Noë, une à la fois**, sans bloquer le reste :
1. « Veux-tu piloter FuelLog depuis Claude ? » Par défaut : oui, lire et ajouter, rien supprimer (§6).
2. « Veux-tu un rappel sur Discord ? » Par défaut : non. FuelLog n'a aucun rappel aujourd'hui ; ce serait une fonction
   nouvelle, à décrire avec lui avant de la coder.

**Règles qui ne bougent pas.**
- Ni page de connexion ni mot de passe dans FuelLog. L'identité se lit **seulement** par le kit, qui vérifie
  `X-Passerelle-Cle`. Ne jamais affaiblir ce contrôle.
- Ne modifie jamais les fichiers du kit : l'agent les remplace à chaque mise à jour.
- Ne supprime ni ne réécris aucune donnée. Une table ou une colonne qui ne sert plus reste là.

Avant de coder, fais la liste de tout ce que FuelLog sait faire (écrans, boutons, exports, réglages). Tu la repasseras à
la fin.

## 1. Le kit

Mets **à la racine du dépôt**, côte à côte, `passerelle_kit.py` et `passerelle_auth.py` (il remplace l'ancien) :

```bash
for f in passerelle_kit.py passerelle_auth.py; do curl -fsSLO https://super-nono.cc/kit/python/$f; done
grep -n "VERSION_KIT =" passerelle_kit.py    # 1.2.1 ou plus
```

Si l'adresse ne répond pas : dépôt SuperNon0/site, `passerelle/kits/python/passerelle_kit.py` et
`passerelle/hub/hub/static/kit/passerelle_auth.py`.

Crée `panel/passerelle.py`, appelé par `create_app()` :

```python
kit = Kit(app, id="fuellog", nom="FuelLog", identite="plusieurs",
          donnees=Path(app.config["DATABASE_PATH"]).parent / "kit",
          nouveautes=os.path.join(ROOT, "nouveautes.json"),
          icones=os.path.join(ROOT, "app", "static", "icones"))
```

`identite="plusieurs"` : FuelLog range déjà tout par `compte_id`, on garde. Chaque personne a ses véhicules et ses pleins.

**Trois pièges, vus en essayant le kit sur le code de FuelLog :**
1. `garde_api` (`panel/__init__.py`) refuse en 403 tout ce qui modifie sous `/api/` sans `X-FuelLog: 1`. Cela bloque
   les Paramètres communs, l'import et **tout Claude**. Elle doit laisser passer `/api/commun/…`, `/api/mcp` et
   `/api/mcp/oauth/…` : le kit contrôle lui-même ces adresses. Elle reste en place pour les API de FuelLog.
2. `panel/publiques.py` définit déjà `/sante`, `/manifest.webmanifest`, `/apple-touch-icon.png` et `/favicon.ico`. Le
   premier enregistré gagne : **supprime ce fichier**, le kit donne ces adresses.
3. Le kit cherche `icone-maskable.png` ; le fichier s'appelle `icone-maskable-512.png` (404). Renomme-le. Garde aussi
   `icone-192.png`, `icone-512.png` et `apple-touch-icon.png` (180 × 180, sans transparence). Ce sont les icônes de
   secours : le vrai logo vient du hub.

`panel/comptes.py` : `compte_courant()` prend la personne avec `kit.utilisateur()` et `kit.est_admin()`, plus avec
`pa.utilisateur()`. C'est ce qui fait marcher Claude, qui agit pour la personne connectée. Le compte n° 1 (toutes les
données d'aujourd'hui) revient toujours à `FUELLOG_COMPTE_PRINCIPAL`.

Retire l'en-tête `X-Frame-Options: DENY` : la passerelle le règle, pour que le site s'ouvre dans « Mes sites » et dans
Multi-outils. **Garde** `Referrer-Policy: strict-origin-when-cross-origin`, sinon la carte des stations n'affiche plus rien.

## 2. La barre : dessinée par le hub

```python
kit.menu("Historique", "/#historique", icone="clock", onglet=True)
kit.menu("Statistiques", "/#stats", icone="chart", onglet=True)
kit.menu("Stations", "/#stations", icone="compass", onglet=True)
kit.menu("Entretien", "/#entretien", icone="wrench", onglet=True)
kit.menu("Estimation", "/#estimation", icone="zap")
kit.menu("Précision ODB", "/#precision", icone="signal")
```

- Retire de `fuellog.html` : `<aside class="side">`, la barre du haut, `<nav class="tabbar">`, le gabarit `encre-plus`.
  Garde `<div class="app"><div class="main">…`. Pas de `data-page` sur `<body>` : c'est l'ancre qui dit la page. À
  l'ouverture sans ancre, pose `#historique` avec `history.replaceState`, pour que le bon menu s'allume.
- Le nombre de pleins en attente : `Commun.pastille("historique", n)`, à la place de `.fl-n-attente` et `#tab-attente`.
- **« Nouveau plein » est le geste principal.** Il était dans la barre : il doit rester à un appui sur chaque écran, dans
  la page (par exemple à côté du choix du véhicule), avec une classe à toi.
- Retire la recherche Ctrl K (`brancherRecherche`) : elle n'existe que sur le hub.

## 3. Le style : celui du hub, plus de copie

- Supprime `design-encre/`. Chaque page charge seulement
  `<link rel="stylesheet" href="/commun/v1/commun.css">` et `<script src="/commun/v1/commun.js"></script>`, puis la
  feuille et les scripts de FuelLog. Retire aussi le script d'apparence du `<head>`, le manifeste et les icônes liés à la
  main : `commun.js` s'en occupe. `Encre.feuille`, `Encre.confirmer`, `Encre.toast` et l'événement `encre:apparence`
  existent toujours.
- Les icônes propres à FuelLog (`i-fuel`, `i-car`, `i-calc`, `i-target`, `i-pin`, `i-map`, `i-file`, `i-euro`) restent
  dans la page. Vérifie que chaque `ic(...)` trouve bien son dessin : les autres sont dans `/commun/v1/icones.svg`.
- `fuellog.css` ne redéfinit **aucun** élément commun ni jeton. À retirer : `.tab .ti` et `.side-it .fl-n-attente`.
- Retire `majFavicon()` et `_logo.html` s'il ne sert plus : le logo du site vient du hub.
- Aucun vert, aucun flou, aucun effet verre. Les pages prennent toute la largeur (Noë a un écran de 2560 px).
- **Toute explication va dans une bulle « ? »** (`<button type="button" class="q" data-t="Titre" data-d="Texte">?</button>`),
  jamais en texte sous un élément.

## 4. Paramètres : la page commune

`/parametres` contient seulement `<div data-commun-parametres></div>` (modèle : `site-essai/python/templates/parametres.html`).
Le kit apporte Apparence, Mon compte, Écran d'accueil (iPhone, Android, ordinateur), Mes données, Mise à jour, Journal,
Version. Retire les panneaux de FuelLog qui font pareil, et envoie `#reglages…` vers `/parametres`.

Les réglages propres à FuelLog sont des sections `libre=True, admin=False`, dessinées avec `Commun.section(id, dessiner)`
en reprenant `settings.js`. Elles sont **propres à chaque compte** (ne les passe pas en `Reglage`, commun à tout le site) :
- **Saisie d'un plein** : le carburant proposé ;
- **Mes véhicules** ;
- **Types d'entretien** ;
- **Exports** : pleins et entretiens en CSV. L'export en PDF reste sur la page Entretien.

`settings.js` se charge donc aussi sur `/parametres`, sans le reste de la page : vérifie qu'aucun script n'y plante.

**Mes données** : `kit.donnees(exporter, importer)` reprend `backup()` et `data_import()`, factures comprises.
- Pour la personne connectée ; appelé par le hub, sans personne : le compte n° 1.
- `importer(donnees, confirmer)` : d'abord un aperçu (« Remplacer tes 120 pleins par les 118 du fichier ? »), puis
  l'import, avec `sauvegarder("avant-import")` juste avant.
- Les anciens fichiers `.json` de FuelLog (`"app": "fuellog"`) doivent toujours se restaurer : fais comme
  `_brancher_ancien_import` de Ciné.
- Un nom de facture venu du fichier ne sert **jamais** tel quel comme chemin : `os.path.basename` et une extension
  connue. Aujourd'hui, un fichier piégé pourrait écrire hors de `uploads/`.
- Les adresses communes d'export et d'import sont réservées aux admins. Garde donc un export pour les autres personnes
  dans la section Exports.

## 5. Mises à jour et versions

- Supprime `/api/maj` et tout ce qui va avec (`maj-btn`, `mettreAJour`) : c'est l'agent qui met à jour, avec une
  sauvegarde avant et un retour automatique si le site ne redémarre pas.
- `passerelle.json` à la racine (retire `"mcp"` si Noë ne veut pas de Claude, ajoute `"botpanel"` s'il veut un rappel) :

```json
{
  "format": 1,
  "nom": "FuelLog",
  "langage": "python",
  "utilisateur": "fuellog",
  "service": {"type": "systemd", "nom": "fuellog"},
  "installer": [".venv/bin/pip install --quiet -r requirements.txt"],
  "sante": "http://127.0.0.1:8000/sante",
  "sauvegarde": {"chemins": ["data/"], "exclure": ["data/sauvegardes/"]},
  "modules": ["parametres", "apparence", "identite", "compte", "ecran_accueil", "donnees", "maj", "version", "journal", "statut", "aide", "maintenance", "mcp"],
  "nouveautes": "nouveautes.json",
  "idees": "docs/IDEES.md"
}
```

- `nouveautes.json` : `[{"version": "0.9.0", "date": "…", "titre": "FuelLog rejoint la Passerelle", "points": ["…"]}]`.
  Trois nombres. Chaque envoi suivant monte la version (+0.0.1 pour une correction) ; 1.0.0 quand Noë valide.
- Crée `docs/IDEES.md`.

## 6. Claude (sauf si Noë dit non)

Quelques outils courts avec `@kit.outil`, sur les données de la personne connectée à Claude :
- lire : `voir_vehicules`, `voir_pleins`, `statistiques`, `voir_entretiens`, `prix_stations` ;
- modifier : `ajouter_plein`, `completer_plein` (la phase 2 : km total, autonomie restante), `ajouter_entretien`.

Aucun outil qui supprime. Partage le code avec les routes existantes, sans le recopier. Vérifie les valeurs reçues : date,
carburant connu, nombres positifs, véhicule **du compte**. L'outil commun `site` est déjà dans le kit ; ajoute les API
en lecture de FuelLog à `kit.parcours` (pas les stations, qui appellent des services extérieurs).

## 7. Le script de passage : `deploy/passer-au-panel.sh`

Il remplace `deploy/passerelle.sh`. Noë le lance **une fois**, en root, dans le LXC de FuelLog. `/opt/fuellog` est déjà le
dépôt git : rien à déplacer. Usage : `BRANCHE=panel-passerelle bash passer-au-panel.sh son.email@exemple.fr`.

1. **Vérifier avant de toucher à quoi que ce soit** : root, e-mail donné, `/opt/fuellog/.git` présent. Si
   `PASSERELLE_CLE` manque dans `.env`, la demander (saisie cachée) ; sans clé, s'arrêter.
2. Noter le commit en place, puis garder dans `/root/fuellog-avant-panel-<date>/` : la base (copie SQLite propre),
   `uploads/`, `.env` et l'unité systemd.
3. Prendre la branche (`git fetch` puis `git checkout -B`), installer les dépendances.
4. Compléter `.env` sans doublon : `FUELLOG_COMPTE_PRINCIPAL`, `PASSERELLE_URL_SITE`. Mettre les anciens réglages de
   connexion en commentaire, ne rien effacer.
5. `chown -R fuellog:fuellog /opt/fuellog`, redémarrer, attendre `/sante`.
6. **En cas d'échec, tout remettre** : ancien commit, dépendances, `.env`, unité, base. Le site remarche comme avant.
7. Relançable. À la fin, donner aussi la commande pour revenir en arrière à la main.

Lis le port dans l'unité systemd. S'il n'est pas 8000, arrête-toi et dis-le : `passerelle.json` doit porter le même.
Mets `install.sh`, `proxmox/fuellog-lxc.sh` et `.env.example` au même modèle.

## 8. Vérifie, puis livre

En local, avec `PASSERELLE_CLE` vide, `PASSERELLE_DEV_EMAIL=moi@exemple.fr` et `PASSERELLE_DEV_ADMIN=1` :
- `/api/commun/contrat` donne les 6 menus ; `/sante`, `/statut`, le manifeste et les 4 icônes répondent ; enregistrer
  dans Paramètres marche ; `POST /api/mcp` sans jeton rend 401, pas 403 ;
- avec une clé : de faux en-têtes `X-Authentik-*` sans la bonne clé sont refusés (401) ;
- deux e-mails différents : chacun ne voit que ses véhicules, ses pleins et ses factures ;
- **une base créée avec `main`**, puis une créée avec la branche du 4/12, remplies, puis ouvertes avec la nouvelle version : même nombre de véhicules, pleins,
  entretiens, favoris et factures, tous sur le compte de Noë ;
- export puis import, et import d'un ancien fichier `.json` ;
- le script du §7 dans un conteneur d'essai : une fois, deux fois, puis avec un échec provoqué ;
- chaque écran sur ordinateur et téléphone (390 px), en clair et en sombre.

Repasse ta liste du début. Mets à jour `README.md` et `CLAUDE.md` (kit, barre du hub, plus de `design-encre/`). Dans la
pull request : captures et résumé en phrases simples. **Ne fusionne pas.**

## Pour Noë, après (Claude ne fait rien de tout ça)

D'ici là, ne pas utiliser « Mettre à jour » dans les Réglages de FuelLog : le bouton remet la branche `main`, donc l'ancienne
connexion si la version du 4/12 est installée.

1. Dans le LXC de FuelLog, lancer le script du §7. La clé est la ligne `PASSERELLE_CLE=` du `.env` de la Passerelle.
2. Hub → Sites → FuelLog → Modifier : vérifier l'IP et le port, choisir le logo (« Goutte » va bien), le type « Avec un
   agent », et qui peut l'ouvrir.
3. Ouvrir https://fuellog.super-nono.cc. Si l'ancienne connexion apparaît encore, l'adresse passe toujours par l'ancien
   tunnel Cloudflare : retirer sa route et son enregistrement DNS `fuellog`, ainsi que l'application Access.
4. Hub → Sites → FuelLog → « Brancher l'agent » : dossier `/opt/fuellog`, branche `panel-passerelle` ; coller la commande
   dans le LXC.
5. Pare-feu Proxmox : seul le LXC de la Passerelle peut joindre le port de FuelLog.
6. Vérifier ses pleins. Tout est bon : dire « fusionne » dans le projet FuelLog, puis mettre la branche `main` dans le hub.
