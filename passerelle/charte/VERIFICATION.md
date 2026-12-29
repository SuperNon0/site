# Vérification d'un site : la liste point par point

Quand Noë demande « vérifie le site X » (ou « vérifie le développement de X »),
Claude relit le code et le site en marche, point par point, et rend un tableau :

| N° | Point | Résultat | Où / ce qui manque |
|---|---|---|---|
| C1 | … | Conforme / À corriger / Sans objet | fichier:ligne, ce qu'il faut faire |

Puis la liste de ce qui est **à corriger**, du plus important au moins important.
Rien ne bloque sur GitHub : c'est une vérification, pas une barrière. Si Noë a
demandé lui-même un écart, il le dit, et le point passe en « Sans objet (choix de Noë) ».

**Faire évoluer la liste.** Noë ajoute ou retire souvent des points : modifier ce
fichier dans le dépôt SuperNon0/site (branche de travail, puis pull request).
Claude peut aussi proposer un point de lui-même quand il voit quelque chose à
surveiller pour l'avenir : il l'ajoute dans « Points ajoutés par Claude » avec la
date et la raison, et le signale à Noë. Un numéro n'est jamais réutilisé ; un
point retiré passe dans « Points retirés » avec la date.

Version de la liste : 3 (15 décembre 2026) : lanceur MultiOutils (E16, E17, parties G et H ; E15 retiré).
Version 2 (6 décembre 2026) : ajout des 14 fonctions communes retenues par Noë
(étude du code des sites : B13 à B16, C2, E5 à E7, E10 à E14, F2, F4, F6, F7).

---

## A. Connexion et sécurité

- **A1** Aucune page de connexion ni mot de passe dans le site : Authentik connecte avant.
- **A2** Identité lue seulement par `passerelle_auth` (`utilisateur()`, `lireUtilisateur()`), jamais en lisant `X-Authentik-*` à la main.
- **A3** De faux en-têtes `X-Authentik-*` sans la bonne `X-Passerelle-Cle` sont refusés (tester : 401).
- **A4** Aucune liste d'admins dans le site : les rôles viennent des groupes Authentik.
- **A5** Aucune trace de Cloudflare Access ni de JWT Cloudflare.
- **A6** Les appels de machines passent par `SERVICE_JETONS` (Bearer) ; les webhooks vérifient leur signature.
- **A7** Les pages ouvertes à tous (chemins publics) ne lisent aucune identité et n'offrent aucune action d'admin.
- **A8** Les appels qui modifient (`POST`, `PUT`, `DELETE` sur `/api/…`) exigent l'en-tête `X-Site: 1` (sauf `/api/mcp` et les webhooks signés).

## B. Charte graphique (Encre)

