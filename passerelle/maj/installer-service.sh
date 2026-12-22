#!/usr/bin/env bash
# Installe (ou remet) le service de mise à jour depuis le hub : appelé par installer.sh
# et mettre-a-jour.sh, en root, dans le LXC. Sans systemd, ne fait rien.
set -euo pipefail
cd "$(dirname "$(readlink -f "$0")")/.."   # passerelle/
DIR="$(pwd)"
command -v systemctl >/dev/null 2>&1 && [ -d /run/systemd/system ] || { echo "  · pas de systemd : bouton « Mettre à jour » du hub indisponible"; exit 0; }
chmod +x maj/agent.sh maj/installer-menage.sh
mkdir -p data/hub/maj
chown 1000:1000 data/hub/maj

cat >/etc/systemd/system/passerelle-maj.service <<UNIT
[Unit]
Description=Passerelle : mise à jour demandée depuis le hub
[Service]
Type=oneshot
ExecStart=$DIR/maj/agent.sh
TimeoutStartSec=45min
UNIT
cat >/etc/systemd/system/passerelle-maj.path <<UNIT
[Unit]
Description=Passerelle : surveille les demandes de mise à jour du hub
[Path]
PathExists=$DIR/data/hub/maj/demande-maj
PathExists=$DIR/data/hub/maj/demande-verif
Unit=passerelle-maj.service
[Install]
WantedBy=multi-user.target
UNIT
cat >/etc/systemd/system/passerelle-maj-verif.service <<UNIT
[Unit]
Description=Passerelle : y a-t-il une nouvelle version ?
[Service]
Type=oneshot
ExecStart=$DIR/maj/agent.sh --verifier
UNIT
cat >/etc/systemd/system/passerelle-maj-verif.timer <<UNIT
[Unit]
Description=Passerelle : vérifie les nouveautés toutes les 5 minutes
[Timer]
OnBootSec=2min
OnUnitActiveSec=5min
[Install]
WantedBy=timers.target
UNIT
./maj/installer-menage.sh   # ménage du dimanche et bouton Réparer
systemctl daemon-reload
systemctl reset-failed passerelle-maj.path passerelle-maj.service >/dev/null 2>&1 || true   # un ancien blocage ne gêne plus
systemctl enable --now passerelle-maj.path passerelle-maj-verif.timer >/dev/null 2>&1
echo "service" > data/hub/maj/service
chmod 644 data/hub/maj/service
systemctl start --no-block passerelle-maj-verif.service >/dev/null 2>&1 || true
echo "  ✓ bouton « Mettre à jour » du hub actif (service passerelle-maj)"
