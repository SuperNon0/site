#!/usr/bin/env bash
# Installe le service des consoles : un petit conteneur à part, et un compte Proxmox qui ne peut QUE voir les
# conteneurs et ouvrir leur console. La commande complète est donnée par le hub (Outils → Consoles), à coller dans
# Proxmox → le nœud → Shell :
#
#   bash -c "$(curl -fsSL …/passerelle/consoles/proxmox.sh)" consoles --hub https://… --code …
#
# Relancer avec une nouvelle commande réinstalle dans le même conteneur (les clés d'accès sont gardées).
# Pas de « pipefail » : « awk … exit » ferme le tuyau trop tôt et arrêterait tout. Chaque valeur lue est vérifiée après.
set -eu

DEPOT="${DEPOT:-https://github.com/SuperNon0/site.git}"
BRANCHE="main"; HUB=""; CODE=""
ROLE="PasserelleConsoles"; COMPTE="consoles@pve"

jaune() { printf '\033[33m%s\033[0m\n' "$*"; }
rouge() { printf '\033[31m%s\033[0m\n' "$*" >&2; }
etape() { printf '\n\033[1m→ %s\033[0m\n' "$*"; }
demander() {  # demander VAR "question" [défaut]
  local __var="$1" question="$2" defaut="${3:-}" val
  read -r -p "  $question${defaut:+ [$defaut]} : " val </dev/tty
  printf -v "$__var" '%s' "${val:-$defaut}"
}

while [ $# -gt 0 ]; do
  case "$1" in
    --hub) HUB="${2:-}"; shift 2 ;;
    --code) CODE="${2:-}"; shift 2 ;;
    --branche) BRANCHE="${2:-}"; shift 2 ;;
    *) rouge "Option inconnue : $1"; exit 1 ;;
  esac
done
[ "$(id -u)" -eq 0 ] && command -v pct >/dev/null 2>&1 && command -v pveum >/dev/null 2>&1 \
  || { rouge "À lancer en root dans le Shell du nœud Proxmox (pas dans un conteneur)."; exit 1; }
