# super-nono.cc

Une seule connexion (Authentik) pour tous les sites `*.super-nono.cc`, avec un
hub sur `super-nono.cc`. Tout est dans le dossier **[`passerelle/`](passerelle/)**.

| Tu veux… | Ouvre |
|---|---|
| Installer ou comprendre la passerelle | [`passerelle/README.md`](passerelle/README.md) |
| Le guide d'installation pas à pas | [`passerelle/docs/guide-installation.html`](passerelle/docs/guide-installation.html) |
| Créer un nouveau site | [`passerelle/prompts/nouveau-site.md`](passerelle/prompts/nouveau-site.md) |
| Mettre un site existant à niveau | [`passerelle/prompts/mettre-a-niveau.md`](passerelle/prompts/mettre-a-niveau.md) |

## Branches

- **`main`** : la seule branche à utiliser. C'est elle que la passerelle installe
  (`installer.sh`) et met à jour (`mettre-a-jour.sh`).
- Les branches `claude/...` sont des brouillons de travail : chacune est fusionnée
  dans `main` par une pull request, puis supprimée.
