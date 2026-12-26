# Règles de la charte (à copier dans le CLAUDE.md de chaque site)

Ce site suit **la charte des sites de Noë** (dépôt SuperNon0/site, dossier
`passerelle/charte/` : `CHARTE.md` dit quoi et comment, `modeles/` donne le code de
référence). Tous les sites de Noë ont la même charte graphique, la même page
Paramètres et les mêmes fonctions communes.
Un Claude qui modifie ce site respecte ces règles sans exception, sauf si Noë
demande lui-même un écart (le noter alors en bas de ce fichier).

## Ce qui ne se modifie JAMAIS dans un site

Depuis le panel (décembre 2026), tout ce qui est commun vient **du hub**, par le kit et l'interface commune :

- le kit : `passerelle_kit.py` + `passerelle_auth.py` (Python) ou `passerelle-kit.ts` + `passerelle-auth.ts`
  (Node), copiés tels quels depuis `passerelle/kits/` (connexion Authentik, Paramètres, MCP, mise à jour,
  statut, Mes données, erreurs, notifications par le hub…) ;
- l'interface commune `/commun/v1/` (Encre, Paramètres, **toute la barre**, fenêtres, « Recharger »), publiée
  par le hub et copiée par l'agent : jamais une copie retouchée dans le site.

Une chose commune se change **dans le hub** et arrive seule sur tous les sites (règle ferme de Noë, 16/12/2026).
Ce qui est propre au site : ses pages (contenu seulement), ses pages déclarées (`kit.menu`), son CSS et son JS
(classes à lui), ses routes, ses sections de réglages (`kit.section`), ses outils MCP (`kit.outil`), ses types de
données, `nouveautes.json`, `passerelle.json` et `docs/IDEES.md`. (Les anciens `modeles/` de la charte ne servent
plus qu'aux sites pas encore passés au panel.)

## Charte graphique

**Règle ferme de Noë (10/12/2026) : un site ne redéfinit JAMAIS l'interface commune.** Une modification faite
sur le hub doit changer tous les sites, sans prompt par site. Le style commun (Encre, servi par `/commun/v1/`) est
la base de chaque page ; le site ajoute **par-dessus**, jamais à la place :
- aucune règle CSS sur une classe commune seule (`.tabbar`, `.tab`, `.side`, `.side-it`, `.top`, `.pages`,
  `.feuille`, `.voile`, `.toasts`, `.toast`, `.q`, et les autres briques : `.btn`, `.carte`, `.liste-r`…) ;
- aucun jeton d'Encre redéfini (`--bg`, `--card`, `--pop`, `--line`, `--text`, `--accent`, `--ok`, `--prog`,
  `--danger`, `--warn`, `--glass`, `--tab-h`, `--tt`, polices…) ;
- aucun flou : celui de la barre du bas et des menus est réglé par Encre (pas de `backdrop-filter` dans un site) ;
- aucune animation faite maison (point 8).
Le site écrit ses propres composants avec ses propres classes (un préfixe à lui), avec les jetons d'Encre. Pour une
variante d'un élément commun : une classe à soi posée sur l'élément (`.feuille.bp-aide`), jamais une règle sur la
classe commune seule. S'il manque quelque chose dans Encre, on le demande à Noë : c'est ajouté au hub, pour tous.
Contrôlé tout seul par le hub : Vérification, point **B17**.

1. Tout passe par les jetons d'`encre.css` (`var(--accent)`, `var(--text)`…) : aucune couleur écrite en dur.
2. Jamais de vert, jamais d'effet verre fait par le site (aucun `backdrop-filter` : le verre teinté de la barre du bas et des menus vient d'Encre), lavande par défaut.
3. Mêmes briques et mêmes noms de classes que le kit (`btn pri`, `carte`, `liste-r`, `tabbar`, `feuille`…). Avant de créer un composant, chercher dans `static/encre/demo.html` : il existe sûrement.
4. Navigation : **le site ne dessine aucune barre** (charte 24). Il déclare ses pages dans l'ordre avec `kit.menu(nom, adresse, icone=…)` (options `groupe`, `onglet`, `page`, `admin`) ; le hub dessine le menu de gauche, les onglets flottants + « Plus » du téléphone et le bas de barre. Chaque page garde seulement `<body data-page="…"><div class="app"><div class="main"><main class="pages">…`. Pas de recherche Ctrl K dans les sites. Mode d'emploi : `passerelle/docs/barre-commune.md`.
5. Jamais `alert()`, `confirm()`, `prompt()` : `Encre.toast`, `Encre.confirmer`, `Encre.demander`, `Encre.feuille`.
   Une fenêtre ne se ferme que par sa croix, ses boutons ou le bouton retour du téléphone (jamais
   un clic à côté ni Échap) : pas de fenêtre faite maison.
5 bis. Chaque réglage tient en une phrase, l'explication va dans une bulle « ? » (`class="q"`).
   **Chaque nouvelle fonction a son « ? ».** Liste vide : `.vide` ; chargement : squelettes `.sk`.
   **Règle ferme de Noë** : toute description, explication, variable ou détail technique va dans une bulle « ? »
   (`class="q"` ou `Encre.bulles`), jamais en texte affiché sous l'élément. Un écran = un titre, un état court, un « ? »,
   et les actions rangées (un bouton principal au plus, le reste dans un menu « ⋯ »).
5 ter. Toute page qui modifie quelque chose : `Encre.saisie.suivre(form, { enregistrer })`
   (barre Annuler / Enregistrer, Ctrl+S, alerte avant de quitter sans enregistrer).
