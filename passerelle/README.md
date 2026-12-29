# Passerelle super-nono.cc

**Une seule connexion pour tous tes sites.** Authentik connecte les gens une fois
(Google ou e-mail + mot de passe), puis ils ouvrent n'importe quel site
`*.super-nono.cc` sans se reconnecter. Un **hub**, sur `super-nono.cc`, montre à
chacun ses sites, et sert aux admins à ajouter un site, accepter les demandes
d'accès et gérer les membres.

Tout tourne dans **un seul LXC Proxmox** (la « passerelle »), derrière un tunnel
Cloudflare. Les sites restent dans leurs LXC, inchangés : seul le pare-feu
Proxmox change (seule la passerelle entre).

```
Internet → Cloudflare → tunnel → cloudflared → aiguillage ─┬→ Authentik (server:9000) ─┬→ hub (super-nono.cc)
                                                           │   (toutes les personnes)  └→ chaque site (IP:port de son LXC)
                                                           └→ hub ou site, sans identité : jetons (agents, Claude) vers une
                                                              adresse ouverte, et fichiers communs (style, polices)
```

L'aiguillage (`aiguillage/`, un petit nginx) renvoie toute page de connexion d'Authentik vers
`auth.super-nono.cc`, quel que soit le sous-domaine : une seule adresse de retour pour Google. Il compresse aussi les pages, et envoie les
demandes à jeton sans passer par Authentik (pourquoi et comment : `hub/hub/modules/aiguillage/LISEZMOI.md`).

---

## Par où commencer