[[ "$HUB" =~ ^https://[A-Za-z0-9.-]+$ ]] && [[ "$CODE" =~ ^[A-Za-z0-9_-]{20,}$ ]] && [[ "$BRANCHE" =~ ^[A-Za-z0-9._/-]+$ ]] \
  || { rouge "Commande incomplète : reprends-la dans le hub (Outils → Consoles)."; exit 1; }

printf '\n\033[1mInstaller les consoles\033[0m\n'
echo "  Entrée = garder la valeur proposée entre crochets."

# ------------------------------------------------------------------ Le conteneur
etape "Le conteneur"
existant="$(pct list | awk 'NR>1 && $NF=="consoles" {print $1; exit}')"
demander CTID "Numéro du conteneur (CT ID)" "${existant:-$(pvesh get /cluster/nextid)}"
[[ "$CTID" =~ ^[0-9]+$ ]] || { rouge "Numéro invalide."; exit 1; }
if pct status "$CTID" >/dev/null 2>&1; then
  [ "$CTID" = "$existant" ] || { rouge "Le CT $CTID existe déjà et n'est pas celui des consoles."; exit 1; }
  jaune "  Le CT $CTID existe déjà : réinstallation dedans, tes clés d'accès sont gardées."
  pct status "$CTID" | grep -q running || pct start "$CTID"
else
  pont="$(ip -o link show | awk -F': ' '$2 ~ /^vmbr[0-9]+$/ {print $2; exit}')"
  demander PONT "Pont réseau" "${pont:-vmbr0}"
  ip_node="$(ip -4 -o addr show dev "$PONT" | awk '{print $4; exit}')"
  proposee=""
  if [ -n "$ip_node" ]; then
    base="${ip_node%/*}"; base="${base%.*}"
    for n in $(seq 60 80); do
      if ! ping -c1 -W1 "$base.$n" >/dev/null 2>&1; then proposee="$base.$n/${ip_node#*/}"; break; fi
    done
  fi
  while :; do
    demander IP "IP fixe libre, avec le masque" "$proposee"
    [[ "$IP" =~ ^[0-9]+(\.[0-9]+){3}/[0-9]+$ ]] || { jaune "  Format attendu : 192.168.0.60/24."; continue; }
    ping -c1 -W1 "${IP%/*}" >/dev/null 2>&1 && { jaune "  Cette adresse est déjà prise."; continue; }
    break
  done
  demander GW "Adresse de ta box" "$(ip route | awk '/^default/ {print $3; exit}')"
  stock="$(pvesm status -content rootdir | awk 'NR>1 && $3=="active" {print $1}')"
  defaut="$(grep -x local-lvm <<<"$stock" || head -n1 <<<"$stock")"
  demander STOCK "Stockage ($(paste -sd' ' <<<"$stock"))" "$defaut"

  etape "Modèle Debian"
  stock_modeles="$(pvesm status -content vztmpl | awk 'NR>1 && $3=="active" {print $1; exit}')"
  pveam update >/dev/null 2>&1 || true
  modele="$(pveam list "$stock_modeles" | awk '{print $1}' | grep -oE 'debian-1[23]-standard_[^ ]+' | sort -V | tail -n1 || true)"
  if [ -z "$modele" ]; then
    modele="$(pveam available --section system | awk '{print $2}' | grep -E '^debian-1[23]-standard' | sort -V | tail -n1 || true)"
    [ -n "$modele" ] || { rouge "Aucun modèle Debian trouvé."; exit 1; }
    pveam download "$stock_modeles" "$modele" >/dev/null
  fi
  echo "  $modele"

  etape "Création du CT $CTID"
  mdp_ct="$(openssl rand -hex 12)"
  pct create "$CTID" "$stock_modeles:vztmpl/$modele" --hostname consoles --cores 1 --memory 512 --swap 256 \
    --rootfs "$STOCK:4" --net0 "name=eth0,bridge=$PONT,ip=$IP,gw=$GW" --unprivileged 1 --onboot 1 \
    --ostype debian --password "$mdp_ct" --start 1 >/dev/null
fi
for _ in $(seq 1 30); do pct exec "$CTID" -- getent hosts github.com >/dev/null 2>&1 && break; sleep 2; done
pct exec "$CTID" -- getent hosts github.com >/dev/null 2>&1 || { rouge "Le conteneur n'accède pas à Internet (IP, box, pont)."; exit 1; }
ip_ct="$(pct exec "$CTID" -- hostname -I | awk '{print $1}')"

[ -n "$ip_ct" ] || { rouge "Adresse du conteneur introuvable."; exit 1; }

# ------------------------------------------------------------------ Qui peut lui parler
etape "La Passerelle"
ct_passerelle="$(pct list | awk 'NR>1 && $NF=="passerelle" {print $1; exit}')"
ip_passerelle=""
[ -n "$ct_passerelle" ] && ip_passerelle="$(pct exec "$ct_passerelle" -- hostname -I 2>/dev/null | awk '{print $1}' || true)"
while :; do
  demander IP_PASSERELLE "IP du conteneur de la Passerelle (elle seule pourra joindre les consoles)" "$ip_passerelle"
  [[ "$IP_PASSERELLE" =~ ^[0-9]+(\.[0-9]+){3}$ ]] && break
  jaune "  Format attendu : 192.168.0.40."
done

# ------------------------------------------------------------------ Le compte Proxmox, limité
etape "Compte Proxmox limité ($COMPTE)"
if pveum role list --output-format json | grep -q "\"$ROLE\""; then
  pveum role modify "$ROLE" --privs "VM.Audit VM.Console"
else
  pveum role add "$ROLE" --privs "VM.Audit VM.Console"
fi
mdp_pve="$(openssl rand -hex 24)"
# Recréé à chaque installation : nouveau mot de passe, l'ancien ne vaut plus rien.
pveum user delete "$COMPTE" >/dev/null 2>&1 || true
pveum user add "$COMPTE" --password "$mdp_pve" --comment "Service des consoles (voir et ouvrir, rien d'autre)"
pveum acl modify /vms --users "$COMPTE" --roles "$ROLE"
empreinte="$(openssl s_client -connect 127.0.0.1:8006 </dev/null 2>/dev/null | openssl x509 -noout -fingerprint -sha256 | cut -d= -f2)"
[ -n "$empreinte" ] || { rouge "Certificat de Proxmox illisible (port 8006)."; exit 1; }
ip_pve="$(ip -4 route get "$ip_ct" | grep -oE 'src [0-9.]+' | awk '{print $2}')"
[ -n "$ip_pve" ] || { rouge "Adresse du nœud introuvable depuis le conteneur ($ip_ct)."; exit 1; }
echo "  Il voit les conteneurs et ouvre leur console. Rien d'autre, et pas la console de Proxmox."

# ------------------------------------------------------------------ Installation dans le conteneur
etape "Installation"
tmp="$(mktemp)"; trap 'rm -f "$tmp"' EXIT
chmod 600 "$tmp"
printf '{"hub":"%s","code":"%s","ip":"%s","pve_adresse":"https://%s:8006","pve_empreinte":"%s","pve_utilisateur":"%s","pve_mot_de_passe":"%s","passerelle_ip":"%s"}\n' \
  "$HUB" "$CODE" "$ip_ct" "$ip_pve" "$empreinte" "$COMPTE" "$mdp_pve" "$IP_PASSERELLE" >"$tmp"
pct push "$CTID" "$tmp" /root/consoles-installation.json --perms 600
pct exec "$CTID" -- bash -c "export DEBIAN_FRONTEND=noninteractive; apt-get update -qq && apt-get install -y -qq git ca-certificates python3-venv >/dev/null
  if [ -d /opt/site/.git ]; then git -C /opt/site fetch -q --depth 1 origin '$BRANCHE' && git -C /opt/site checkout -q -B '$BRANCHE' FETCH_HEAD
  else git clone -q --depth 1 --branch '$BRANCHE' '$DEPOT' /opt/site; fi
  /opt/site/passerelle/consoles/installer.sh /root/consoles-installation.json"

[ -n "${mdp_ct:-}" ] && printf '\n  Mot de passe root du CT %s : %s   (note-le, il ne sera plus affiché)\n' "$CTID" "$mdp_ct"
exit 0
