# Module « Mise à jour »

Mettre la passerelle à jour depuis GitHub, depuis Paramètres → Mise à jour (Administration).
Le hub ne fait que déposer une demande dans le dossier partagé (`service.py`) ; le service installé par
`mettre-a-jour.sh` fait le travail hors du conteneur et écrit son état (`etat.json`, `dispo.json`,
`version.json`, `journal.txt`). La page suit l'avancement et attend que le hub redémarre.

- `GET /api/maj`, `POST /api/maj/verifier`, `POST /api/maj/lancer` (admins).
- `/statut` signale une mise à jour ratée. Commun : oui (même section dans chaque site).
- À venir (étape 2) : mises à jour des sites par leur agent, « branche suivie ».
