# Charte des sites de Noë

Ce que tout site de Noë sur super-nono.cc doit avoir, et comment ça doit marcher.
Ce n'est **pas** un site à installer : c'est un référentiel, avec du code de référence.

- [`CHARTE.md`](CHARTE.md) : la charte, fonction par fonction (quoi, comment, où est le modèle).
- [`CLAUDE-charte.md`](CLAUDE-charte.md) : les règles pour Claude, à copier dans le `CLAUDE.md` de chaque site.
- [`VERIFICATION.md`](VERIFICATION.md) : la liste point par point (« vérifie le site X »).
- [`modeles/`](modeles/) : les morceaux de code de référence en Python / Flask.

## Les modèles

| Fonction | Fichier |
|---|---|
| Charte « Encre » | `appli/static/encre/` (lien vers le kit du hub) |
| Connexion Authentik | `appli/passerelle_auth.py` (lien vers le kit) |
| Paramètres communs | `appli/templates/parametres.html`, `appli/reglages.py`, `appli/static/commun.js` |
| Logo, icônes, appli sur l'écran d'accueil | `appli/marque.py`, `appli/routes.py`, `appli/static/sw.js` |
| Notifications BotPanel | `appli/notifications.py` |
| MCP (un seul outil `site`) | `appli/mcp.py` |
| `/sante`, `/statut` | `appli/routes.py` |
| Sauvegardes, migrations | `appli/sauvegardes.py`, `appli/reglages.py` |
| Mes données (export / import) | `appli/donnees.py` |
| Erreurs récentes | `appli/erreurs.py` |
| Version et nouveautés | `nouveautes.json`, `appli/nouveautes.py` |
| Mise à jour avec retour en arrière | `mettre-a-jour.sh`, `maj/`, `appli/maj.py` |
| Installation Proxmox + pare-feu | `deploy/proxmox.sh`, `deploy/installer.sh` |
| Idées pour plus tard | `docs/IDEES.md` |

Pour essayer les modèles sur sa machine :

```bash
cd passerelle/charte/modeles
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
PASSERELLE_DEV_EMAIL=moi@exemple.fr PASSERELLE_DEV_ADMIN=1 .venv/bin/python run.py
```

Pour un nouveau site ou un site qui rejoint le panel : l'assistant du hub (**Sites → Ajouter → Nouveau
site**), qui écrit le prompt complet (kits, barre commune `kit.menu`, voir `passerelle/docs/barre-commune.md`).
Les modèles ci-dessus ne servent plus qu'aux sites pas encore passés au panel. Les sites qui ne sont pas en
Flask (BotPanel en FastAPI, Jeux et MultiOutils en Node, RecipeLog en Next.js) gardent leur
techno : ils reprennent les mêmes adresses, le même HTML, les mêmes fichiers `static/encre/`
et `commun.js`, et le même comportement.
