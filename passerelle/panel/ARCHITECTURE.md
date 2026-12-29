# Le panel : architecture technique (pour Claude)

Cahier des charges lisible par Noë : https://claude.ai/artifact/3gTbVbCtYJ6pcgzHvRtPzH
Liste de suivi à cocher : [`SUIVI.md`](SUIVI.md). Choix de Noë : 8 décembre 2026.

Ce fichier fixe les **contrats** (adresses, fichiers, formats) entre les quatre pièces.
Un changement de contrat se fait ici d'abord. Tout le texte visible reste en français simple.

## 0. Sur quoi se baser (à lire AVANT de coder quoi que ce soit)

Le panel ne s'invente pas : chaque écran et chaque module part d'un fichier de référence qui existe déjà.
Si le cahier des charges et une référence ne disent pas la même chose, **le cahier gagne** (ce sont les derniers
choix de Noë) et la référence est corrigée dans la même PR. Une fois un module fait sur le hub, **c'est lui** la
référence : `charte/modeles/` renvoie vers lui, jamais deux façons de faire la même option.

### Le style (à suivre à la lettre)

| Quoi | Où | Ce qu'on y prend |
|---|---|---|
| Design Encre 1.4 | `hub/hub/static/encre/LISEZMOI.md` | §2 les règles de Noë, §3 couleurs, §4 polices, §5 formes, §6 barre flottante, §7 briques, §8 comportements, §8 ter apparence partagée, §8 quater fenêtres / aide « ? » / saisies, §11 vérifier |
| Toutes les briques en vrai | `hub/hub/static/encre/demo.html` | le HTML exact de chaque brique (boutons, cartes, listes, `reg-panneau`, feuilles, `bandeau`, `.vide`, squelettes `.sk`) |
| Squelette d'une page | `docs/barre-commune.md` (sites) ; `hub/hub/templates/_base.html` (hub) | la barre entière est posée par le hub (`Commun.barre`) : le site déclare ses pages, sa page garde `.app > .main > .pages` |
| Jetons et briques | `encre.css`, `encre.js`, `icones.svg` | **jamais modifiés ailleurs** ; une brique qui manque s'ajoute dans Encre (version suivante), pas dans un module |
| Écrans actuels du hub | `hub/hub/templates/` (`_base.html`, `_head.html`) et `hub/hub/modules/*/gabarits/` | l'allure à garder : les nouvelles pages du panel leur ressemblent |
| Pages de connexion | `hub/hub/authentik.css` | l'allure RecipeLog en lavande, à ne pas casser |

Règle de Noë : **suivre Encre 1.4 tel quel**, c'est suffisant (fonds bleu nuit ou crème, DM Serif Display, Archivo,
lavande par défaut, 5 couleurs or / ambre / corail / rose / lavande, icônes du sprite, bulles « ? », fenêtres à croix,
jamais `alert()`). Aucun vert. Le seul verre est le verre
teinté de la barre du bas, dans Encre 1.7 (Noë, 26 déc. 2026) : on n'en ajoute pas ailleurs. Les animations
sont celles de `docs/animations.md`.
Pour un graphique : lavande pour « en ligne », corail pour une panne.

### Ce que chaque site doit avoir

| Quoi | Où |
|---|---|
| La charte, fonction par fonction (§1 à §21) | `charte/CHARTE.md` |
| Les règles que Claude suit dans un site | `charte/CLAUDE-charte.md` |
| La liste de contrôle (points A1 à F7) : la vérification en un clic (2.8) renvoie à ces numéros | `charte/VERIFICATION.md` |
| La règle PWA du projet (manifeste, icônes 192/512/maskable, Apple 180 sans transparence, service worker, section « Ajouter à l'écran d'accueil ») | instructions du projet, CHARTE §4 |
| Connexion, clé, machines, MCP | `hub/hub/static/kit/CLAUDE-passerelle.md`, `docs/brancher-un-projet.md`, `docs/mcp-oauth.md` |

