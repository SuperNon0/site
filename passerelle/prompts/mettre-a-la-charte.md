# Prompt : mettre un site existant à la charte commune

Pour un site déjà en place (BotPanel, FuelLog, Ciné, Jeux, MultiOutils, RecipeLog…). Les prompts prêts à coller pour chaque site sont dans le dossier `prompts/` du projet Claude ; celui-ci est le modèle commun.

```text
Mets ce site à la charte commune de Noë : le site de base de la passerelle super-nono.cc.
Ça remplace toute consigne précédente « ne change pas le style » : décidé par Noë le 6 décembre 2026, tous ses sites ont la même charte.

RÉFÉRENCES : dépôt GitHub SuperNon0/site, branche main. Si tu n'y as pas accès, arrête-toi et dis-le-moi.
- passerelle/site-base/ : LISEZMOI.md, CLAUDE-site-base.md (les règles), VERIFICATION.md (la liste de contrôle), et le code de référence (appli/, templates, static/commun.js).
- passerelle/hub/hub/static/encre/ : la charte « Encre » 1.4 (LISEZMOI.md, demo.html).

ÉTAPE 0 : ÉTAT DES LIEUX, AVANT DE TOUCHER À QUOI QUE CE SOIT
Passe VERIFICATION.md point par point sur le site tel qu'il est et mets le tableau dans la pull request.

ENSUITE, SANS CHANGER LES FONCTIONS NI LES DONNÉES DU SITE
1. Copie passerelle/hub/hub/static/encre/ (cp -rL) dans static/encre/ et passerelle/site-base/appli/static/commun.js dans static/ ; ne les modifie pas. Retire l'ancien style, les anciens thèmes et tout vert ou effet verre ; garde dans site.css seulement ce qui est propre au site, avec les jetons.
2. Mise en page comme _base.html du site de base : menu de gauche sur ordinateur, barre flottante (3 ou 4 onglets + « Plus ») sur téléphone, recherche Ctrl K, <html ... data-accent-defaut="lavande" data-encre-partage="super-nono.cc" data-version="<empreinte>">, et le <head> de _head.html.
3. Page /parametres comme parametres.html du site de base, mêmes groupes et même ordre ; les réglages du site dans « Ce site ». Tout ce qui n'est pas un secret, un port ou un dossier se change ici (un réglage enregistré passe avant le .env). /reglages redirige vers /parametres.
4. Les mêmes adresses que le site de base : /sante, /statut, /api/version, /api/parametres, /api/notifications/essai, /api/maj (+ /verifier, /lancer), /manifest.webmanifest, /icones/…, /apple-touch-icon.png, /favicon.ico, /sw.js, et /api/mcp avec le guichet OAuth du kit (brancher_mcp ou guichetMcp). Même JSON que le site de base pour que commun.js marche tel quel.
5. Logo et icônes dessinés depuis le nom du site (marque.py, ou le même rendu dans ton langage).
6. MCP : garde les outils existants du site, ajoute l'outil commun « site » (etat, journal, verifier, mettre_a_jour). Si le site a beaucoup d'outils, propose-moi de les regrouper par action (chaque outil coûte des crédits).
7. Mise à jour : le même système que le site de base (mettre-a-jour.sh, maj/agent.sh, maj/installer-service.sh, sauvegarde datée de la base avant). Le .env n'est jamais touché. Garde l'ancien bouton de mise à jour seulement s'il est déjà dans Paramètres → Mise à jour.
8. Remplace le CLAUDE.md du projet par CLAUDE-site-base.md + une partie « Ce site ». Monte le numéro de version du site.

VÉRIFIER ET LIVRER
9. Repasse VERIFICATION.md : tableau avant / après dans la pull request.
10. Teste : une personne, de faux en-têtes X-Authentik-* sans la clé (refusés), les machines avec jeton, les pages publiques, le MCP, téléphone (390 px) et ordinateur, clair et sombre. Captures dans la pull request.
11. Attends mon accord avant de fusionner. Donne-moi les commandes à lancer dans le LXC (une seule fois : sudo ./maj/installer-service.sh) et ce qu'il faut changer dans le hub.
```
