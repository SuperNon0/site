#!/usr/bin/env bash
# Met à jour le site : sauvegarde de la base, nouveau code, dépendances, redémarrage.
# Le MÊME sur tous les sites faits avec le site de base. Lancé par Paramètres → Mise à jour
# (via maj/agent.sh), ou à la main : sudo ./mettre-a-jour.sh
# Ne touche JAMAIS au fichier .env.
set -euo pipefail
cd "$(dirname "$(readlink -f "$0")")"
SERVICE="$(sed -n 's/^NOM_SERVICE=//p' .env 2>/dev/null | tail -1)"
SERVICE="${SERVICE:-site}"

echo "→ Sauvegarde de la base (data/sauvegardes/)"
mkdir -p data/sauvegardes
if [ -f data/site.db ]; then
  python3 -c "import sqlite3,sys; s=sqlite3.connect('data/site.db'); d=sqlite3.connect(sys.argv[1]); s.backup(d)" \
    "data/sauvegardes/site-$(date +%F-%H%M).db"
  ls -1t data/sauvegardes/site-*.db 2>/dev/null | tail -n +15 | xargs -r rm -f
fi

echo "→ Récupération du code"
git pull --ff-only

echo "→ Dépendances"
.venv/bin/pip install --quiet -r requirements.txt

echo "→ Redémarrage de $SERVICE"
systemctl restart "$SERVICE"
for i in $(seq 1 30); do
  curl -fsS "http://127.0.0.1:${PORT:-$(sed -n 's/^PORT=//p' .env | tail -1)}/sante" >/dev/null 2>&1 && break
  sleep 2
done
./maj/installer-service.sh >/dev/null || true
echo "✅ À jour."