6. Icônes du sprite (`{{ ic("nom") }}`), jamais d'emoji. Zoom autorisé, champs en 16 px, rien ne déborde à 360 px.
7. Tout le texte visible en français simple.
8. **Animations** : elles sont toutes dans le hub (`Anim.…`, `data-anim`), la plupart se posent seules. Le site n'en écrit aucune (ni `@keyframes`, ni bibliothèque). S'il en manque une, il la **demande au projet Hub**, qui l'ajoute pour tous les sites (Noë, 26/12/2026). Mode d'emploi : `passerelle/docs/animations.md`.

## Paramètres

8. Une seule page `/parametres`, mêmes groupes et même ordre que le modèle :
   Mon compte (Apparence, Mon compte, Ajouter à l'écran d'accueil) → Ce site → Administration
   (Notifications, Claude (MCP), Mes données, Mise à jour, Journal) → Version et nouveautés →
   Aide et à propos → Se déconnecter.
9. Un nouveau réglage du site : une ligne dans `reglages.CHAMPS` + son champ dans la section « Ce site ».
   Tout ce qui n'est pas un secret, un port ou un dossier se change ici, jamais en ligne de commande.
10. L'apparence est partagée par tous les sites (`data-encre-partage`) : pas de réglage d'apparence propre au site.

## Connexion, comptes, machines

11. Pas de page de connexion ni de mot de passe : Authentik connecte avant le site.
12. Identité seulement par `utilisateur()` ; pages avec `@connexion_requise` ou `@admin_requis`. Jamais lire `X-Authentik-*` à la main, jamais affaiblir le contrôle de `X-Passerelle-Cle`.
13. Aucune liste d'admins, aucun compte local, aucune suspension dans le site : les rôles viennent des groupes Authentik. Qui entre sur le site se règle dans le hub.
14. Machines : `SERVICE_JETONS` en `Authorization: Bearer` (`@machine_requise`). Webhooks : `signature_valide()`.
15. Appels de l'interface à l'API : `Site.api()` (en-tête `X-Site: 1`).

## Fonctions communes

16. Notifications : `notifier("nom", var=valeur)` vers BotPanel, jamais Discord en direct. La mise en forme se fait dans BotPanel. Les notifications sont pour Noë.
17. MCP : un seul lien `/api/mcp`. Un seul outil commun `site` (etat, journal, verifier, mettre_a_jour, revenir) ; les outils du site s'ajoutent avec `@outil(...)` dans `mcp.py`, **peu nombreux, descriptions courtes** (chaque outil coûte des crédits à chaque conversation). Regrouper par action plutôt que multiplier les outils. Suppression, mise à jour ou retour : `confirm="OUI"`. Chaque nouvelle page ou API en lecture s'ajoute à `PARCOURS`.
18. `/sante` et `/statut` restent en place : le hub les relève et prévient Noë par BotPanel si le site tombe. Un nouveau problème grave du site (ex. une tâche planifiée bloquée) s'ajoute dans `/statut` → `problemes`.
19. Mise à jour : même système partout (sauvegarde avant, retour tout seul si `/sante` ne répond plus, bouton « Revenir »). Le `.env` n'est jamais touché par une mise à jour.
19 bis. Versions (règle de Noë) : toujours trois nombres X.Y.Z, dans `nouveautes.json` (la première entrée donne la version du site). Chaque changement poussé fait monter la version et ajoute une entrée en tête : grosse mise à jour (nouvelles fonctions) +0.1.0, ou +0.2.0 si elle est très grosse ; petite correction +0.0.1 (la correction dans `corrections`). Tant que Noë n'a pas validé le site : 0.x.y ; quand il le valide : 1.0.0, puis 1.1.0, 1.1.1… Jamais deux changements poussés avec la même version ; la `VERSION` de `sw.js` suit. Le hub le vérifie (Vérification, point E12).
19 ter. Données : une migration s'ajoute à la fin de `MIGRATIONS` (sauvegarde faite avant toute seule), jamais modifiée ensuite. Toute nouvelle table de données va dans `donnees.TABLES` (export / import). Ne jamais effacer de données sans l'accord de Noë.
19 quater. Idées : dès que Noë parle d'une fonction « pour plus tard », la noter dans `docs/IDEES.md` (quoi, pourquoi, déjà décidé) ; quand elle est faite, la retirer et l'écrire dans `nouveautes.json`.
19 quinquies. Installation : `deploy/proxmox.sh` (modèle de la charte) crée le LXC et pose le pare-feu ; `deploy/installer.sh` installe dans le LXC.
20. Manifeste, icônes, apple-touch-icon, favicon, service worker : chemins inchangés (le hub les laisse passer sans connexion).

## Vérifier

21. Avant de livrer, passer la liste `passerelle/charte/VERIFICATION.md` (dépôt SuperNon0/site) et donner le tableau à Noë.
22. Tester : une personne, de faux en-têtes sans la clé (refusés), une machine avec jeton, le MCP (`site` → `verifier` dit « tout est OK »), téléphone (390 px) et ordinateur, clair et sombre.

## Écarts demandés par Noë

*(date, ce qui est différent, pourquoi)*

## Modules à la carte (Noë, 16/12/2026)

Un nouveau site déclare **tous** les modules à la carte (`mcp`, `botpanel`) dans `Kit(modules=…)` et dans
`passerelle.json` → `modules`, même s'ils ne servent pas encore. C'est Noë qui les allume ou les coupe, site par
site, dans l'onglet Modules du hub ; le site ne choisit jamais à sa place.

