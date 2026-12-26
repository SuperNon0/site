# Module « Nouveau site » (panel 2.1)

`/panel/nouveau` (admins) : un assistant en trois blocs.

Page allégée le 17/12/2026 (Noë) : ne restent visibles que le nom, l'adresse, l'IP:port, le langage, site neuf ou
existant, et « Qui peut l'ouvrir » (Moi seul / Moi et ces personnes, cases à cocher, voir module `acces`). Le reste
(description, icône, dossier, service, utilisateur, branche, second agent `--instance`) est replié dans « Plus de
réglages », prérempli.

Plus de cases de modules ni de dossiers à sauvegarder : le prompt commence par **sept questions que Claude pose à Noë**
(un ou plusieurs comptes, Claude MCP, BotPanel, données…), avec le guide `passerelle/docs/modules-nouveau-site.md`.
Le site annonce lui-même ses modules dans son `passerelle.json` ; le panel n'a plus d'interrupteur.

« Nouveau site » est la même page que « Modifier » (`sites/formulaire.html`, `sites.js`). `GET /panel/logiciel` :
« Connecter Multi-outils » (le seul logiciel PC), ouverte depuis Paramètres → Administration ; c'est la seule page de
ce module (`page.html`, `nouveau.js`).

`POST /api/panel/nouveau` rend : le lien du site, la commande de l'agent (jeton montré une fois), le
`passerelle.json` et le prompt à coller dans le projet Claude du site (kit pris sur `/kit/<langage>/…`).

Pour défaire : Sites → Supprimer (retire le site d'Authentik, son agent, et toute ligne des modules qui le
concerne : `sites.nettoyer`). Tests : `tests/test_nouveau.py`.

**Logiciel PC** (genre `logiciel`, lanceur MultiOutils) : un seul pour l'instant (409 sinon). Le formulaire demande
le nom, le dossier du logiciel sur le PC et le fichier des nouveautés ; il rend le `passerelle.json`, la ligne
PowerShell de l'agent et le prompt. Tests : `tests/test_logiciel.py`.
