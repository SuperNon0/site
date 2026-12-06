#!/usr/bin/env bash
# Installe le service qui permet « Mettre à jour » depuis Paramètres. Le MÊME sur tous les sites.
# Appelé par deploy/installer.sh et mettre-a-jour.sh, en root, dans le LXC. Sans systemd : rien.
set -euo pipefail
cd "$(dirname "$(readlink -f "$0")")/.."   # dossier du site
DIR="$(pwd)"
SERVICE="$(sed -n 's/^NOM_SERVICE=//p' .env 2>/dev/null | tail -1)"; SERVICE="${SERVICE:-site}"
UTILISATEUR="$(stat -c %U "$DIR")"
command -v systemctl >/dev/null 2>&1 && [ -d /run/systemd/system ] || { echo "  · pas de systemd : bouton « Mettre à jour » indisponible"; exit 0; }
chmod +x maj/agent.sh mettre-a-jour.sh
mkdir -p data/maj && chown "$UTILISATEUR" data/maj

cat >/etc/systemd/system/$SERVICE-maj.service <<UNIT
[Unit]
Description=$SERVICE : mise à jour demandée depuis Paramètres
[Service]
Type=oneshot
ExecStart=$DIR/maj/agent.sh
TimeoutStartSec=30min
UNIT
cat >/etc/systemd/system/$SERVICE-maj.path <<UNIT
[Unit]
Description=$SERVICE : surveille les demandes de mise à jour
[Path]
PathExists=$DIR/data/maj/demande-maj
PathExists=$DIR/data/maj/demande-verif
PathExists=$DIR/data/maj/demande-retour
Unit=$SERVICE-maj.service
[Install]
WantedBy=multi-user.target
UNIT
cat >/etc/systemd/system/$SERVICE-maj-verif.service <<UNIT
[Unit]
Description=$SERVICE : y a-t-il une nouvelle version ?
[Service]
Type=oneshot
ExecStart=$DIR/maj/agent.sh --verifier
UNIT
cat >/etc/systemd/system/$SERVICE-maj-verif.timer <<UNIT
[Unit]
Description=$SERVICE : vérifie les nouveautés toutes les 6 heures
[Timer]
OnBootSec=10min
OnUnitActiveSec=6h
[Install]
WantedBy=timers.target
UNIT
systemctl daemon-reload
systemctl enable --now $SERVICE-maj.path $SERVICE-maj-verif.timer >/dev/null 2>&1
echo "service" > data/maj/service && chmod 644 data/maj/service
systemctl start --no-block $SERVICE-maj-verif.service >/dev/null 2>&1 || true
echo "  ✓ bouton « Mettre à jour » actif ($SERVICE-maj)"
