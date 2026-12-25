#!/bin/bash
# Sur le nœud Proxmox (/usr/local/sbin/consoles-acces, copié par proxmox.sh). La clé SSH du conteneur « consoles » ne
# peut lancer QUE ce script : voir les conteneurs, et entrer dans l'un d'eux. Jamais une commande libre, ni Proxmox.
set -eu
export PATH=/usr/sbin:/usr/bin:/sbin:/bin
demande="${SSH_ORIGINAL_COMMAND:-}"

if [ "$demande" = "liste" ]; then
  # « 115 running passerelle » ; les modèles ne s'ouvrent pas.
  pct list | awk 'NR > 1 { print $1, $2, $NF }' | while read -r id etat nom; do
    grep -q '^template: 1' "/etc/pve/lxc/$id.conf" 2>/dev/null || echo "$id $etat $nom"
  done
elif [[ "$demande" =~ ^entrer\ ([1-9][0-9]{2,8})$ ]]; then
  logger -t consoles "Entrée dans le conteneur ${BASH_REMATCH[1]}" || true
  exec pct enter "${BASH_REMATCH[1]}"
else
  echo "Refusé." >&2
  exit 1
fi
