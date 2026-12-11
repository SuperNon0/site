#!/usr/bin/env bash
# Met à jour la passerelle : nouveau code du hub, puis seulement ce qui a changé (voir maj/apres-git.sh :
# images et configuration d'Authentik refaites seulement si leurs fichiers ont changé).
# Lancé par le bouton « Mettre à jour » du hub (maj/agent.sh) ou à la main.
# Usage :  sudo ./mettre-a-jour.sh          (rapide : seulement ce qui a changé)
#          sudo ./mettre-a-jour.sh --tout   (refait tout : images et configuration d'Authentik)
set -euo pipefail
cd "$(dirname "$0")"
[ "${1:-}" = "--tout" ] && export TOUT=1
t0=$(date +%s)
etape() { echo "→ $* ($(( $(date +%s) - t0 )) s)"; }

if git -C .. rev-parse >/dev/null 2>&1; then
  etape "Récupération du code"
  git -C .. pull --ff-only
fi
etape "Sauvegarde rapide de la base Authentik (data/sauvegardes/)"
mkdir -p data/sauvegardes
docker compose exec -T postgresql pg_dump -U authentik authentik | gzip -1 > "data/sauvegardes/authentik-$(date +%F-%H%M).sql.gz" || true
ls -1t data/sauvegardes/*.sql.gz 2>/dev/null | tail -n +8 | xargs -r rm -f

./maj/apres-git.sh

# Le service du bouton « Mettre à jour » : remis seulement si ses fichiers ont changé (ou --tout).
MEMO=data/panel/maj-empreintes
mkdir -p "$MEMO"
emp="$(cat maj/installer-service.sh maj/agent.sh 2>/dev/null | sha256sum | cut -c1-16)"
if [ "${TOUT:-0}" = "1" ] || [ "$(cat "$MEMO/service" 2>/dev/null)" != "$emp" ]; then
  etape "Bouton « Mettre à jour » du hub (service remis)"
  if ./maj/installer-service.sh; then echo "$emp" > "$MEMO/service"; else echo "  · service de mise à jour pas installé (pas grave)"; fi
fi
etape "✅ À jour"
