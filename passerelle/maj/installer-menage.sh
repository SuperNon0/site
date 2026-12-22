#!/usr/bin/env bash
# Installe (ou remet) les services du ménage : celui du dimanche (maj/nettoyer-base.sh --leger) et le bouton
# « Réparer » du hub (maj/reparer.py). Appelé par apres-git.sh à chaque mise à jour et par installer-service.sh,
# en root, dans le LXC. Sans systemd, ne fait rien.
set -euo pipefail
cd "$(dirname "$(readlink -f "$0")")/.."   # passerelle/
DIR="$(pwd)"
command -v systemctl >/dev/null 2>&1 && [ -d /run/systemd/system ] || { echo "  · pas de systemd : ménage et bouton « Réparer » indisponibles"; exit 0; }
chmod +x maj/nettoyer-base.sh maj/reparer.py
mkdir -p data/hub/reparer
chown 1000:1000 data/hub/reparer

cat >/etc/systemd/system/passerelle-menage.service <<UNIT
[Unit]
Description=Passerelle : ménage de la base d'Authentik (vieilles tâches et vieux événements)
[Service]
Type=oneshot
ExecStart=$DIR/maj/nettoyer-base.sh --leger
TimeoutStartSec=30min
UNIT
cat >/etc/systemd/system/passerelle-menage.timer <<UNIT
[Unit]
Description=Passerelle : ménage de la base d'Authentik chaque dimanche à 4 h
[Timer]
OnCalendar=Sun 04:00
Persistent=true
[Install]
WantedBy=timers.target
UNIT
cat >/etc/systemd/system/passerelle-reparer.service <<UNIT
[Unit]
Description=Passerelle : bouton Réparer du hub (regarder le disque, faire le ménage)
[Service]
Type=oneshot
ExecStart=/usr/bin/python3 $DIR/maj/reparer.py
TimeoutStartSec=70min
UNIT
cat >/etc/systemd/system/passerelle-reparer.path <<UNIT
[Unit]
Description=Passerelle : surveille les demandes du bouton Réparer
[Path]
PathExists=$DIR/data/hub/reparer/demande
Unit=passerelle-reparer.service
[Install]
WantedBy=multi-user.target
UNIT
systemctl daemon-reload
systemctl reset-failed passerelle-reparer.path passerelle-reparer.service >/dev/null 2>&1 || true
systemctl enable --now passerelle-menage.timer passerelle-reparer.path >/dev/null 2>&1
touch data/hub/reparer/service
echo "  ✓ ménage du dimanche et bouton « Réparer » actifs"
