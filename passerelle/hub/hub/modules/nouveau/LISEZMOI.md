# Module « Nouveau site » (panel 2.1)

`/panel/nouveau` (admins) : un assistant en trois blocs.

1. **Le site** : nom, sous-domaine, IP:port (bouton Tester), icône, qui peut l'ouvrir (tous, certains groupes,
   admins). Le site est créé dans Authentik par le même code que « Ajouter un site » (`sites.enregistrer`).
2. **Le code** : Python ou Node, site neuf ou existant, dépôt GitHub (pour le prompt), dossier dans le LXC,
   service systemd, utilisateur Linux, branche, dossiers à sauvegarder, et le nom d'un second agent si le LXC
   en a déjà un (`--instance`).
3. **Les modules** du `passerelle.json` (les indispensables au panel sont toujours cochés) et « Qui utilise ce
   site » (posé tout de suite dans l'onglet Modules de la fiche).

`POST /api/panel/nouveau` rend : le lien du site, la commande de l'agent (jeton montré une fois), le
`passerelle.json` et le prompt à coller dans le projet Claude du site (kit pris sur `/kit/<langage>/…`).

Pour défaire : Sites → Supprimer (retire le site d'Authentik, son agent, et toute ligne des modules qui le
concerne : `sites.nettoyer`). Tests : `tests/test_nouveau.py`.

**Logiciel PC** (genre `logiciel`, lanceur MultiOutils) : un seul pour l'instant (409 sinon). Le formulaire demande
le nom, le dossier du logiciel sur le PC et le fichier des nouveautés ; il rend le `passerelle.json`, la ligne
PowerShell de l'agent et le prompt. Tests : `tests/test_logiciel.py`.
