# Prompt : créer un nouveau site

Clique sur l'icône « copier » en haut à droite du bloc, puis colle le tout dans Claude Code, dans le dépôt du nouveau projet. Remplace d'abord les trois lignes entre crochets.

```text
Crée ce nouveau site en suivant la charte des sites de Noë (passerelle super-nono.cc).

Le site : [ce que fait le site, en deux ou trois phrases]
Sous-domaine : [nom].super-nono.cc
Langage : [Python/Flask conseillé : les modèles de la charte sont en Flask. Sinon dis-le.]

RÉFÉRENCES : dépôt GitHub SuperNon0/site, branche main. Si tu n'y as pas accès, arrête-toi et dis-le-moi.
- passerelle/charte/ : la charte (CHARTE.md, CLAUDE-charte.md, VERIFICATION.md) et ses modèles de code (modeles/).
- passerelle/hub/hub/static/encre/ : la charte « Encre » (LISEZMOI.md, demo.html pour toutes les briques).
- passerelle/docs/brancher-un-projet.md et passerelle/docs/mcp-oauth.md.

1. Lis CHARTE.md en entier. Copie passerelle/charte/modeles/ dans ce dépôt en suivant les liens (cp -rL : les vrais fichiers, pas les liens) : c'est le point de départ. Crée le CLAUDE.md du projet avec CLAUDE-charte.md, plus une partie « Ce site » (ce qu'il fait, son sous-domaine, ses données).
2. Respecte CLAUDE-charte.md en entier : charte Encre sans aucune couleur en dur, ni vert ni effet verre, lavande par défaut, même page Paramètres, mêmes fonctions communes, bulle « ? » pour chaque réglage et chaque fonction, fenêtres fermées seulement par leur croix, Encre.saisie sur chaque page qui modifie. Ne modifie jamais les fichiers communs listés dans CLAUDE-charte.md.
3. Ajoute seulement ce qui est propre au site : ses pages (dans _base.html : 3 ou 4 onglets + « Plus »), son style dans site.css, ses scripts dans site.js, ses réglages dans reglages.CHAMPS et la section « Ce site » de Paramètres, ses raccourcis de recherche, ses tables (reglages.SCHEMA puis MIGRATIONS, et donnees.TABLES pour l'export), ses pages en lecture dans PARCOURS (mcp.py).
4. Données : avant de coder des données qui appartiennent à des personnes, demande-moi : partagées entre tous, ou séparées par compte (un compte par e-mail Authentik) ?
5. MCP : ajoute les outils du site dans mcp.py avec @outil, peu nombreux, descriptions courtes (chaque outil coûte des crédits) ; regroupe par action. confirm="OUI" pour supprimer ou mettre à jour.
6. Notifications : notifier("nom", ...) vers BotPanel. Liste-moi les notifications à créer dans BotPanel avec leurs variables.
7. Un problème grave propre au site (tâche bloquée, service externe en panne) s'ajoute dans /statut → problemes : le hub me prévient alors.
8. .env.example : NOM_SERVICE, PORT, PASSERELLE_URL_SITE=https://[nom].super-nono.cc. nouveautes.json : une seule entrée « 0.1.0 », première version. Versions (règle de Noë) : toujours trois nombres X.Y.Z, dans `nouveautes.json` (la première entrée donne la version du site). Chaque changement poussé fait monter la version et ajoute une entrée en tête : grosse mise à jour (nouvelles fonctions) +0.1.0, ou +0.2.0 si elle est très grosse ; petite correction +0.0.1 (la correction dans `corrections`). Tant que Noë n'a pas validé le site : 0.x.y ; quand il le valide : 1.0.0, puis 1.1.0, 1.1.1… Jamais deux changements poussés avec la même version ; la `VERSION` de `sw.js` suit. deploy/proxmox.sh : change DEPOT, NOM_DEFAUT et PORT. docs/IDEES.md : vide pour commencer.

VÉRIFIER ET LIVRER
9. Passe passerelle/charte/VERIFICATION.md point par point et donne-moi le tableau (Conforme / À corriger / Sans objet).
10. Teste : une personne, de faux en-têtes X-Authentik-* sans la clé (refusés), une machine avec jeton, le MCP de bout en bout (site → verifier dit « tout est OK »), export puis import, téléphone (390 px) et ordinateur, clair et sombre.
11. Travaille sur une branche et ouvre une pull request avec des captures. Dans la description : ce que je dois mettre dans le hub (sous-domaine, IP:port, accès, chemins ouverts), les règles de pare-feu Proxmox, les notifications à créer dans BotPanel (dont site_maj_annulee), la commande d'installation (deploy/proxmox.sh sur le node, ou sudo ./deploy/installer.sh dans un LXC existant).
12. Attends mon accord avant de fusionner.
```
