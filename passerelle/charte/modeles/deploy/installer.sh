#!/usr/bin/env bash
# Installe le site dans un LXC Debian/Ubuntu (Proxmox), en root, depuis le dossier du site :
#   sudo ./deploy/installer.sh
# Crée .venv, le service systemd (NOM_SERVICE du .env) et le bouton « Mettre à jour ».
# Ne réécrit jamais un .env existant.
set -euo pipefail
cd "$(dirname "$(readlink -f "$0")")/.."
DIR="$(pwd)"
[ -f .env ] || { cp .env.example .env; echo "→ .env créé depuis .env.example : remplis PASSERELLE_CLE (hub → Brancher un projet)."; }
SERVICE="$(sed -n 's/^NOM_SERVICE=//p' .env | tail -1)"; SERVICE="${SERVICE:-site}"
PORT="$(sed -n 's/^PORT=//p' .env | tail -1)"; PORT="${PORT:-8000}"
apt-get install -y -qq python3-venv git curl >/dev/null
id -u site >/dev/null 2>&1 || useradd --system --home "$DIR" --shell /usr/sbin/nologin site
python3 -m venv .venv
.venv/bin/pip install --quiet -r requirements.txt
mkdir -p data && chown -R site:site data
cat >/etc/systemd/system/$SERVICE.service <<UNIT
[Unit]
Description=$SERVICE (site de Noë, charte de la passerelle)
After=network-online.target
[Service]
User=site
WorkingDirectory=$DIR
EnvironmentFile=$DIR/.env
ExecStart=$DIR/.venv/bin/gunicorn -w 2 -b 0.0.0.0:$PORT "appli:create_app()"
Restart=on-failure
[Install]
WantedBy=multi-user.target
UNIT
systemctl daemon-reload
systemctl enable --now $SERVICE
./maj/installer-service.sh
echo "✅ $SERVICE tourne sur le port $PORT. Ajoute-le dans le hub (Sites → Ajouter) avec l'IP:port de ce LXC."