### Le code de départ de chaque module

| Module | Code de référence | Charte |
|---|---|---|
| Paramètres (page, groupes, ordre, zone sensible) | `charte/modeles/appli/templates/parametres.html`, `static/commun.js`, `reglages.py` | §3, §19 |
| Apparence, taille du texte | `encre.js` (§8 ter du LISEZMOI), section Apparence de `parametres.html` | §1 |
| Mon compte | `parametres.html` (point C4) | §2 |
| Écran d'accueil (PWA) | `charte/modeles/appli/routes.py` (manifeste, icônes), `marque.py`, `static/sw.js` ; section « Sur le téléphone » du hub (PR #30) | §4 |
| Mes données, sauvegardes | `charte/modeles/appli/donnees.py`, `sauvegardes.py` | §8, §10 |
| Mise à jour | `hub/hub/modules/maj/`, `maj/agent.sh`, `mettre-a-jour.sh`, `charte/modeles/appli/maj.py` | §9, §12 |
| Version et nouveautés | `charte/modeles/appli/nouveautes.py`, `charte/modeles/nouveautes.json` | §11 |
| Journal et erreurs | `charte/modeles/appli/erreurs.py` | §15 |
| Statut, surveillance | `/statut` dans `charte/modeles/appli/routes.py`, `hub/hub/modules/statut/` | §7 |
| Notifications | `charte/modeles/appli/notifications.py`, `hub/hub/botpanel.py` | §5 |
| Claude (MCP) | `charte/modeles/appli/mcp.py`, kit `passerelle_auth.py` | §6, §16 |
| Aide « ? », fenêtres, saisies, états vides | `encre.js` (§8 quater), `demo.html` | §13, §14, §17, §18 |
| Maintenance (nouveau) | brique `bandeau` de `demo.html` | 2.9 du cahier |
| Identité (module à la carte : « Moi seul » = aucune identité lue, « Plusieurs personnes » = données par personne, droits par groupes Authentik), clé par site | `hub/hub/identite.py`, kit `passerelle_auth.py` / `passerelle-auth.ts` | §2 |
| Installation Proxmox d'un LXC | `charte/modeles/deploy/proxmox.sh`, `passerelle/proxmox.sh` | §20 |
| Idées | `charte/modeles/docs/IDEES.md` | §21 |
| Sites, demandes, membres, journal (déjà là) | `hub/hub/modules/sites/`, `demandes/`, `membres/`, `journal/` (+ `hub/hub/sites.py`) | rangés en modules à l'étape 1, comportement inchangé |

Les modèles sont écrits en Python / Flask. Le kit Node reprend **les mêmes adresses, le même HTML et le même comportement**.

## 1. Les pièces

| Pièce | Où | Langage |
|---|---|---|
| Hub (panel) | `passerelle/hub/hub/` (LXC passerelle, Docker) | Python / Flask |
| Agent | `passerelle/agent/` → un binaire statique `passerelle-agent` dans chaque LXC | Go (aucune dépendance à l'exécution) |
| Kits | `passerelle/kits/python/`, `passerelle/kits/node/` | Python, Node |
| Interface commune | `passerelle/hub/hub/static/encre/` + `passerelle/hub/hub/commun/` → servie sous `/commun/v1/` | CSS / JS |
| Site d'essai | `passerelle/site-essai/python/`, `passerelle/site-essai/node/` | Python, Node |

## 2. Règles de sécurité (non négociables)

- Un site ne croit `X-Authentik-*` que si `X-Passerelle-Cle` vaut **sa** clé d'en-tête (comparaison à temps constant).
  Authentik fige l'en-tête au moment de la connexion (un mapping changé ne vaut qu'aux connexions suivantes) :
  après « Régénérer », l'ancienne clé reste donc acceptée le temps d'une connexion (`DUREE_SESSION`, 30 jours),
  puis disparaît d'elle-même (`jusqua` dans `site.json`). Une révocation coupe tout de suite (site.json sans clé).
  Les sites pas encore migrés gardent `PASSERELLE_CLE` commune jusqu'à leur tour ; la clé du site n'est posée dans
  Authentik que quand l'agent annonce le module `identite` (le kit lit alors `site.json`), et la clé commune reste
  acceptée ensuite le temps d'une connexion.
