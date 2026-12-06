# Règles du site de base (à copier dans le CLAUDE.md de chaque site)

Ce site est fait à partir du **site de base de la passerelle super-nono.cc**
(dépôt SuperNon0/site, dossier `passerelle/site-base/`). Tous les sites de Noë ont
la même charte graphique, la même page Paramètres et les mêmes fonctions communes.
Un Claude qui modifie ce site respecte ces règles sans exception, sauf si Noë
demande lui-même un écart (le noter alors en bas de ce fichier).

## Ce qui ne se modifie JAMAIS dans un site

Ces fichiers viennent du site de base. On les remplace par la nouvelle version du
site de base, on ne les retouche pas à la main :

- `static/encre/` : la charte « Encre » (jetons, polices, icônes, `encre.js`).
- `static/commun.js` : Paramètres, notifications, MCP, mise à jour, « Recharger ».
- `passerelle_auth.py` (ou `passerelle-auth.ts`) : connexion Authentik, MCP OAuth.
- `maj.py`, `maj/agent.sh`, `maj/installer-service.sh`, `mettre-a-jour.sh` : la mise à jour.
- `marque.py` : logo et icônes dessinés depuis le nom du site.

Ce qui est propre au site va dans : `site.css`, `site.js`, les gabarits de ses
pages, ses routes, ses outils MCP, ses réglages (`reglages.CHAMPS`).

## Charte graphique

1. Tout passe par les jetons d'`encre.css` (`var(--accent)`, `var(--text)`…) : aucune couleur écrite en dur.
2. Jamais de vert, jamais d'effet verre (ni `backdrop-filter`, ni fond transparent sur les barres), lavande par défaut.
3. Mêmes briques et mêmes noms de classes que le kit (`btn pri`, `carte`, `liste-r`, `tabbar`, `feuille`…). Avant de créer un composant, chercher dans `static/encre/demo.html` : il existe sûrement.
4. Navigation : barre d'onglets flottante (3 ou 4 onglets + « Plus ») sur téléphone, menu à gauche sur ordinateur, recherche Ctrl K (`Encre.recherche.raccourcis` dans `site.js`).
5. Jamais `alert()`, `confirm()`, `prompt()` : `Encre.toast`, `Encre.confirmer`, `Encre.demander`, `Encre.feuille`.
6. Icônes du sprite (`{{ ic("nom") }}`), jamais d'emoji. Zoom autorisé, champs en 16 px, rien ne déborde à 360 px.
7. Tout le texte visible en français simple.

## Paramètres

8. Une seule page `/parametres`, mêmes groupes et même ordre que le site de base :
   Mon compte (Apparence, Mon compte, Ajouter à l'écran d'accueil) → Ce site → Administration
   (Notifications, Claude (MCP), Mise à jour, Journal) → Aide et à propos → Se déconnecter.
9. Un nouveau réglage du site : une ligne dans `reglages.CHAMPS` + son champ dans la section « Ce site ».
   Tout ce qui n'est pas un secret, un port ou un dossier se change ici, jamais en ligne de commande.
10. L'apparence est partagée par tous les sites (`data-encre-partage`) : pas de réglage d'apparence propre au site.

## Connexion, comptes, machines

11. Pas de page de connexion ni de mot de passe : Authentik connecte avant le site.
12. Identité seulement par `utilisateur()` ; pages avec `@connexion_requise` ou `@admin_requis`. Jamais lire `X-Authentik-*` à la main, jamais affaiblir le contrôle de `X-Passerelle-Cle`.
13. Aucune liste d'admins dans le site : les rôles viennent des groupes Authentik. Qui entre sur le site se règle dans le hub.
14. Machines : `SERVICE_JETONS` en `Authorization: Bearer` (`@machine_requise`). Webhooks : `signature_valide()`.
15. Appels de l'interface à l'API : `Site.api()` (en-tête `X-Site: 1`).

## Fonctions communes

16. Notifications : `notifier("nom", var=valeur)` vers BotPanel, jamais Discord en direct. La mise en forme se fait dans BotPanel. Les notifications sont pour Noë.
17. MCP : un seul lien `/api/mcp`. Un seul outil commun `site` ; les outils du site s'ajoutent avec `@outil(...)` dans `mcp.py`, **peu nombreux, descriptions courtes** (chaque outil coûte des crédits à chaque conversation). Regrouper par action plutôt que multiplier les outils. Suppression ou mise à jour : `confirm="OUI"`.
18. `/sante` et `/statut` restent en place : le hub les relève et prévient Noë par BotPanel si le site tombe. Un nouveau problème grave du site (ex. une tâche planifiée bloquée) s'ajoute dans `/statut` → `problemes`.
19. Mise à jour : même système partout ; monter `VERSION_SITE` (`appli/__init__.py`) et `VERSION` de `sw.js` à chaque version. Le `.env` n'est jamais touché par une mise à jour.
20. Manifeste, icônes, apple-touch-icon, favicon, service worker : chemins inchangés (le hub les laisse passer sans connexion).

## Vérifier

21. Avant de livrer, passer la liste `VERIFICATION.md` du site de base (dépôt SuperNon0/site) et donner le tableau à Noë.
22. Tester : une personne, de faux en-têtes sans la clé (refusés), une machine avec jeton, le MCP, téléphone (390 px) et ordinateur, clair et sombre.

## Écarts demandés par Noë

*(date, ce qui est différent, pourquoi)*
