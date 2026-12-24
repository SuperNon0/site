# Module « proxmox » (panel 3.5)

- Paramètres → Proxmox : adresse (`https://<ip>:8006`), identifiant du jeton (`hub@pve!panel`), secret (jamais renvoyé
  au navigateur), empreinte SHA-256 du certificat (« Lire l'empreinte », à comparer avec Proxmox → Système → Certificats).
- Jeton limité, créé par Noë dans le shell de Proxmox (les 5 lignes sont dans la section) : rôle `PasserelleHub` =
  `VM.Audit` + `VM.PowerMgmt` sur `/vms`, donné à l'utilisateur `hub@pve` ET au jeton (`--privsep 1` : le jeton n'a jamais plus de droits que son utilisateur). Jamais de mot de passe root.
- Fiche du site → Proxmox : processeur, mémoire, disque, durée ; « Redémarrer le conteneur » (confirmation), « Démarrer ».
  Le conteneur est retrouvé par l'IP du site (`net0`…`net9` de sa config), sinon choisi dans la liste.
- Appels : `GET /cluster/resources?type=vm`, `GET /nodes/<n>/lxc/<id>/config`, `GET …/status/current`,
  `POST …/status/reboot`, `POST …/status/start`. Erreurs en clair (jeton refusé, droits manquants, injoignable).

- Courbes et santé des disques : module `machines` (même client ; les disques demandent en plus `Sys.Audit` sur `/`).

Tests : `tests/test_panel.py` (réponses de Proxmox simulées).
