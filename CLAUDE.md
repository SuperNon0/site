# CLAUDE.md

Ce dépôt contient **la passerelle super-nono.cc** : Authentik + hub + tunnel
Cloudflare, dans un seul LXC Proxmox. Tout le code est dans `passerelle/`.
Commence par lire [`passerelle/README.md`](passerelle/README.md).

## Repères

- Hub (Flask) : `passerelle/hub/hub/`. Configuration d'Authentik par API,
  relançable : `passerelle/hub/hub/configurer.py`.
- Kit pour les sites : `passerelle/hub/hub/static/kit/` (règles pour Claude dans
  `CLAUDE-passerelle.md`).
- Design « Encre » 1.3 (plus aucun effet verre : ni style « Verre », ni flou, à la demande de Noë) : `passerelle/hub/hub/static/encre/` (`LISEZMOI.md`).
- MCP : `passerelle/docs/mcp-oauth.md` (chaque site est son propre guichet OAuth).
- Prompts à copier : `passerelle/prompts/`.

## Règles

- Réponses et textes en français simple.
- Un site ne croit les en-têtes `X-Authentik-*` que si `X-Passerelle-Cle` vaut
  `PASSERELLE_CLE`. Ne jamais affaiblir ce contrôle.
- Pas de page de connexion ni de mot de passe dans les sites : c'est Authentik.
- Les notifications passent par BotPanel, jamais par Discord en direct.
- `main` est la seule branche durable ; une branche de travail par tâche, supprimée
  après fusion.
- Le guide `passerelle/docs/guide-installation.html` est aussi publié en page en
  ligne : le mettre à jour quand l'installation change.