- L'agent parle au hub en `https://` seulement (`http://` refusé, sauf vers 127.0.0.1 pour les essais).
- L'agent appelle le hub (sortant). Aucun port ouvert dans les LXC. Le pare-feu Proxmox ne change pas.
- L'agent n'exécute **que** les actions de la liste fermée (§4). Les commandes d'installation viennent du
  `passerelle.json` **du dépôt du site**, jamais du hub. Le code d'une mise à jour vient de GitHub.
- Auto-mise à jour de l'agent : binaire téléchargé sur le hub, accepté seulement si son SHA-256 est dans
  `passerelle/agent/SHA256SUMS` lu sur GitHub (raw, branche suivie). Construction reproductible :
  `CGO_ENABLED=0 go build -trimpath -buildvcs=false -ldflags "-s -w -buildid="`, version de Go fixée.
- Jetons de 256 bits, comparés à temps constant, jamais dans une adresse ni dans un journal.
- Les appels qui modifient (`POST`, `PUT`, `DELETE`) des kits exigent `X-Site: 1` (humain) ou le Bearer du hub.
- Aucune liste de personnes ni de rôles dans le hub ou les sites : Authentik est la seule source.
- Notifications seulement par BotPanel. Tâches de fond lancées une seule fois malgré plusieurs processus gunicorn (verrou de fichier).

## 3. Secrets par site

| Secret | Sert à | Où il vit |
|---|---|---|
| `cle_entete` | Authentik → site (`X-Passerelle-Cle`) | hub (table `agents`), mapping Authentik « Passerelle : clé <slug> », `site.json` |
| `jeton` | agent et kit → hub ; hub → kit (adresse locale) | hub (table `agents`), `/etc/passerelle-agent/agent.json`, `site.json` |

« Régénérer » change les deux ; « Révoquer » les coupe et déconnecte l'agent, mais le site reste ouvert : il repasse
sur la clé commune (`PASSERELLE_CLE`), comme un site pas branché (16/12/2026). Un `site.json` illisible fait pareil.

## 4. Agent

Fichiers dans le LXC :

```
/usr/local/bin/passerelle-agent
/etc/passerelle-agent/agent.json        {"hub": "https://super-nono.cc", "jeton": "…", "dossier": "/opt/cine", "branche": "main"}   0600 root
/var/lib/passerelle-agent/site.json     lu par le kit (0640 root:passerelle)
/var/lib/passerelle-agent/commun/v1/…   copie de l'interface commune
/var/lib/passerelle-agent/sauvegardes/  <date>-<raison>.tar.gz (10 gardées par défaut)
/etc/systemd/system/passerelle-agent.service
```

Installation (commande donnée par le hub, à coller en root dans le LXC) :
`curl -fsSL https://super-nono.cc/agent/installer.sh | bash -s -- --jeton <jeton> --dossier <dossier du site>`

Protocole (HTTPS, JSON, `Authorization: Bearer <jeton>`, chemins ouverts dans Authentik) :

- `POST /api/agent/v1/battement` toutes les `attente` secondes (15 au calme, 5 quand on regarde le panel ; agent 1.7.0) :
  envoi `{"agent": "1.0.0", "etat": {...}, "resultats": [{"ordre": 12, "etat": "en_cours|fini|echec", "journal": "lignes ajoutées", "resultat": {...}}]}`,
  réponse `{"ordres": [{"id": 12, "action": "mettre_a_jour", "params": {}}], "config": "<empreinte>", "commun": "<empreinte>", "agent_voulu": "1.0.1", "attente": 15}`.
