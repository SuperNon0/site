# Site de base

Le point de départ de tous les sites de Noë sur super-nono.cc : un site vide
(Python / Flask) qui fait déjà tout ce qui est commun. On le copie, puis on ajoute
seulement les pages du site.

| Fonction | Où |
|---|---|
| Charte « Encre » (couleurs, polices, icônes, barre flottante, menus) | `appli/static/encre/` (lien vers le kit du hub) |
| Apparence partagée par tous les sites et tous les appareils | `data-encre-partage` dans `_base.html`, cookie du domaine, compte au hub |
| Connexion par Authentik, rôles par groupes | `appli/passerelle_auth.py` (lien vers le kit) |
| Page Paramètres commune | `appli/templates/parametres.html`, `appli/reglages.py` |
| Logo et icônes d'appli dessinés depuis le nom | `appli/marque.py` |
| Appli sur l'écran d'accueil (manifeste, icônes, service worker) | `appli/routes.py`, `appli/static/sw.js` |
| Notifications par BotPanel | `appli/notifications.py` → `notifier()` |
| MCP pour Claude (un seul lien, connexion automatique) | `appli/mcp.py` |
| Page de statut relevée par le hub (alerte si panne) | `/statut` dans `appli/routes.py` |
| Mise à jour depuis Paramètres (sauvegarde avant) | `mettre-a-jour.sh`, `maj/`, `appli/maj.py` |
| « Nouvelle version disponible » et « Recharger » | `_base.html`, `appli/static/commun.js` |
| Règles pour Claude | `CLAUDE-site-base.md` |
| Vérification point par point | `VERIFICATION.md` |

## Créer un nouveau site

Le plus simple : le prompt `passerelle/prompts/nouveau-site.md` dans un nouveau
projet Claude Code. À la main :

```bash
cp -rL passerelle/site-base/ ~/mon-site      # -L : copie les vrais fichiers, pas les liens
cd ~/mon-site && git init
cp CLAUDE-site-base.md CLAUDE.md
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
PASSERELLE_DEV_EMAIL=moi@exemple.fr PASSERELLE_DEV_ADMIN=1 .venv/bin/python run.py
```

Dans le LXC : `sudo ./deploy/installer.sh` (service systemd + bouton « Mettre à jour »),
puis dans le hub : Sites → Ajouter (sous-domaine, IP:port du LXC). Pare-feu Proxmox :
seule la passerelle (et BotPanel s'il appelle le site) atteint le port.

## Mettre un site à jour quand le site de base change

Claude ne touche pas aux sites lui-même : il dit à Noë quels sites sont concernés
et donne un prompt par site (dossier `prompts/` du projet). Le prompt remplace les
fichiers « qui ne se modifient jamais » (voir `CLAUDE-site-base.md`) par leur
nouvelle version et repasse `VERIFICATION.md`.

## Sites qui ne sont pas en Flask

BotPanel (FastAPI), Jeux et MultiOutils (Node), RecipeLog (Next.js) suivent le même
contrat sans copier le code Python : mêmes adresses (`/parametres`, `/sante`,
`/statut`, `/api/mcp`, `/manifest.webmanifest`, `/icones/…`), même HTML (copié de
`_base.html` et `parametres.html`), mêmes fichiers `static/encre/` et `commun.js`,
et `passerelle-auth.ts` pour la connexion et le MCP.
