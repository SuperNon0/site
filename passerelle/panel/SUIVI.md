# Suivi du panel : la liste à cocher

Une ligne = une exigence du cahier des charges (https://claude.ai/artifact/3gTbVbCtYJ6pcgzHvRtPzH)
et son test. Claude coche **seulement** quand le test est passé, et écrit où et comment en fin de ligne.
« (avec Noë) » = se vérifie sur le vrai matériel de Noë (iPhone, Proxmox, BotPanel, Authentik en service).
Contrats techniques : [`ARCHITECTURE.md`](ARCHITECTURE.md).

Branche : `main` (le panel a été fusionné le 15/12/2026, avec l'accord de Noë). Nouveau travail : une branche à part, fusionnée quand Noë dit « fusionne ».
Exclus par Noë : 3.1 (mises à jour la nuit), 3.4 (copie hors serveur : OVH suffit), 3.6 (recherche, pas pour le moment).

---

## Étape 0 : préparation

- [x] Branche créée depuis la PR 34 (charte, Encre 1.4, surveillance) et `main` fusionnée dedans, sans conflit.
- [x] Cahier des charges écrit et montré à Noë.
- [x] Noë a validé le cahier des charges (8 déc. 2026, 21 h 26).

## Étape 1 : le hub en modules (1.1, 1.7, 2.10)

**1.1 Hub propre, en modules**
- [x] Un dossier par module dans `hub/hub/modules/`, chacun avec son `CONTRAT` et son `LISEZMOI.md`.
- [x] Registre unique qui branche les modules au démarrage.
- [x] Le hub utilise la page Paramètres commune (groupes et ordre de la charte).
- [x] Tâches de fond lancées une seule fois malgré 2 processus gunicorn.
- [x] Test : chaque module se charge et ses adresses répondent (pytest).
- [x] Test : un réglage enregistré passe avant le `.env` (pytest).
- [ ] Test : rien de cassé : connexion (en-têtes), demande d'accès, ajout / modification / suppression de site, mise à jour actuelle (pytest + essai manuel).
  - [x] pytest (26 tests) ; essai dans un vrai navigateur (gunicorn 2 processus, 12 pages, aucune erreur JS).
  - [ ] Essai sur le vrai hub (Noë, avec « Branche suivie » ou après fusion).
- [x] Test : captures Paramètres 360 px et ordinateur, clair et sombre.

**1.7 Apparence partagée**
- [x] Choix (couleur, thème) gardé sur le compte au hub (`GET/PUT /api/apparence`).
- [x] Cookie commun `.super-nono.cc` appliqué avant l'affichage, sans flash.
- [x] Lavande par défaut ; 5 couleurs (or, ambre, corail, rose, lavande) ; aucun vert, aucun effet verre.
- [x] Test : changement dans un onglet, autre onglet et autre navigateur prennent le même choix (Playwright, sur le compte ; le cookie de domaine se vérifie sur super-nono.cc).
- [ ] Test (avec Noë) : appli iPhone du hub.

**2.10 Taille du texte et confort**
- [x] Taille du texte (4 crans), contraste renforcé, animations réduites, partagés comme l'apparence.
- [x] Test : plus grand cran, rien ne déborde à 360 px, clair et sombre.

**À faire à la fusion de l'étape 1**
- [ ] Republier le guide d'installation en ligne (« Réglages » devient « Paramètres »).
- [ ] Prompts par site pour Encre 1.5 (taille du texte, contraste, animations) : seulement quand l'interface servie par le hub (étape 3) ne les rend pas inutiles.

**À faire à la fusion de l'étape 2**
- [ ] Guide d'installation : une phase « Panel » (brancher l'agent sur la passerelle : Panel → Passerelle → Clé, commande à coller dans le LXC 115 ; créer dans BotPanel `site_maj_reussie`, `site_maj_annulee`, `agent_deconnecte`, `sauvegarde_ratee` ; jeton Proxmox limité), puis republier.
- [ ] Relancer `configurer` (fait par `mettre-a-jour.sh`) : le compte « hub » reçoit les droits sur les mappings (clé par site).

## Étape 2 : le panel (1.4, 1.5, 1.6, 1.8, 2.3, 2.9, 3.2, 3.3, 3.5)

**1.4 Agent**
- [x] Binaire Go unique, construction reproductible, `SHA256SUMS` dans le dépôt.
- [ ] « Brancher l'agent » : commande à coller ; service systemd ; « Connecté » en moins de 10 s.
- [x] Liste fermée d'actions ; toute autre action refusée.
- [x] « Régénérer la clé », « Révoquer ».
- [x] Auto-mise à jour vérifiée par l'empreinte publiée sur GitHub.
- [x] Le hub sert le binaire et `installer.sh` (chemins publics).
- [x] Test : `go test` de chaque action.
- [ ] Test : essai complet hub + agent + site d'essai (fait en local le 8/12 avec un faux site : connecté en 0,3 s, sauvegarde, recherche, mise à jour, action inconnue refusée, faux binaire refusé, agent arrêté → « Déconnecté » en 22 s + alerte, régénérer → ancien jeton refusé ; à refaire avec le vrai site d'essai à l'étape 3) (connexion, agent arrêté → « Déconnecté » < 30 s + alerte, régénérer → ancien jeton refusé, révoquer, action inconnue refusée, faux binaire refusé).

**1.5 Mises à jour pilotées**
- [x] « Mettre à jour » (avec nouveautés), « Revenir à la version précédente », « Tout mettre à jour » (saute la maintenance).
- [x] Ordre : sauvegarde → note de version → GitHub → installer → redémarrer → `/sante` 120 s → sinon retour + données d'avant + `site_maj_annulee`.
- [x] `.env` jamais touché ; aucune mise à jour automatique (seulement recherche toutes les 6 h).
- [x] Avancement en direct dans le hub.
- [x] Réglage « Branche suivie » (main par défaut).
- [ ] Le hub se met à jour par son propre agent ; l'ancien `maj/agent.sh` retiré seulement après.
- [x] Test : bonne version → réussie ; version qui ne démarre pas → retour, données intactes, notification.
- [x] Test : « Tout mettre à jour » avec un site en maintenance → sauté.

**1.6 Une clé par site**
- [x] Mapping Authentik par site (« Passerelle : clé <slug> ») créé et réparé par `configurer`.
- [x] Le kit lit la clé dans `site.json` ; ancienne clé acceptée le temps d'une connexion (30 j, voir ARCHITECTURE §2) après « Régénérer », coupée après « Révoquer » (le site repasse sur la clé commune, 16/12/2026).
- [x] Sites non migrés : clé commune toujours valable.
- [x] Test : faux en-têtes sans clé → 401 ; clé d'un autre site → 401 ; bonne clé → OK ; ancienne clé refusée une fois son délai passé (Python et Node).
- [x] `CLAUDE.md`, kit et `CLAUDE-passerelle.md` mis à jour (règle de la clé par site).

**1.8 Tableau de bord**
- [x] Carte par site : agent, en ligne / panne, maintenance, version et date, temps de réponse, nouvelle version, disque, dernière sauvegarde, boutons.
- [x] Fiche du site avec onglets : Résumé, Paramètres, Modules, Sauvegardes, Journal, Accès, Vérification, Proxmox, Clé.
- [x] Mise à jour de la page sans recharger.
- [ ] Test : site d'essai arrêté → « En panne » + notification ; agent arrêté → « Déconnecté ».
- [x] Test : captures téléphone et ordinateur.

**2.3 Sauvegardes**
- [x] Faites par l'agent dans chaque LXC ; liste (date, taille, raison) ; « Sauvegarder maintenant », « Restaurer », « Tout sauvegarder ».
- [x] 10 gardées par site (réglable dans le hub).
- [ ] Copie propre de la base par le kit avant l'archive (commande `avant` du `passerelle.json`).
- [x] « Restaurer » : confirmation, sauvegarde de l'état actuel d'abord, vérification `/sante` après.
- [ ] Passerelle : base Authentik + `data/`.
- [x] Test : sauvegarder, modifier, restaurer → données d'avant.
- [x] Test : sauvegarde abîmée → refusée, site intact.

**2.9 Maintenance**
- [x] Interrupteur sur la fiche et la carte ; message ; fin automatique.
- [ ] Bandeau sur le site pour tous ; aucune alerte de panne ; sauté par « Tout mettre à jour ».
- [ ] Test : allumée → bandeau, panne sans alerte ; éteinte ou fin auto → bandeau parti, alertes revenues.

**3.2 Disponibilité 30 jours**
- [x] Mesures gardées ; % sur 24 h, 7 j, 30 j ; temps moyen ; liste des pannes ; graphique (lavande, pannes en corail, pas de vert).
- [x] Compactage par heure après 2 jours, effacement après 30 jours.
- [x] Test : données de test aux pannes connues → chiffres justes.

**3.3 Historique des alertes**
- [x] Chaque alerte gardée (date, site, type, message, envoi réussi ou non) ; page « Alertes » avec filtre.
- [x] Alerte ratée en rouge, renvoyée plus tard.
- [x] Test : panne → deux lignes ; BotPanel coupé → ligne rouge puis envoyée.

**3.5 Proxmox**
- [x] Réglages → Proxmox (adresse, jeton, empreinte) ; guide de création de la clé limitée (`VM.Audit` + `VM.PowerMgmt`).
- [x] Fiche : processeur, mémoire, disque, durée ; « Redémarrer le conteneur » (confirmation), « Démarrer ».
- [x] Numéro du conteneur retrouvé par l'IP, sinon choisi.
- [x] Test : réponses Proxmox simulées (pytest).
- [ ] Test (avec Noë) : sur son Proxmox, conteneur d'essai ; mauvais droits → message clair.

## Étape 3 : l'interface servie par le hub (1.2, 1.3, 2.2, 2.6, 3.8)

**1.2 Interface commune**
- [x] `/commun/v1/` + `manifeste.json` (empreintes) servis par le hub.
- [x] L'agent copie l'interface en moins d'une minute après un changement ; le site la sert depuis sa propre adresse.
- [x] Deux lignes à mettre dans l'en-tête d'une page de site.
- [x] Rechargement sans perte (tout seul si rien n'est en cours, sinon « Recharger »).
- [x] Test : couleur changée sur le hub → site d'essai à jour en moins d'une minute.
- [x] Test : hub arrêté → site d'essai marche.
- [x] Test : v2 publiée → v1 toujours servie.

**1.3 Sections et modules propres**
- [x] Réglages déclarés en une ligne (nom, type, défaut, phrase, aide « ? ») dessinés comme les communs.
- [x] Section dessinée par le site lui-même.
- [x] Module commun réglable ou éteint par site ; aucune valeur bloquée.
- [x] Test : section « Essai » (texte, interrupteur, liste) + section libre ; mêmes résultats depuis le site et le hub ; Mes données éteint → disparaît des deux côtés.

**1.3 bis Une personne ou plusieurs (module Identité)**
- [x] Choix par site « Qui utilise ce site » : « Moi seul » (aucune identité lue, pas de Mon compte) ou « Plusieurs personnes » (identité lue, données par personne, droits par groupes Authentik).
- [x] Aucun compte ni mot de passe dans les sites ; l'entrée se règle dans Accès (2.7).
- [x] Test : site d'essai dans les deux modes ; deux comptes de test ont chacun leurs données. *(tests du kit, comptes simulés ; à refaire avec de vrais comptes Authentik)*

**2.2 Réglages d'un site depuis le hub**
- [x] Onglet Paramètres de la fiche = mêmes sections, mêmes bulles « ? » ; aucune copie gardée par le hub.
- [x] Test : changement sur le hub → visible sur le site, et l'inverse.

**2.6 Lanceur**
- [x] Logo en haut de chaque site → liste de mes sites (même filtre que l'accueil), site actuel en avant.
- [x] Même fenêtre par défaut ; appui long / Ctrl+clic → à part ; chaque site garde son adresse et son appli.
- [x] Test : hub → essai Python → essai Node → retour, téléphone et ordinateur ; site interdit absent. *(étape 4 : le lanceur du site Node relaie la même liste ; « Secret », réservé aux admins, absent pour un membre)*

**3.8 Site d'essai**
- [x] `site-essai/python/` : modules communs + section « Essai » + bouton « Provoquer une erreur » ; règle PWA complète.
- [x] Commande de création du petit LXC (1 cœur, 512 Mo), adresses essai et essai-node, admins seulement. *(`site-essai/creer-lxc.sh`, essai Python ; essai-node s’ajoute à l’étape 4)*
- [ ] Test (avec Noë) : installé dans son LXC, agent connecté.

## Étape 4 : le reste (1.9, 2.1, 2.4, 2.5, 2.7, 2.8, 3.7, MCP)

**1.9 Kits**
- [x] Kit Python (Flask, notes FastAPI) et kit Node (Express, notes Next.js) avec les adresses de `ARCHITECTURE.md` §7. *(`kits/python/`, `kits/node/` ; servis aussi par le hub sur `/kit/<langage>/<fichier>`)*
- [x] Une seule liste de cas de test (JSON) passée sur les deux kits. *(`kits/cas.json`, 48 cas, `kits/tester.py`)*
- [x] `site-essai/node/` identique à l'écran à la version Python. *(mêmes pages et fichiers ; second agent dans le même LXC avec `--instance essai-node`)*
- [x] Ancien kit toujours téléchargeable. *(`/static/kit/`)*
- [x] Test : même liste verte sur les deux kits. *(48/48 Python, 48/48 Node)*

**2.1 Assistant « Nouveau site »**
- [x] Étapes : nom, sous-domaine, IP:port, langage, modules → accès Authentik, clé, commande de l'agent, `passerelle.json`, prompt prêt à coller. *(`/panel/nouveau`, module `nouveau`)*
- [x] Test : « essai-2 » créé puis supprimé, tout est nettoyé. *(`tests/test_nouveau.py`, Authentik simulé ; « Essai Node » créé avec l'assistant dans l'essai de bout en bout. À refaire avec Noë sur le vrai Authentik)*

**2.4 Journal des erreurs regroupé**
- [x] Page « Erreurs » : tous les sites + hub, regroupées, filtre, « Copier pour Claude », « Marquer comme vu ».
- [ ] Journal du service lisible depuis la fiche (agent). *(codé : action `journal_service` ; à essayer avec Noë dans un vrai LXC, journalctl)*
- [x] Alerte `site_erreurs_en_boucle` au-delà de 20 erreurs en 10 min. *(BotPanel : notification à créer par Noë)*
- [x] Test : « Provoquer une erreur » → visible dans le hub en moins de 2 min. *(sites d'essai Python et Node : moins d'une minute)*

**2.5 Quoi de neuf**
- [x] Page qui réunit les nouveautés, la plus récente en haut, « nouveau depuis ta dernière visite », filtre.
- [x] Test : nouveauté du site d'essai en haut, marquée « nouveau ».

**2.7 Accès**
- [x] Page « Accès » : sites × groupes et personnes ; changer l'accès d'un site ; ajouter / retirer quelqu'un d'un groupe ; écrit dans Authentik.
- [x] Test : groupe « famille » ajouté au site d'essai → visible et ouvrable ; retiré → refusé. *(Authentik simulé ; à refaire avec Noë sur le vrai, après `hub.configurer` pour les nouveaux droits)*

**2.8 Vérification en un clic**
- [x] « Vérifier » et « Tout vérifier » ; coche ou croix + phrase par point ; renvoi au numéro de `charte/VERIFICATION.md`.
- [x] Points : manifeste, icônes 192/512/maskable, Apple 180 sans transparence, favicon, service worker, fichiers ouverts sans connexion, `/sante`, `/statut`, faux en-têtes refusés, version de l'interface commune, agent connecté et à jour, `?v=` sur CSS/JS, Paramètres, adresses MCP.
- [x] Test : tout coché sur le site d'essai ; icône retirée → croix et bonne phrase. *(sauf « fichiers ouverts sans connexion », qui demande la vraie adresse publique)*

**3.7 Idées regroupées**
- [x] Page « Idées » (fichier `docs/IDEES.md` lu par l'agent), par site, « Copier pour Claude ».
- [x] Test : idée ajoutée au site d'essai → visible.

**MCP**
- [x] Outil commun `site` dans les deux kits (etat, journal, verifier, mettre_a_jour, revenir ; `confirm="OUI"` pour les deux derniers, via le hub et l'agent).
- [x] Connecteur du hub avec un seul outil `sites`.
- [ ] Test (avec Noë) : site d'essai et hub connectés dans claude.ai, chaque action essayée.

## Étape 5 : les vrais sites (un par un, Ciné en dernier)

- [ ] Notifications BotPanel créées par Noë (`ARCHITECTURE.md` §12).
- [ ] Prompt par site dans `/mnt/project-files/prompts/panel/` (les anciens prompts « charte » ne sont plus à lancer).
  Chaque prompt est très détaillé. Noë le lance d'abord sur une copie du site qu'il fait lui-même
  (le prompt n'a pas à parler de copie).
- [ ] BotPanel
- [ ] FuelLog
- [ ] Jeux
- [ ] MultiOutils
- [ ] RecipeLog
- [ ] Ciné (en dernier)
- [ ] Clé commune `PASSERELLE_CLE` retirée quand tous les sites sont passés.

---

## Points ajoutés en route

*(date, numéro, raison)*

- 2026-12-08, 1.6 : l'ancienne clé reste acceptée le temps d'une connexion (30 j), pas 2 min : Authentik fige l'en-tête à la connexion. La clé du site n'est posée dans Authentik que quand le site sait lire `site.json` (module `identite`).
- 2026-12-08, 1.4 : agent muet 20 s → « Déconnecté » (veille toutes les 5 s, l'agent réessaie toutes les 15 s au plus, rien les 45 s après le démarrage du hub).

- 2026-12-09, 1.2 : la page relit `/commun/v1/manifeste.json` du site toutes les 15 s (et au retour sur l'onglet) ; nouvelle adresse de kit `GET /api/commun/version` pour voir qu'un site a été mis à jour.
- 2026-12-09, 1.3 : une section libre se dessine elle-même sur le site ; dans la fiche du hub, ses réglages déclarés s'affichent sous la forme commune (le hub ne lance jamais le code d'un site, pour la sécurité).
- 2026-12-09, 1.3 bis : en « Moi seul », les droits admin viennent quand même du groupe Authentik des admins (au cas où le site serait ouvert à d'autres) ; seules les données par personne et Mon compte disparaissent.
- 2026-12-09, 2.6 : relais `/api/site/v1/mes-sites` et `/api/site/v1/apparence` : le kit passe la personne qu'il a vérifiée (`X-Passerelle-Pour`, `X-Passerelle-Groupes`) avec le jeton du site. La liste est gardée sur l'appareil pour quand la Passerelle ne répond pas.
- 2026-12-09, 3.8 : le kit Python (`kits/python/passerelle_kit.py`) s'appuie encore sur `passerelle_auth.py` du hub ; leur rangement définitif (et le kit Node) arrive à l'étape 4.
- 2026-12-08, étape 5 : Noë essaie chaque prompt sur une copie du site qu'il fait lui-même (aucun risque sur le vrai).
- 2026-12-09, 2.1 : supprimer un site efface aussi tout ce que les modules gardaient sur lui (toute table avec une colonne `site_id`).
- 2026-12-09, 1.9 : deux agents dans un même LXC (`--instance <nom>`) ; le site lit alors `PASSERELLE_SITE_JSON=/var/lib/passerelle-agent-<nom>/site.json`.
- 2026-12-09, 2.7 : le hub a besoin de trois droits Authentik de plus (créer un groupe, y ajouter / retirer quelqu'un) : relancer `hub.configurer` après la fusion.
