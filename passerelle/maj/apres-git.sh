#!/usr/bin/env bash
# Ce qui suit la récupération du code : images, hub (avec l'agent), Authentik reconfiguré.
# Lancé par mettre-a-jour.sh, et par l'agent du panel (passerelle.json à la racine du dépôt,
# commande « installer ») : l'agent a déjà fait la sauvegarde et le « git » avant.
set -euo pipefail
cd "$(dirname "$(readlink -f "$0")")/.."   # dossier passerelle/

echo "→ Images et hub"
docker compose pull --quiet postgresql server worker aiguillage cloudflared
docker compose build --quiet hub
docker compose up -d --remove-orphans

echo "→ Attente d'Authentik"
for i in $(seq 1 90); do
  docker compose exec -T hub python -c "import urllib.request as u; u.urlopen('http://server:9000/-/health/ready/', timeout=3)" >/dev/null 2>&1 && break
  sleep 5
done
docker compose run --rm hub python -m hub.configurer
docker compose restart hub >/dev/null
echo "✓ Passerelle à jour"
