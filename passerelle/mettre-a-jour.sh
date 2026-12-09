#!/usr/bin/env bash
# Met à jour la passerelle : nouveau code du hub, nouvelles images, puis reconfigure Authentik
# (sans rien effacer : la configuration est idempotente).
# Usage :  sudo ./mettre-a-jour.sh
set -euo pipefail
cd "$(dirname "$0")"

if git -C .. rev-parse >/dev/null 2>&1; then
  echo "→ Récupération du code"
  git -C .. pull --ff-only
fi
echo "→ Sauvegarde rapide de la base Authentik (data/sauvegardes/)"
mkdir -p data/sauvegardes
docker compose exec -T postgresql pg_dump -U authentik authentik | gzip > "data/sauvegardes/authentik-$(date +%F-%H%M).sql.gz" || true
ls -1t data/sauvegardes/*.sql.gz 2>/dev/null | tail -n +8 | xargs -r rm -f

TOUT=1 ./maj/apres-git.sh   # à la main : on refait tout (images et configuration d'Authentik)
echo "→ Bouton « Mettre à jour » du hub"
./maj/installer-service.sh || echo "  · service de mise à jour pas installé (pas grave)"
echo "✅ À jour."
