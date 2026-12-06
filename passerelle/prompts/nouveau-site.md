# Prompt : créer un nouveau site

Clique sur l'icône « copier » en haut à droite du bloc, puis colle le tout dans Claude Code, dans le dépôt du nouveau projet. Remplace d'abord les trois lignes entre crochets.

```text
Crée ce nouveau site à partir du site de base de Noë (passerelle super-nono.cc).

Le site : [ce que fait le site, en deux ou trois phrases]
Sous-domaine : [nom].super-nono.cc
Langage : [Python/Flask conseillé : le site de base est en Flask. Sinon dis-le.]

RÉFÉRENCES : dépôt GitHub SuperNon0/site, branche main. Si tu n'y as pas accès, arrête-toi et dis-le-moi.
- passerelle/site-base/ : le site de base à copier (LISEZMOI.md, CLAUDE-site-base.md, VERIFICATION.md).
- passerelle/hub/hub/static/encre/ : la charte « Encre » (LISEZMOI.md, demo.html pour toutes les briques).
- passerelle/docs/brancher-un-projet.md et passerelle/docs/mcp-oauth.md.

1. Copie passerelle/site-base/ dans ce dépôt en suivant les liens (cp -rL : les vrais fichiers, pas les liens). Crée le CLAUDE.md du projet avec CLAUDE-site-base.md, plus une partie « Ce site » (ce qu'il fait, son sous-domaine, ses données).
2. Lis CLAUDE-site-base.md en entier et respecte-le : charte Encre sans aucune couleur en dur, ni vert ni effet verre, lavande par défaut, même page Paramètres, mêmes fonctions communes. Ne modifie jamais static/encre/, static/commun.js, passerelle_auth.py, maj.py, maj/, mettre-a-jour.sh, marque.py.
3. Ajoute seulement ce qui est propre au site : ses pages (dans _base.html : 3 ou 4 onglets + « Plus »), son style dans site.css, ses scripts dans site.js, ses réglages dans reglages.CHAMPS et la section « Ce site » de Paramètres, ses raccourcis de recherche.
4. Données : avant de coder des données qui appartiennent à des personnes, demande-moi : partagées entre tous, ou séparées par compte (un compte par e-mail Authentik) ?
5. MCP : ajoute les outils du site dans mcp.py avec @outil, peu nombreux, descriptions courtes (chaque outil coûte des crédits) ; regroupe par action. confirm="OUI" pour supprimer ou mettre à jour.
6. Notifications : notifier("nom", ...) vers BotPanel. Liste-moi les notifications à créer dans BotPanel avec leurs variables.
7. Un problème grave propre au site (tâche bloquée, service externe en panne) s'ajoute dans /statut → problemes : le hub me prévient alors.
8. .env.example : NOM_SERVICE, PORT, PASSERELLE_URL_SITE=https://[nom].super-nono.cc. Version du site 0.1.0 (VERSION_SITE et sw.js).

VÉRIFIER ET LIVRER
9. Passe VERIFICATION.md point par point et donne-moi le tableau (Conforme / À corriger / Sans objet).
10. Teste : une personne, de faux en-têtes X-Authentik-* sans la clé (refusés), une machine avec jeton, le MCP de bout en bout, téléphone (390 px) et ordinateur, clair et sombre.
11. Travaille sur une branche et ouvre une pull request avec des captures. Dans la description : ce que je dois mettre dans le hub (sous-domaine, IP:port, accès, chemins ouverts), les règles de pare-feu Proxmox, les notifications à créer dans BotPanel, la commande d'installation (sudo ./deploy/installer.sh).
12. Attends mon accord avant de fusionner.
```