- **B1** Le dossier `static/encre/` est identique à celui de `passerelle/hub/hub/static/encre/` (même version, jamais modifié dans le site).
- **B2** Ordre du `<head>` : script d'apparence, `polices.css`, `encre.css`, `site.css`, `encre.js` puis `commun.js` puis `site.js` (en `defer`). Avec l'interface commune du hub : `commun.css` et `commun.js` en premier, sans `defer`, et chaque script du site dans `(() => { … })();` (sinon la page se recharge en entier à chaque clic).
- **B3** `<html lang="fr" data-accent-defaut="lavande" data-encre-partage="super-nono.cc">`.
- **B4** Aucune couleur écrite en dur hors des jetons d'`encre.css` (chercher `#`, `rgb(`, `hsl(` dans `site.css` et les gabarits).
- **B5** Aucun vert : ni accent menthe, ni thème vert, ni vert par défaut.
- **B6** Aucun effet verre fait par le site : ni `backdrop-filter`, ni fond transparent sur barres, feuilles et messages, ni `verre.css`, ni `data-style` (le verre teinté de la barre du bas vient d'Encre).
- **B7** Barre d'onglets flottante sur téléphone (4 pages + « Plus »), menu à gauche sur ordinateur : posées par le hub (G4), pas de recherche Ctrl K dans un site.
- **B8** Aucun `alert(`, `confirm(` ni `prompt(` dans le code.
- **B9** Icônes au trait du sprite, aucun emoji dans l'interface.
- **B10** Zoom autorisé (pas de `maximum-scale` ni `user-scalable=no`), champs en 16 px.
- **B11** Rien ne défile sur le côté à 360 px de large ; lisible en clair et en sombre.
- **B12** Les mêmes noms de classes que le kit (`btn pri`, `carte`, `liste-r`, `reg-panneau`…), aucune brique refaite autrement.
- **B13** Chaque réglage et chaque chiffre qui demande une explication a sa bulle « ? » (`class="q"`) ; le texte à côté tient en une phrase. Chaque nouvelle fonction a son « ? ».
- **B14** Fenêtres et feuilles : seulement `Encre.feuille`, `Encre.confirmer`, `Encre.demander` ; elles ne se ferment que par leur croix, leurs boutons ou le bouton retour du téléphone, jamais par un clic à côté ni par Échap. Aucune fenêtre faite maison.
- **B15** Une liste vide montre `.vide` (icône, phrase, bouton d'action) ; un chargement montre des squelettes `.sk`, jamais une page blanche ni « Chargement… » seul.
- **B16** Toute page qui modifie quelque chose utilise `Encre.saisie.suivre()` : barre Annuler / Enregistrer, Ctrl+S, alerte avant de quitter sans enregistrer.
- **B17** Le site ne redéfinit aucun élément commun : aucune règle CSS sur une classe commune seule (`.tabbar`, `.tab`, `.side`, `.top`, `.pages`, `.feuille`, `.voile`, `.toast`, `.q`…), aucun jeton d'Encre redéfini (`--accent`, `--ok`, `--pop`…), aucune classe `an-…` redéfinie, aucun `backdrop-filter`. Ses composants ont ses propres classes, par-dessus Encre. (Vérifié tout seul par le hub.)
- **B18** Aucune animation faite par le site : ni `@keyframes`, ni `.animate(`, ni bibliothèque d'animation. Il se sert de `Anim.…` et `data-anim` ; une animation qui manque a été demandée au projet Hub (`docs/animations.md`).

## C. Page Paramètres

- **C1** Adresse `/parametres` (et `/reglages` redirige dessus).
- **C2** Mêmes groupes, dans cet ordre : Mon compte (Apparence, Mon compte, Ajouter à l'écran d'accueil), Ce site, Administration (Notifications, Claude (MCP), Mes données, Mise à jour, Journal), Version et nouveautés, Aide et à propos, Se déconnecter.
- **C3** Apparence : 5 couleurs (or, ambre, corail, rose, lavande) et 3 thèmes ; le choix est partagé avec le hub et les autres sites.
- **C4** Mon compte : nom, e-mail, groupes venus d'Authentik, lien « Mot de passe et Google », bouton « Se déconnecter » vers `/outpost.goauthentik.io/sign_out`.
- **C5** Ajouter à l'écran d'accueil : pas à pas iPhone/iPad Safari, Android Chrome (avec bouton « Installer »), ordinateur Chrome/Edge.
- **C6** Tout ce qui n'est pas un secret, un port ou un dossier se change dans Paramètres (jamais en ligne de commande) ; un réglage enregistré passe avant le `.env`. Une clé réglable dans Paramètres est du type `secret` (kit 1.5.0), jamais `texte` : un `texte` revient en clair dans la page et dans la Passerelle.
- **C7** La zone sensible est en rouge, en bas, et demande une confirmation.
- **C8** Les sections Administration ne sont visibles et utilisables que par les admins (groupe Authentik).

## D. Appli sur l'écran d'accueil

- **D1** `/manifest.webmanifest` complet : name, short_name, start_url, scope, display standalone, theme_color, background_color.
- **D2** Icônes PNG 192 et 512, plus une 512 « maskable » avec marge, dans `/icones/`.
- **D3** `/apple-touch-icon.png` 180 × 180, sans transparence, lié dans le `<head>` ; un favicon.
- **D4** Un service worker minimal, réseau d'abord ; son numéro de version suit celle du site.
- **D5** Manifeste et icônes répondent sans connexion (tester sans cookie : 200, pas une page Authentik).

## E. Fonctions communes

- **E1** `/sante` répond « ok » sans connexion.
- **E2** `/statut` répond `{"ok": …, "problemes": […]}` (base, disque, erreurs) : le hub le relève et prévient par BotPanel.
- **E3** Notifications seulement par BotPanel (`notifier()`), jamais Discord en direct ; un essai marche depuis Paramètres.
- **E4** MCP sur `/api/mcp` avec le guichet OAuth du kit (un seul lien à coller dans Claude, « Se connecter » suffit) ; bouton « Déconnecter Claude ».
- **E5** Outils MCP : un seul outil commun `site` (etat, journal, verifier, mettre_a_jour, revenir) + les outils propres au site, peu nombreux, descriptions courtes ; toute suppression, mise à jour ou retour demande `confirm="OUI"`.
- **E6** Mise à jour : même système partout (`mettre-a-jour.sh`, `maj/agent.sh`, page Paramètres → Mise à jour), sauvegarde de la base avant, `.env` jamais touché. Si le site ne répond pas sur `/sante` après la mise à jour, retour tout seul à l'ancienne version et à la base d'avant, puis notification BotPanel `site_maj_annulee`. Bouton « Revenir à la version précédente ».
- **E7** « Nouvelle version disponible » pour les admins, avec le résumé de la prochaine version. Une page ouverte pendant une mise à jour se recharge toute seule si rien n'est en cours (fenêtre, champ, saisie pas enregistrée), sinon « Recharger ».
- **E8** Chaque CSS et JS porte `?v=<empreinte du contenu>` ; sans `?v=`, `Cache-Control: no-cache`.
- **E9** Logo et icônes dessinés à partir du nom du site (pastille avec la première lettre).
- **E10** Sauvegarde datée de la base dans `data/sauvegardes/` avant chaque mise à jour, migration et import, les 10 dernières gardées ; « Sauvegarder maintenant » et « Remettre » dans Paramètres → Mes données (l'état actuel est sauvegardé avant de remettre).
- **E11** Mes données : « Tout exporter » donne un seul fichier JSON au format commun (`<site>-export/1`, site, version, date, données) ; « Importer » montre un aperçu table par table, demande confirmation et sauvegarde avant. Toutes les tables de données du site sont dans `donnees.TABLES`.
- **E12** `nouveautes.json` à la racine, en français simple, la version du site vient de là. Versions (règle de Noë) : toujours trois nombres X.Y.Z, dans `nouveautes.json` (la première entrée donne la version du site). Chaque changement poussé fait monter la version et ajoute une entrée en tête : grosse mise à jour (nouvelles fonctions) +0.1.0, ou +0.2.0 si elle est très grosse ; petite correction +0.0.1 (la correction dans `corrections`). Tant que Noë n'a pas validé le site : 0.x.y ; quand il le valide : 1.0.0, puis 1.1.0, 1.1.1… Jamais deux changements poussés avec la même version ; la `VERSION` de `sw.js` suit. Page Paramètres → Version et nouveautés.
- **E13** Les erreurs récentes sont gardées en mémoire (`erreurs.py`) : visibles dans Paramètres → Journal, lues par Claude (action `journal`), comptées dans `/statut`.
- **E14** L'action `verifier` de l'outil `site` ouvre toutes les pages et API en lecture du site (`PARCOURS` dans `mcp.py` à jour) et répond « tout est OK ».

- **E16** Les mêmes touches partout : Ctrl , (Paramètres), Échap, Ctrl S ; le site ne les prend pas pour autre chose (charte 22).
- **E17** Mode intégré : ouvert dans une appli (hôte d'essai `/hote-essai`), le site cache sa barre et l'appli montre ses menus, son titre et Paramètres ; aucune barre en double (contrat « hôte » v1).

## F. Projet

- **F1** `.env.example` à jour ; seuls secrets, adresses, ports et dossiers y sont.
- **F2** `CLAUDE.md` du site reprend `CLAUDE-charte.md`.
- **F3** Tout le texte visible en français simple.
- **F4** Données dans `data/` ; une migration s'ajoute à la fin de `MIGRATIONS` (jamais modifiée une fois publiée), sauvegarde faite avant ; aucune migration qui efface sans accord de Noë.
- **F5** `verifier-site.sh` passe sur la passerelle.
- **F6** `deploy/proxmox.sh` (modèle de la charte) crée le LXC en une commande et pose le pare-feu (seules la passerelle et BotPanel atteignent le port).
- **F7** `docs/IDEES.md` existe : les idées « pour plus tard » de Noë y sont notées, et en sortent quand elles sont faites.

---

## G. Lexique, barre et Paramètres (charte 23 et 24)

- **G1** Les mots du lexique (charte 23) partout dans le site, avec leurs icônes ; jamais « Réglages », « Logs », « Déconnexion ».
- **G2** Le bas du menu de gauche est celui du hub (la personne, Paramètres, Aide, Se déconnecter), posé par l'interface commune : le site ne le recouvre pas.
- **G4** La barre entière vient du hub (charte 24) : le site déclare ses pages (`kit.menu`, clé `menus` du contrat) et ses pages n'ont plus de `.side`, `.top`, `.tabbar` ni `.side-foot` à elles ; pas de Paramètres ni Se déconnecter dans ses pages déclarées (une page `/aide` à soi est permise).
- **G3** Paramètres : les groupes de la charte 3 dans le même ordre ; les réglages propres au site dans la section à son nom, au 2e rang, nulle part ailleurs.

## H. Logiciel (MultiOutils sur le PC)

- **H1** `passerelle.json` du logiciel : `"genre": "logiciel"`, `"service": "aucun"`, le fichier des nouveautés ; aucune sauvegarde déclarée.
- **H2** L'agent Windows est lancé et arrêté avec le logiciel ; la fiche du panel dit « Allumé » quand le logiciel tourne.
- **H3** Le logiciel écrit `maj-dispo.json` quand il trouve une nouvelle version, lit `demande-maj.json` pour se mettre à jour, et ajoute ses erreurs dans `erreurs.jsonl` (dans `%APPDATA%\MultiOutils\passerelle\`).
- **H4** Il prend le style `/commun/v1/` et l'apparence de `site.json` : une couleur ou un thème changés sur le hub se voient dans le logiciel sans rien faire.
- **H5** Mêmes mots (G1), même bas de barre (G2), mêmes Paramètres (G3), mêmes touches (E16) que les sites ; les sites s'ouvrent dedans en mode intégré (E17), sans barre en double.

## Points ajoutés par Claude

*(date, numéro, raison)*

- 10/12/2026, **B17** : BotPanel avait redéfini la barre du bas ; un changement du hub ne s'y voyait pas. Règle de Noë : une modification sur le hub change tous les sites.

## Points retirés

*(date, numéro, raison)*

- 15/12/2026, **E15** (recherche commune Ctrl K dans les sites) : Noë ne s'en servirait pas, retirée le jour même.