- `GET /api/agent/v1/config` → contenu de `site.json` quand l'empreinte change.
- `GET /commun/v1/manifeste.json` puis les fichiers dont l'empreinte a changé.
- `GET /agent/passerelle-agent-linux-<arch>` et `/agent/installer.sh` (publics).

Actions (liste fermée) : `etat`, `chercher_maj`, `mettre_a_jour`, `revenir`, `redemarrer`, `sauvegarder`,
`lister_sauvegardes`, `restaurer` et `supprimer_sauvegarde` (param `id` vérifié par expression régulière), `journal_service` (param `lignes` ≤ 500),
`lire_idees`, `appliquer_config`, `copier_commun`, `maj_agent`. Une seule action lourde à la fois par site.

`mettre_a_jour` : sauvegarde (raison `avant-maj`) → note `git rev-parse HEAD` → `git fetch origin +refs/heads/<branche>:refs/remotes/origin/<branche>` (marche aussi dans un dépôt cloné avec une seule branche) + `git merge --ff-only origin/<branche>`
(si le code installé n'est pas dans l'histoire de GitHub, l'ancien reste dans la branche `avant-passerelle` et on prend celui de GitHub)
→ commandes `installer` → redémarrage → `GET sante` jusqu'à 120 s → sinon `git reset --hard <ancienne>`, restauration de la
sauvegarde, `installer`, redémarrage, résultat `echec` (le hub envoie `site_maj_annulee`). Le `.env` n'est jamais touché.

### 4 bis. Agent d'un logiciel PC (genre `logiciel`, lanceur MultiOutils)

Même code Go, compilé pour Windows (`passerelle-agent-windows-amd64.exe`, dans `SHA256SUMS`). Installation sans droits
d'administrateur, une ligne PowerShell donnée par le hub :
`& ([scriptblock]::Create((irm https://super-nono.cc/agent/installer.ps1))) -Jeton <jeton> -Dossier '<dossier du logiciel>'`.
Fichiers dans `%APPDATA%\MultiOutils\passerelle\` (`agent.json`, `site.json`, `commun/`). Le logiciel lance l'agent et
l'arrête avec lui : pas de service, de sauvegarde, de retour en arrière, de redémarrage ni de DNS (actions refusées).
Le logiciel parle à l'agent par fichiers dans ce dossier : `maj-dispo.json` (`{"version"}` : nouvelle version trouvée),
`demande-maj.json` (écrit par l'agent : lancer la mise à jour), `erreurs.jsonl` (une erreur par ligne). La version et
les nouveautés viennent du fichier `nouveautes` du `passerelle.json` (changelog du logiciel, converti au format de la
charte). Le battement porte en plus `nouveautes` et `erreurs` (le hub ne peut pas appeler un PC).

## 5. `passerelle.json` (racine du dépôt de chaque site)

```json
{
  "format": 1,
  "nom": "Ciné",
  "langage": "python",
  "utilisateur": "cine",
  "service": {"type": "systemd", "nom": "cinetheque"},
  "installer": ["pip install -r requirements.txt"],
  "sante": "http://127.0.0.1:8000/sante",
  "sauvegarde": {"avant": ["python -m passerelle_kit copie-propre data/.copie-propre"], "chemins": ["data/"], "exclure": ["data/sauvegardes/"]},
  "modules": ["parametres", "apparence", "identite", "compte", "ecran_accueil", "donnees", "maj", "version", "journal", "statut", "mcp", "aide", "maintenance"],
  "nouveautes": "nouveautes.json",
  "idees": "docs/IDEES.md"
}
```

`service.type` : `systemd` (nom du service), `docker-compose` (`dossier`, et `services` à redémarrer, vide = tous ;
« redémarrer » = `up -d` puis `restart`) ou `aucun`. `sante` peut contenir `{hub}` (l'adresse du hub). La passerelle
elle-même a son `passerelle.json` à la racine du dépôt (installer = `passerelle/maj/apres-git.sh`).
`suivre` (facultatif) : quand le site est un sous-dossier d'un dépôt partagé, les autres dossiers du dépôt dont il
dépend (chemins vus du dossier du site, ex. `["../../kits/python"]`). Seuls les changements du dossier du site et de
ceux-là comptent comme « mise à jour » ; l'agent note le commit sur lequel CE site a démarré (`en_place`), pour qu'un
autre site du même dépôt qui avance le code ne le fasse pas passer pour « déjà à jour » (agent 1.2.1).
`commit_en_place` (facultatif, agent 1.5.3) : un fichier où l'installation du site note elle-même le commit installé, à la
fin. Il passe avant celui gardé par l'agent : la version affichée reste juste après une mise à jour à la main. La
Passerelle s'en sert (`passerelle/data/panel/commit-en-place`, écrit par `maj/apres-git.sh`).
`modules` = ce que le site **sait** faire. Deux sortes (Noë, 9/12/2026) :
- **la base**, toujours là sur chaque site, sans interrupteur : Paramètres, Apparence, Identité, Mon compte,
  Écran d'accueil, Mes données, Mise à jour, Version et nouveautés, Journal et erreurs, Statut, Aide « ? »,
  Maintenance. Le hub refuse de les couper (422) et les envoie toujours `actif: true` ; les kits ignorent un
  `actif: false` venu pour eux ;
- **à la carte**, choisis avec Noë à la création du site (plus d'onglet Modules depuis le 17/12/2026) : Claude (MCP), BotPanel, plus
  « Comptes » (l'option Moi seul / Plusieurs personnes du module Identité). Les prochains se décident avec Noë.

## 6. `site.json` (écrit par l'agent, lu par le kit)

```json
{
  "format": 1,
  "site": "cine",
  "hub": "https://super-nono.cc",
  "jeton": "…",
  "cles": [{"valeur": "…"}, {"valeur": "…", "jusqua": "2026-12-09T10:02:00Z"}],
  "modules": {"donnees": {"actif": true, "options": {"import": false}}},
  "maintenance": {"actif": false, "message": "", "fin": null},
  "comptes": [{"id": "lea@exemple.fr", "nom": "Léa", "email": "lea@exemple.fr", "groupes": ["famille"], "admin": false}],
  "commun": {"version": "v1", "empreinte": "…", "versions": {"v1": "…"}},
  "groupes": {"admins": "authentik Admins"}
}
```

Le kit relit ce fichier quand sa date change (au plus une fois par seconde). S'il manque : mode « ancien » (`PASSERELLE_CLE`).
`commun.versions` : toutes les versions de l'interface commune publiées, avec leur empreinte ; l'agent garde une copie de
chacune dans `/var/lib/passerelle-agent/commun/<version>` (lien qui bascule d'un coup, fichiers vérifiés par SHA-256).
`modules.identite.options.mode` : `seul` ou `plusieurs` (« Qui utilise ce site », fiche → Modules).
`comptes` : les personnes qui ouvrent le site (module `comptes` du hub, toutes les 5 min et après Accès), lues par `kit.comptes()`.
Registre de données (modules qui se parlent, brique 2) : propre à chaque site, dans `registre.sqlite` du dossier de données
du kit ; les types déclarés partent dans `/api/commun/contrat` (`types`), les fiches dans l'export de Mes données.

## 7. Adresses des kits (identiques en Python et en Node)

| Adresse | Qui | Rôle |
|---|---|---|
| `GET /sante` | tous (adresse locale) | `ok` |
| `GET /statut` | hub | `{"ok", "version", "maintenance", "problemes": [], "erreurs_1h"}` |
| `GET /api/commun/contrat` | hub, page | site, version, modules allumés et options, sections et réglages déclarés, `menus` (pages déclarées par `kit.menu`, dessinées par le hub en barre commune : `docs/barre-commune.md`) |
| `GET /api/commun/version` | personne connectée | version du site (la page voit qu'il a été mis à jour) |
| `GET/PUT /api/commun/reglages` | admin, hub | réglages du site (enregistrés passent avant le `.env`) |
| `GET/PUT /api/commun/apparence` | personne connectée | relais vers le hub (compte de la personne) |
| `GET /api/commun/mes-sites` | personne connectée | relais vers le hub (lanceur) |
| `GET /api/commun/erreurs` | admin, hub | 50 dernières erreurs |
| `GET /api/commun/nouveautes` | tous connectés, hub | `nouveautes.json` |
| `GET /api/commun/donnees/export`, `POST …/import` | admin | format commun `<site>-export/1`, aperçu puis confirmation |
| `/commun/v1/*` | tous | interface commune depuis la copie de l'agent |
| `/api/mcp` + guichet OAuth | Claude | outil commun `site` + outils du site |

Le hub appelle le kit par l'adresse locale du site avec `Authorization: Bearer <jeton>`.
Le kit relaie vers le hub (`/api/site/v1/apparence`, `/api/site/v1/mes-sites`) avec le même jeton, et la personne qu'il a
vérifiée dans `X-Passerelle-Pour` (adresse) et `X-Passerelle-Groupes` (jamais dans l'adresse de l'appel).
Les envois des pages vers `/api/commun/*` portent `X-Site: 1`. Fait à l'étape 3 : kit Python `kits/python/passerelle_kit.py`.
Fait à l'étape 4 : kit Node `kits/node/passerelle-kit.ts` (Node ≥ 22.18, Express 5), MCP dans les deux kits (outil `site` :
etat, journal, verifier, mettre_a_jour, revenir ; ces deux derniers passent par `POST /api/site/v1/ordres` du hub, admin,
`confirm="OUI"`), `/reglages` → `/parametres`. Un seul comportement : `kits/cas.json` (48 cas) passe sur les deux kits
(`python3 kits/tester.py python|node`). Le hub sert les kits sans connexion : `/kit/<python|node>/<fichier>`.
Deux agents dans un LXC : `installer.sh --instance <nom>` (configuration, état et service à part) ; le site lit alors
`PASSERELLE_SITE_JSON=/var/lib/passerelle-agent-<nom>/site.json`. `site.json` porte aussi `lien` (adresse publique).

## 8. Adresses du hub (nouvelles)

Faites à l'étape 2 : `/api/agent/v1/battement`, `/api/agent/v1/config`, `/agent/installer.sh`,
`/agent/passerelle-agent-linux-(amd64|arm64)` (ouvertes, `SKIP_HUB`) ; `/panel`, `/panel/sites/<id>`, `/panel/alertes` ;
API admins `/api/panel/…` (agent, ordres, tout, maintenance, modules, réglages) et `/api/proxmox/…`.
Le site 0 est la passerelle elle-même (son agent met le hub à jour).
Faites à l'étape 3 : `/commun/<v>/manifeste.json` et `/commun/<v>/<fichier>` (module `commun`), `/api/lanceur`,
`/api/site/v1/mes-sites`, `GET/PUT /api/site/v1/apparence`, `/api/panel/sites/<id>/commun/contrat|reglages|erreurs|nouveautes`.

Ouvertes dans Authentik (protégées par jeton) : `/api/agent/v1/*`, `/api/site/v1/*` (apparence, mes-sites, ordre depuis le MCP d'un site),
`/commun/v1/*`, `/agent/*`. Derrière Authentik (admins) : `/panel` (tableau de bord), `/panel/sites/<id>` (fiche),
`/panel/erreurs`, `/panel/alertes`, `/panel/acces`, `/panel/idees`, `/panel/nouveautes`, `/panel/nouveau`, `/panel/verification`,
Réglages → Proxmox, Réglages → Mise à jour (branche suivie). Personne connectée : `GET/PUT /api/apparence`.
Faites à l'étape 4 : `GET /api/site/v1/etat`, `POST /api/site/v1/ordres` (outil MCP `site`), `/kit/<langage>/<fichier>`
(ouvert), `POST /api/panel/nouveau` (assistant), `/api/panel/acces/…`, `/api/panel/verification[/<id>]`,
`/api/panel/erreurs/…`, `/api/panel/idees/relever`, et le connecteur MCP du hub (`/api/mcp` + guichet OAuth, un seul
outil `sites`). Supprimer un site efface aussi toute ligne des modules qui le concerne (`sites.nettoyer`).

## 9. Modules

Un module = un dossier `hub/hub/modules/<id>/` : `__init__.py` (Blueprint `bp` + `CONTRAT`), `gabarits/<id>/`,
`static/<id>.js` (tous réunis dans `/static/modules.js`), `LISEZMOI.md`. Registre : `hub/hub/modules/__init__.py`
(liste `MODULES`, ordre des menus). Fait à l'étape 1 : socle, statut, ecran_accueil, apparence, compte, accueil,
sites, demandes, membres, journal, brancher, connexions, notifications, maj, version, aide, parametres.
Fait à l'étape 2 : alertes, agents, maintenance, disponibilite, panel, proxmox. Fait à l'étape 3 : commun (interface commune, relais, fiche → site). Fait à l'étape 4 : erreurs, nouveautes, idees,
acces, verification, mcp, nouveau. Un module peut ajouter des clés au
`site.json` d'un site (`Contrat.site_json`).

```python
CONTRAT = Contrat(
    id="journal", titre="Journal", commun=True, description="Qui a changé quoi, et quand.",
    sections=[Section("journal", "Journal", "clock", "administration", "journal/section.html",
                      sous="Qui a changé quoi", ordre=50, admin=True, contexte=lambda: {...})],
    nav=[Nav("Journal", "/admin/journal", "clock", "journal", admin=True, zone="outils")],
    raccourcis=lambda v: [...],      # recherche rapide (Ctrl K)
    statut=lambda: [],               # problèmes ajoutés à /statut
    schema="CREATE TABLE …", migrer=lambda db: ..., demarrer=lambda app: ..., js=False,
)
```

Les réglages par module (`reglages` : clé, type, défaut, phrase, aide) arrivent avec l'étape 2.

Groupes de Paramètres (ordre de la charte) : `compte` (Apparence, Mon compte, Écran d'accueil), `site`,
`administration` (Notifications, Claude, Mes données, Mise à jour, Journal, Maintenance), `version`, `aide`.

## 10. Tâches de fond (une seule fois, verrou de fichier)

surveillance 60 s (mesures → disponibilité 3.2), erreurs des sites 60 s, veille des agents 5 s (muet > 1 min →
« Déconnecté », alerte après 10 min, rien les 45 s après le démarrage du hub ; l'agent réessaie toutes les 15 s au plus),
nouveautés 1 h, recherche de mises à jour 6 h (par les agents), fin automatique de maintenance, renvoi des alertes ratées,
compactage des mesures (1 fois par jour : par heure après 2 jours, effacées après 30 jours).

## 11. Proxmox (3.5)

Réglages → Proxmox : adresse (`https://<ip>:8006`), identifiant du jeton (`hub@pve!panel`), secret, empreinte TLS.
Rôle conseillé `PasserelleHub` = `VM.Audit` + `VM.PowerMgmt` sur `/vms`. Appels : `GET /nodes/<n>/lxc/<id>/status/current`,
`POST …/status/reboot`, `POST …/status/start`. Numéro du conteneur retrouvé par l'IP (`/cluster/resources` + config `net0`) ou choisi.

## 12. Notifications BotPanel (à créer par Noë)

`site_en_panne`, `site_retabli`, `site_maj_annulee`, `site_maj_reussie`, `agent_deconnecte`, `site_erreurs_en_boucle`, `sauvegarde_ratee`.
Variables : `{var:site}`, `{var:message}`, `{var:depuis}`, `{var:version}`.
