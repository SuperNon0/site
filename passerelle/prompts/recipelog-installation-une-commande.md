# RecipeLog : l'installation en une seule commande, ce que le script doit garantir

Pour le projet RecipeLog. Complète [`recipelog-rejoint-le-hub.md`](recipelog-rejoint-le-hub.md) (§8 et §9).
Demande de Noë (30/12/2026) : installer son RecipeLog à lui (`noe`, avec ses recettes) **en une seule commande collée dans le Shell de
Proxmox**, et quelque chose de solide. Le projet Hub relit et essaie le script avant qu'il arrive chez Noë.

## 1. La forme

```
bash -c "$(curl -fsSL https://raw.githubusercontent.com/SuperNon0/recipelogs/hub/deploy/hub/proxmox.sh)"
```

- `deploy/hub/proxmox.sh` : lancé en root sur **l'hôte Proxmox**. Il crée le conteneur, va chercher la copie des recettes dans la VM de la
  plateforme, puis lance `installer.sh` dans le conteneur.
- `deploy/hub/installer.sh` : dans le conteneur, pose tout (paquets, code, base, `.env`, import, service).
- Tout le script dans une fonction appelée à la dernière ligne : un téléchargement coupé n'exécute rien.
- Modèles à suivre : `passerelle/consoles/proxmox.sh` (questions, choix de l'IP, création du conteneur) et votre `plateforme/creer-vm.sh`.
- Toutes les questions **au début**, avec une valeur proposée (Entrée = garder), puis un résumé et un seul « oui ». Ensuite, plus aucune
  question. Noë est souvent sur iPhone : réponses courtes, rien à recopier.

## 2. Avant de toucher à quoi que ce soit

Tout contrôler d'abord. Si un point manque : une phrase simple, et rien n'a été créé.

- root, `pct`, `qm`, `pvesh`, `pveam` présents ; Internet et GitHub joignables ; la branche demandée existe.
- La VM de la plateforme : la trouver par son nom (`recipelog-plateforme`), sinon la demander. Elle est allumée et son agent répond
  (`qm guest cmd <vmid> ping`). `recipelog-instance` existe dedans et l'instance `noe` aussi.
- Numéro de conteneur libre, IP libre, stockage avec assez de place (disque demandé plus une marge), mémoire libre sur l'hôte, place sur
  l'hôte pour l'archive.
- Un autre passage du script n'est pas déjà en cours (`flock`).

## 3. `noe` n'est jamais abîmée

- Seules commandes permises sur la plateforme : `recipelog-instance sauvegarder noe --etiquette hub`, `recipelog-instance exporter`, et de
  la lecture. Aucun arrêt, aucune mise à jour, aucune suppression, rien sur les autres clients. (`sauvegarder` fait aussi son ménage
  habituel des vieilles sauvegardes : c'est normal, comme chaque nuit.)
- C'est une **VM**, pas un conteneur : `pct exec` n'y entre pas. Avec `qm guest exec`, la réponse est du JSON et la sortie est limitée
  en taille : une archive de plusieurs Mo passée d'un coup serait **coupée**. Exporter dans un fichier de la VM, le sortir par morceaux en
  base64 (ou par SSH si la clé de l'hôte y entre), puis comparer taille et SHA-256 des deux côtés. Regarder `exitcode` **et**
  `out-truncated`, pas seulement le retour de `qm`. Attention au délai par défaut de `qm guest exec` (30 s) : mettre `--timeout`.
- Le fichier provisoire de la VM est en `0600` et effacé à la fin, même en cas d'échec.
- L'archive est contrôlée avant de servir : `tar -tzf`, présence de `base.dump`, `infos.json` et des fichiers, `pg_restore --list`,
  nombre de fichiers égal à celui de `infos.json`.

## 4. Le nouveau conteneur

- Toujours un conteneur **neuf**. Si le numéro ou le nom existe déjà et ne vient pas de ce script : arrêt. Le script reconnaît le sien à
  une marque qu'il a écrite lui-même (description du conteneur et fichier dedans), jamais au seul nom.
- En cas d'échec : le conteneur créé pendant **ce** passage est arrêté et gardé pour comprendre, et le message dit comment l'effacer. Le
  script n'efface jamais un conteneur tout seul.
- Relancer la commande après un échec reprend dans le même conteneur, sans rien casser. La relancer sur un site qui marche ne remplace
  **pas** les données : il le dit et s'arrête, sauf avec l'option du §6.

## 5. La base

- Import dans une base **provisoire**, avec `pg_restore --exit-on-error --no-owner --no-acl`. PostgreSQL au moins aussi récent que celui
  de la plateforme (16) : Debian 12 fournit la 15, qui peut refuser l'archive. Prendre le dépôt PostgreSQL officiel, ou Debian 13 (17).
- **Toujours en UTF8.** Le modèle Debian de Proxmox a `LANG=C` : sans précision, PostgreSQL crée une base `SQL_ASCII` où « é » ne
  retrouve pas « É ». Créer chaque base avec `-T template0 -E UTF8 --locale=fr_FR.UTF-8`, et contrôler les accents avant de dire ✅.
  Correctif essayé : [`recipelog-correctif-accents.patch`](recipelog-correctif-accents.patch).
- Migrations, puis comparaison avec la source : recettes, ingrédients, dossiers, catégories, cahiers, listes de courses, fichiers. Les
  nombres de la source se lisent **dans l'archive** (restaurée avant migration), pas dans l'instance, qui a pu bouger entre-temps.
- La base provisoire ne prend le nom définitif qu'une fois tout égal. Un écart arrête tout et affiche les deux nombres.
- Les vieux réglages de la plateforme (clé `droits`, clé Claude) sont retirés de la copie, jamais de la source.

## 6. Le jour du vrai passage

Même commande avec `--rafraichir` : nouvelle copie de `noe`, import dans une base provisoire, comparaison, puis échange. L'ancienne base du
nouveau site est **renommée**, pas effacée. Avant l'échange, le script montre combien de recettes ont été ajoutées ou changées sur le nouveau
site depuis la première copie, et demande un « oui » : elles seraient remplacées. `--etat` ne change rien et dit où on en est.

## 7. Console fermée, coupure

Noë ouvre le Shell par `proxmox.super-nono.cc`, qui passe par la Passerelle, souvent depuis l'iPhone : la fenêtre **va** se fermer.

- Après le « oui », le travail part détaché (`systemd-run --unit=recipelog-hub --collect`, ou `setsid`), avec un journal
  (`/root/recipelog-hub.log`, `0600`). La fenêtre ne fait que l'afficher.
- Relancer la même commande pendant que ça tourne rouvre l'affichage au lieu de recommencer.
- Le script ne redémarre jamais la Passerelle.

## 8. Dire vrai

- Avec `set -e`, une fonction appelée dans un `if`, `||` ou `&&` ne s'arrête **pas** à la première erreur : `|| return 1` à chaque étape
  importante. Pas de `| tail` ni de `|| true` qui cache un échec.
- « ✅ Installé » seulement si : le commit en place est celui demandé, le service est actif, `/sante` donne la bonne version, les nombres
  sont égaux, un en-tête `X-Authentik-Email` sans clé est refusé (401), et tout tient encore après un redémarrage du conteneur.
- Toute erreur dit trois choses : ce qui a raté, dans quel état c'est (« ton RecipeLog actuel marche toujours, rien n'y a changé »), quoi
  faire. Jamais « rien n'a été changé » si ce n'est pas vérifié.
- À la fin : l'adresse `IP:3000`, les nombres comparés, et ce qui reste à faire dans le hub, en trois lignes.

## 9. Secrets

- `PASSERELLE_CLE` : saisie cachée, ou lue dans le conteneur de la Passerelle après accord. « Entrée = plus tard » est permis : le site
  refuse alors tout le monde jusqu'au branchement de l'agent, et le script le dit.
- `PASSERELLE_MCP_SECRET` et le mot de passe PostgreSQL : tirés au hasard dans le conteneur.
- Aucun secret dans le journal, dans les arguments d'une commande (`ps` les montre), ni dans le dépôt. `.env` en `0600`, au compte du site.

## 10. Essais à livrer avec le script

Avec de faux `pct` et `qm` s'il n'y a pas de Proxmox, mais un **vrai** PostgreSQL et une vraie archive (instance `test`). Après
chaque échec : la source est identique (empreinte), le message est vrai, et relancer la commande finit bien.

| Cas provoqué | Attendu |
|---|---|
| Archive coupée au milieu, ou un seul octet changé | Refus avant l'import |
| Terminal fermé (vrai pty) pendant l'import | Le travail finit, relancer montre la fin |
| Disque plein pendant l'export, puis pendant l'import | Arrêt clair, base provisoire seulement |
| Internet coupé pendant l'installation des paquets | Arrêt clair, relance possible |
| Une recette manque après l'import | Arrêt avec les deux nombres |
| Le site ne démarre pas | Pas de « ✅ » |
| Commande lancée deux fois en même temps | Une seule travaille |
| Commande relancée sur un site qui marche, avec une recette ajoutée | La recette est toujours là |
| Conteneur du même nom qui n'est pas le nôtre | Arrêt, rien touché |
| Extinction de l'hôte au milieu | Relance possible, source intacte |
| Mise à jour ratée après une migration, puis « Restaurer » depuis le hub (§8 de l'autre texte) | Base et fichiers comme avant |

## 11. À envoyer au projet Hub pour la relecture

Le numéro du commit, les deux scripts, le résultat de chaque ligne du tableau, et ce qui n'a pas pu être essayé. Tout changement des
scripts après le feu vert demande une nouvelle relecture : la commande donnée à Noë contiendra **le commit relu**, pas le nom de la branche.
