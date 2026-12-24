# Module « machines » (choix de Noë du 24/12/2026)

Sites → Machines (`/panel/machines`) : le processeur et la mémoire de chaque machine de Proxmox, et la santé des disques.

- **Machines** : `GET /api/panel/machines` (`/cluster/resources`), la plus chargée d'abord. Une machine dépliée montre
  ses courbes sur 24 h ou 30 jours : `…/<noeud>/<lxc|qemu>/<vmid>/courbes?p=24h|30j` (`rrddata` de Proxmox, qui garde
  déjà l'historique : rien n'est copié dans le hub). Même droit que le reste : `VM.Audit`.
- **Disques** : relevés une fois par jour (`relever_disques`), gardés dans la table `disques`. Il faut un droit de plus,
  seulement pour lire : `Sys.Audit` sur `/`, à l'utilisateur ET au jeton. Sans lui, la page donne les 3 lignes à coller
  dans le shell de Proxmox (`commandes_droit`).
  - vie restante (`wearout` de Proxmox = ce qui RESTE, en %) : alerte à 20, 10 et 5 % ;
  - erreurs : attributs SMART 5, 187, 197, 198 (SATA), « Media and Data Integrity Errors » (NVMe) : alerte à chaque hausse ;
  - santé SMART autre que PASSED / OK : alerte tout de suite.
  Jamais deux alertes pour la même chose (`signale`) ; un disque remplacé repart de zéro (clé = numéro de série).
- Alertes : `disque_fatigue` (usure, erreurs) ; `disque_urgence` si le disque se dit lui-même en mauvais état.
- Les courbes se dessinent avec `Hub.courbe` (`static/hub.js`), aussi utilisé par la fiche d'un site (temps de réponse).

Tests : `tests/test_choix_du_24.py` (réponses de Proxmox simulées ; pas essayé sur le vrai serveur).
