# Module « Mise à jour »

Mettre la passerelle à jour depuis GitHub, depuis Paramètres → Mise à jour (Administration).
Le hub ne fait que déposer une demande dans le dossier partagé (`service.py`) ; le service installé par
`mettre-a-jour.sh` fait le travail hors du conteneur et écrit son état (`etat.json`, `dispo.json`,
`version.json`, `journal.txt`). La page suit l'avancement et attend que le hub redémarre.

- `GET /api/maj`, `POST /api/maj/verifier`, `POST /api/maj/lancer` (admins).
- `/statut` signale une mise à jour ratée. Commun : oui (même section dans chaque site).
- À venir (étape 2) : mises à jour des sites par leur agent, « branche suivie ».

## Un seul chemin (9/12/2026, demande de Noë)

La Passerelle se met à jour **ici seulement** (Paramètres → Mise à jour). Quand l'agent du panel est
branché sur la Passerelle (site 0), ce module passe par lui (ordres `chercher_maj`, `mettre_a_jour`,
`revenir`, comme pour les sites : sauvegarde d'abord, retour tout seul si le hub ne revient pas).
Le panel montre la carte de la Passerelle, mais son bouton « Mettre à jour » renvoie ici. Sans agent,
l'ancien service systemd (`service.py`, `maj/agent.sh`) prend le relais.

## Lire avant d'installer (24/12/2026, agent 1.6.0)

La recherche de l'agent rend aussi `notes` : les entrées de `nouveautes.json` plus récentes que la version en place (8 versions
et 24 Ko au plus, car le hub refuse un battement de plus de 64 Ko). `dispo.notes` les donne à l'interface commune :
`Commun.notes` les dessine, `Commun.lireAvant` les montre avant « Mettre à jour » (hub, panel, chaque site).
`GET /api/panel/tout` : la même chose pour « Tout mettre à jour ». Vieil agent ou fichier illisible : titres des changements.

« Vérifier » (1/1/2027) : rien à installer, le bouton cherche (`chercher_maj`) et « Mettre à jour quand même » passe dans « ⋯ ». Hub et
fiche d'un site seulement (`chercher: true`) : le kit d'un site n'accepte pas cette action, et la recherche se fait déjà seule.