| Tu veux… | Ouvre |
|---|---|
| **Installer la passerelle**, pas à pas | le guide : [`docs/guide-installation.html`](docs/guide-installation.html) (aussi en page en ligne privée, lien dans le fil du projet) |
| **Créer un nouveau site**, ou faire rejoindre le panel à un site existant | dans le hub : **Sites → Ajouter → Nouveau site** (l'assistant écrit le prompt complet à coller dans le projet du site) |
| **Créer un site : les questions à poser à Noë** (un ou plusieurs comptes, Claude, BotPanel, pages, réglages, données) | [`docs/modules-nouveau-site.md`](docs/modules-nouveau-site.md) |
| **Ajouter les pages d'un site dans la barre** (le hub dessine toute la barre, le site donne seulement ses pages) | [`docs/barre-commune.md`](docs/barre-commune.md) |
| **Utiliser les animations communes**, ou en demander une qui manque | [`docs/animations.md`](docs/animations.md) |
| **Donner notre style à une appli Android** (Monsieur cuisine) : code, logo, règles | [`style-android/LISEZMOI.md`](style-android/LISEZMOI.md) |
| Écrire le code d'un site (kits Python et Node, un seul comportement) | [`kits/LISEZMOI.md`](kits/LISEZMOI.md), exemples dans [`site-essai/`](site-essai/) |
| Comprendre le panel (agent, modules, contrats) | [`panel/ARCHITECTURE.md`](panel/ARCHITECTURE.md) |
| Les décisions de Noë, datées | [`DECISIONS.md`](DECISIONS.md) |
| **Vérifier un site point par point** | demande « vérifie le site X » : Claude passe [`charte/VERIFICATION.md`](charte/VERIFICATION.md) |
| Comprendre comment un site se branche (personnes, adresse locale, API, comptes, groupes, pages publiques) | [`docs/brancher-un-projet.md`](docs/brancher-un-projet.md) |
| Connecter Claude à un site (MCP) | [`docs/mcp-oauth.md`](docs/mcp-oauth.md) |
| Passer un site de Cloudflare Access à la passerelle | [`docs/migrer-un-site.md`](docs/migrer-un-site.md) |

## Projets futurs

Les grosses idées validées par Noë mais **pas encore développées**. Chacune a son cahier des charges dans
[`futur/`](futur/) et sa branche `future/…`, qu'on reprendra le jour où on la lance.

| Projet | Cahier | Branche |
|---|---|---|
| **MultiOutils, le lanceur de tous les sites** : le logiciel PC ouvre les sites dans sa fenêtre, une seule barre, mêmes Paramètres partout (15/12/2026) | [`futur/multioutils-lanceur/`](futur/multioutils-lanceur/) (vue d'ensemble, partie hub, partie MultiOutils) | `future/multioutils-lanceur` |

Les petites idées en attente sont dans [`docs/IDEES.md`](docs/IDEES.md).

## Ce que ça fait

- **Connexion unique** : Authentik, avec Google et e-mail + mot de passe.
- **Inscription sur demande** : formulaire (e-mail, nom, prénom) → notification
  Discord par BotPanel avec **Accepter / Refuser** → la personne reçoit un
  e-mail (Brevo) pour choisir son mot de passe, ou un message de refus.
- **Hub** pensé pour le téléphone, au design « Encre » : boutons vers
  les sites, ajout / modification / suppression d'un site (nom, sous-domaine,
  IP:port), demandes d'accès, membres, journal, réglages d'apparence.
- **Accès par site** : tous les membres, les admins seulement, ou **certains
  groupes** (ex. `famille`). Le hub ne montre à chacun que les sites qu'il peut
  ouvrir.
- **Chemins ouverts sans connexion** par site : notifications, webhooks, MCP,
  pages publiques (salons de jeu par QR code, WebSockets compris).
- **Paramètres dans le hub** : nom, Google, Brevo et BotPanel se changent dans **Paramètres → Connexions**, sans toucher au conteneur.
- **Une seule IA pour tous les sites** : le hub garde la clé Anthropic, un plafond par mois et la dépense de chaque site
  (**Paramètres → Intelligence artificielle**) ; un site demande avec `kit.ia(…)`.
- **Kit pour les projets** : le code prêt à copier pour qu'un site lise
  l'identité, gère ses comptes, accepte des machines et un MCP par OAuth.

## Ordre d'installation (résumé du guide)

1. **Brevo** : authentifier `super-nono.cc`, créer une clé SMTP (expéditeur `noreply@super-nono.cc`).
2. **Google** (facultatif) : identifiants OAuth pour « Se connecter avec Google ».
3. **Cloudflare** : un tunnel, route `*.super-nono.cc` et `super-nono.cc` → `http://server:9000`.
4. **Proxmox** : dans le shell du node, une commande crée le LXC (Debian, nesting + keyctl, 2 cœurs, 4 Go, 16 Go) et lance l'installation :
   `bash -c "$(curl -fsSL https://raw.githubusercontent.com/SuperNon0/site/main/passerelle/proxmox.sh)"`
5. **Installer** : `installer.sh` pose les questions une par une (rien à modifier à la main), démarre et configure Authentik.
6. **Premier essai** : connexion au hub avec ton compte admin.
7. **BotPanel** : notification `hub_demande` avec boutons Accepter / Refuser.
8. **Tes sites** : les ajouter dans le hub, puis fermer leur pare-feu (seule la passerelle entre).
9. **Ménage** : retirer l'ancien Cloudflare Access, site par site.

Ensuite, pour mettre à jour : dans le hub, **Paramètres → Mise à jour** (nouveautés, bouton, statut), ou `./mettre-a-jour.sh` dans le conteneur.

## Ce qu'il y a dans ce dossier

| Chemin | Rôle |
|---|---|
| `compose.yml` | Postgres, Authentik 2026.8 (server + worker), hub, aiguillage (nginx), cloudflared |
| `aiguillage/` | règle nginx : les pages de connexion toujours sur `auth.` (une seule adresse de retour Google) |
| `.env.example` | tous les réglages, commentés |
| `proxmox.sh` | à lancer sur le node Proxmox : crée le LXC puis lance `installer.sh` dedans |
| `installer.sh` | pose les questions (domaine, jeton du tunnel, Google, Brevo, BotPanel), écrit `.env`, installe Docker, démarre et configure Authentik ; `--reglages` pour changer une réponse |
| `mettre-a-jour.sh` | sauvegarde la base, met à jour seulement ce qui a changé (`--tout` : refait tout, images et Authentik) |
| `maj/nettoyer-base.sh` | ménage de la base d'Authentik (vieilles tâches, vieux événements), puis rend la place au disque ; `--leger` : sans bloquer, lancé chaque dimanche par le service `passerelle-menage` |
| `maj/reparer.py` | le bouton **Paramètres → Réparer** du hub : mesure le disque, puis fait seulement les actions sans risque choisies (voir `hub/hub/modules/reparer/LISEZMOI.md`) |
| `maj/installer-menage.sh` | installe les services du ménage du dimanche et du bouton Réparer (à chaque mise à jour) |
| `maj/` | le service systemd qui lance la mise à jour demandée depuis le hub (`agent.sh`, `installer-service.sh`) |
| `hub/` | l'application Flask du hub |
| `hub/hub/configurer.py` | configuration d'Authentik par son API (relançable sans risque) |
| `hub/hub/static/kit/` | **le kit des projets** : `passerelle_auth.py`, `passerelle-auth.ts`, `exemple_comptes.py`, `verifier-site.sh`, `CLAUDE-passerelle.md` |
| `charte/` | **la charte des sites** : ce que tout site doit avoir et comment (`CHARTE.md`), règles pour Claude (`CLAUDE-charte.md`), liste de vérification, et code de référence dans `modeles/` (Paramètres, MCP, notifications, sauvegardes, export, mise à jour avec retour en arrière, statut) |
| `hub/hub/commun/v1/` | **l'interface commune** servie à tous les sites (`/commun/v1/`) : Paramètres, **toute la barre** (`rendu.js`, `Commun.barre`), fenêtres, mise à jour |
| `kits/` | **les kits des sites** (Python et Node) et `cas.json`, le comportement commun |
| `consoles/` | **les consoles des machines** (service à part, dans son propre conteneur) : [`LISEZMOI.md`](consoles/LISEZMOI.md) |
| `agent/` | l'agent du panel (Go, un binaire par LXC, et Windows pour le logiciel MultiOutils) |
| `site-essai/` | les deux sites d'essai (Python et Node), modèles complets d'un site du panel |
| `hub/hub/static/encre/` | **le design Encre 1.6** complet : `LISEZMOI.md`, `demo.html`, `modele.html`, `encre.css`, `encre.js`, `icones.svg`, polices, Tailwind |
| `docs/` | le guide d'installation et les documents ci-dessus |
| `futur/` | les cahiers des charges des projets futurs (voir « Projets futurs ») |
| `prompts/` | les prompts à copier dans Claude Code |

Le kit et le design sont servis par le hub sous `/static/kit/` et `/static/encre/`.

## Les règles à retenir

- **Une chose commune se change dans le hub et arrive seule partout** (barre, menus, bas de barre, style,
  Paramètres communs). Jamais de prompt par site pour ça (Noë, 16/12/2026).
- **Le site ne dessine jamais sa barre** : il déclare ses pages (`kit.menu`), le hub dessine tout
  ([`docs/barre-commune.md`](docs/barre-commune.md)).
- Un site ne croit les en-têtes `X-Authentik-*` **que** si `X-Passerelle-Cle`
  vaut une clé acceptée (celle de `site.json`, sinon `PASSERELLE_CLE`) : sur un chemin public, n'importe qui peut les inventer.
  Le kit s'en charge, ne lis jamais ces en-têtes à la main.
- Pas de page de connexion ni de mot de passe dans les sites.
- Les machines (BotPanel, Home Assistant, autres sites) passent par l'adresse
  locale avec un jeton `SERVICE_JETONS` ; le pare-feu doit les laisser passer.
- Les notifications passent par BotPanel, jamais par Discord en direct.
- Le MCP de chaque site est son propre guichet OAuth : rien à créer dans Authentik.

## Développement

```bash
cd hub && python3 -m venv .venv && . .venv/bin/activate && pip install -r requirements.txt
HUB_DEV=1 DATA_DIR=/tmp/hub flask --app "hub:create_app()" run --port 8000
```

`HUB_DEV=1` simule un visiteur connecté (admin) sans Authentik : jamais en production.

## Sauvegarde

Tout l'état est dans `data/` et `.env`. Sauvegarde le LXC avec Proxmox (vzdump),
ou au minimum ces deux éléments. `mettre-a-jour.sh` garde aussi les 7 derniers
dumps de la base Authentik dans `data/sauvegardes/`.

## Récupérer l'accès administrateur

```bash
docker compose exec worker ak create_recovery_key 60 akadmin
```

Donne un lien de connexion valable une heure (ajoute `https://auth.super-nono.cc` devant).
