# Site d'essai

Un site **vide exprès** : il n'a que les modules communs, une section « Essai » (trois réglages : texte,
interrupteur, liste), une section dessinée à la main, une note par personne (pour essayer « Qui utilise ce
site ») et un bouton « Provoquer une erreur ». Chaque nouveau module suit toujours le même chemin :
**hub, puis site d'essai, puis les vrais sites**.

- `python/` : la version Python (Flask + kit `kits/python/`). Port 8100.
- `node/` : la version Node, identique à l'écran (étape 4).
- `creer-lxc.sh` : crée le petit LXC (1 cœur, 512 Mo) et installe le site (à lancer dans le shell du node Proxmox).

## Installer

1. Shell du node Proxmox :
   `bash -c "$(curl -fsSL https://raw.githubusercontent.com/SuperNon0/site/main/passerelle/site-essai/creer-lxc.sh)"`
   (avant la fusion : `BRANCHE=claude/project-thread-8luml2` devant, et la même branche dans l'adresse).
2. Passerelle → Sites → Ajouter : « Essai », sous-domaine `essai`, adresse `IP:8100`, réservé aux admins.
3. Panel → Essai → Clé → « Brancher l'agent », dossier `/opt/site/passerelle/site-essai/python` ; coller la
   commande dans la console du conteneur (`pct enter <CT>`).

## Lancer sur un ordinateur (sans Passerelle)

```bash
cd passerelle/site-essai/python
pip install -r requirements.txt
PASSERELLE_DEV_EMAIL=moi@exemple.fr PASSERELLE_DEV_ADMIN=1 flask --app app run -p 8100
```

Sans agent, il n'y a pas de copie de l'interface commune : copie le contenu de `https://<hub>/commun/v1/`
dans `/var/lib/passerelle-agent/commun/v1/` (ou mets `PASSERELLE_SITE_JSON` vers un dossier qui l'a).
