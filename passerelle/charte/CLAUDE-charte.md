# Règles de la charte (à copier dans le CLAUDE.md de chaque site)

Ce site suit **la charte des sites de Noë** (dépôt SuperNon0/site, dossier
`passerelle/charte/` : `CHARTE.md` dit quoi et comment, `modeles/` donne le code de
référence). Tous les sites de Noë ont la même charte graphique, la même page
Paramètres et les mêmes fonctions communes.
Un Claude qui modifie ce site respecte ces règles sans exception, sauf si Noë
demande lui-même un écart (le noter alors en bas de ce fichier).

## Ce qui ne se modifie JAMAIS dans un site

Ces fichiers viennent de `passerelle/charte/modeles/`. On les remplace par leur
nouvelle version, on ne les retouche pas à la main :

- `static/encre/` : la charte « Encre » (jetons, polices, icônes, `encre.js`).
- `static/commun.js` : Paramètres, notifications, MCP, mise à jour, « Recharger ».
- `passerelle_auth.py` (ou `passerelle-auth.ts`) : connexion Authentik, MCP OAuth.
- `maj.py`, `maj/agent.sh`, `maj/installer-service.sh`, `mettre-a-jour.sh` : la mise à jour
  (sauvegarde avant, retour tout seul si la nouvelle version ne démarre pas).
- `sauvegardes.py`, `donnees.py`, `erreurs.py`, `nouveautes.py` : sauvegardes, Mes données,
  erreurs récentes, version.
- `marque.py` : logo et icônes dessinés depuis le nom du site.

Ce qui est propre au site va dans : `site.css`, `site.js`, les gabarits de ses
pages, ses routes, ses outils MCP et sa liste `PARCOURS` (`mcp.py`), ses réglages
(`reglages.CHAMPS`), ses tables (`reglages.SCHEMA`, `MIGRATIONS`, `donnees.TABLES`),
`nouveautes.json` et `docs/IDEES.md`.

## Charte graphique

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

1. Tout passe par les jetons d'`encre.css` (`var(--accent)`, `var(--text)`…) : aucune couleur écrite en dur.
2. Jamais de vert, jamais d'effet verre fait par le site (aucun `backdrop-filter` : le seul flou est celui de la barre du bas d'Encre), lavande par défaut.
3. Mêmes briques et mêmes noms de classes que le kit (`btn pri`, `carte`, `liste-r`, `tabbar`, `feuille`…). Avant de créer un composant, chercher dans `static/encre/demo.html` : il existe sûrement.
4. Navigation : barre d'onglets flottante (3 ou 4 onglets + « Plus ») sur téléphone, menu à gauche sur ordinateur, recherche Ctrl K (`Encre.recherche.raccourcis` dans `site.js`).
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
