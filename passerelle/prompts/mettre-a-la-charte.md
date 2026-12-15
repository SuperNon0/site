# Prompt : mettre un site existant à la charte commune

Pour un site déjà en place (BotPanel, FuelLog, Ciné, Jeux, MultiOutils, RecipeLog…). Les prompts prêts à coller pour chaque site sont dans le dossier `prompts/` du projet Claude ; celui-ci est le modèle commun.

```text
Mets ce site à la charte commune des sites de Noë (passerelle super-nono.cc).
Ça remplace toute consigne précédente « ne change pas le style » : décidé par Noë le 6 décembre 2026, tous ses sites ont la même charte.

RÉFÉRENCES : dépôt GitHub SuperNon0/site, branche main. Si tu n'y as pas accès, arrête-toi et dis-le-moi.
- passerelle/charte/CHARTE.md : la charte, fonction par fonction (quoi, comment, où est le modèle). Lis-la en entier.
- passerelle/charte/CLAUDE-charte.md (les règles), passerelle/charte/VERIFICATION.md (la liste de contrôle).
- passerelle/charte/modeles/ : le code de référence en Flask (appli/, templates, static/commun.js, mettre-a-jour.sh, maj/, deploy/).
- passerelle/hub/hub/static/encre/ : la charte « Encre » 1.4 (LISEZMOI.md, demo.html).

ÉTAPE 0 : ÉTAT DES LIEUX, AVANT DE TOUCHER À QUOI QUE CE SOIT
Passe VERIFICATION.md point par point sur le site tel qu'il est et mets le tableau dans la pull request.

ENSUITE, SANS PERDRE AUCUNE FONCTION NI AUCUNE DONNÉE DU SITE
1. Apparence : copie passerelle/hub/hub/static/encre/ (cp -rL) dans static/encre/ et modeles/appli/static/commun.js dans static/ ; ne les modifie pas. Retire l'ancien style, les anciens thèmes et tout vert ou effet verre ; garde dans site.css seulement ce qui est propre au site, avec les jetons.
2. Mise en page comme modeles/appli/templates/_base.html : menu de gauche sur ordinateur, barre flottante (3 ou 4 onglets + « Plus ») sur téléphone, recherche Ctrl K, <html ... data-accent-defaut="lavande" data-encre-partage="super-nono.cc" data-version="<empreinte>">, et le <head> de _head.html.
3. Fenêtres et aide : remplace toute fenêtre faite maison par Encre.feuille / Encre.confirmer / Encre.demander (fermées seulement par leur croix, leurs boutons ou le bouton retour). Ajoute une bulle « ? » (class="q") à chaque réglage et à chaque fonction qui le mérite. Listes vides : .vide ; chargements : squelettes .sk. Pages qui modifient : Encre.saisie.suivre (Annuler / Enregistrer, Ctrl+S, alerte avant de quitter).
4. Page /parametres comme modeles/appli/templates/parametres.html, mêmes groupes et même ordre (dont Mes données et Version et nouveautés) ; les réglages du site dans « Ce site ». Tout ce qui n'est pas un secret, un port ou un dossier se change ici (un réglage enregistré passe avant le .env). /reglages redirige vers /parametres.
5. Les mêmes adresses et le même JSON que les modèles, pour que commun.js marche tel quel : /sante, /statut, /api/version, /api/parametres, /api/notifications/essai, /api/maj (+ /verifier, /lancer, /revenir), /api/sauvegardes (+ /restaurer), /api/donnees/export, /api/donnees/import, /manifest.webmanifest, /icones/…, /apple-touch-icon.png, /favicon.ico, /sw.js, et /api/mcp avec le guichet OAuth du kit.
6. Connexion : rien que Authentik (passerelle_auth). Retire du site les comptes locaux, rôles, suspensions et listes d'admins s'il en a : les groupes Authentik décident. Avant de retirer une table de comptes, dis-moi ce qu'elle contient.
7. Logo et icônes dessinés depuis le nom du site (marque.py, ou le même rendu dans ton langage).
8. Sauvegardes et données : sauvegarde datée de la base avant chaque mise à jour, migration et import (10 gardées) ; migrations dans une liste MIGRATIONS ; export / import au format commun (<site>-export/1) avec toutes les tables du site. Si le site avait déjà un export, garde la lecture de l'ancien format à l'import.
9. Mise à jour : le même système que les modèles (mettre-a-jour.sh avec retour tout seul à l'ancienne version si /sante ne répond plus, maj/agent.sh, maj/installer-service.sh, bouton « Revenir »). Le .env n'est jamais touché ni recréé. Retire l'ancien système de mise à jour.
10. Erreurs récentes en mémoire (modeles/appli/erreurs.py) : visibles dans Journal, comptées dans /statut.
11. MCP : garde les outils du site, ajoute l'outil commun « site » (etat, journal, verifier, mettre_a_jour, revenir) et remplis PARCOURS avec toutes les pages et API en lecture. Retire les anciens outils d'administration qui font doublon (état, journal, mise à jour, retour en arrière, erreurs). Si le site a beaucoup d'outils, propose-moi de les regrouper par action (chaque outil coûte des crédits).
12. Version : crée nouveautes.json (règle dans CLAUDE-charte.md) avec une entrée pour cette mise à la charte, en passant le numéro de version actuel du site en X.Y.Z puis +0.1.0. Versions (règle de Noë) : toujours trois nombres X.Y.Z, dans `nouveautes.json` (la première entrée donne la version du site). Chaque changement poussé fait monter la version et ajoute une entrée en tête : grosse mise à jour (nouvelles fonctions) +0.1.0, ou +0.2.0 si elle est très grosse ; petite correction +0.0.1 (la correction dans `corrections`). Tant que Noë n'a pas validé le site : 0.x.y ; quand il le valide : 1.0.0, puis 1.1.0, 1.1.1… Jamais deux changements poussés avec la même version ; la `VERSION` de `sw.js` suit. Si le site a déjà un journal des versions, garde son contenu dans nouveautes.json.
13. Installation : deploy/proxmox.sh d'après le modèle (DEPOT, NOM_DEFAUT, PORT du site) ; docs/IDEES.md (reprends-y les idées déjà notées ailleurs, par exemple une roadmap).
14. Remplace la partie commune du CLAUDE.md du projet par CLAUDE-charte.md, et garde une partie « Ce site ».

VÉRIFIER ET LIVRER
15. Repasse VERIFICATION.md : tableau avant / après dans la pull request.
16. Teste : une personne, de faux en-têtes X-Authentik-* sans la clé (refusés), les machines avec jeton, les pages publiques, le MCP (site → verifier dit « tout est OK »), export puis import, une sauvegarde remise, téléphone (390 px) et ordinateur, clair et sombre. Captures dans la pull request.
17. Attends mon accord avant de fusionner. Donne-moi les commandes à lancer dans le LXC (une seule fois : sudo ./maj/installer-service.sh), ce qu'il faut changer dans le hub, et les notifications à créer dans BotPanel (site_maj_annulee avec {var:site}, {var:version}, {var:revenu_a}).
```
