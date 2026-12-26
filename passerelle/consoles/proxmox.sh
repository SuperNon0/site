#!/usr/bin/env bash
# Installe le service des consoles : un petit conteneur à part, avec une clé SSH qui ne peut QUE voir les conteneurs
# et entrer dedans (acces-proxmox.sh). La commande complète est donnée par le hub (Outils → Consoles), à coller dans
# Proxmox → le nœud → Shell :
#
#   bash -c "$(curl -fsSL …/passerelle/consoles/proxmox.sh)" consoles --hub https://… --code …
#
# Relancer avec une nouvelle commande réinstalle dans le même conteneur (les clés d'accès sont gardées).
# Pas de « pipefail » : « awk … exit » ferme le tuyau trop tôt et arrêterait tout. Chaque valeur lue est vérifiée après.
set -eu

DEPOT="${DEPOT:-https://github.com/SuperNon0/site.git}"
BRANCHE="main"; HUB=""; CODE=""
ACCES=/usr/local/sbin/consoles-acces
CLES=/root/.ssh/authorized_keys          # chez Proxmox, un lien vers /etc/pve/priv : on écrit dedans, sans le remplacer
MARQUE="consoles-passerelle"             # la fin de notre ligne, pour la retrouver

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
[ "$(id -u)" -eq 0 ] && command -v pct >/dev/null 2>&1 && command -v sshd >/dev/null 2>&1 \
  || { rouge "À lancer en root dans le Shell du nœud Proxmox (pas dans un conteneur)."; exit 1; }
[[ "$HUB" =~ ^https://[A-Za-z0-9.-]+$ ]] && [[ "$CODE" =~ ^[A-Za-z0-9_-]{20,}$ ]] && [[ "$BRANCHE" =~ ^[A-Za-z0-9._/-]+$ ]] \
  || { rouge "Commande incomplète : reprends-la dans le hub (Outils → Consoles)."; exit 1; }

reglages_ssh="$(sshd -T 2>/dev/null)" || { rouge "Réglages SSH de Proxmox illisibles (sshd -T)."; exit 1; }
port_ssh="$(awk '$1=="port" {print $2; exit}' <<<"$reglages_ssh")"
if grep -qi '^permitrootlogin no$' <<<"$reglages_ssh"; then
  rouge "Proxmox refuse toute connexion SSH en root. Dans /etc/ssh/sshd_config, mets : PermitRootLogin forced-commands-only"
  exit 1
fi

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
  if ! pct config "$CTID" | grep -q '^features:.*nesting=1'; then      # sans elle, Debian 13 bloque des services
    pct set "$CTID" --features nesting=1
    if pct status "$CTID" | grep -q running; then pct shutdown "$CTID" --forceStop 1 --timeout 30; fi
  fi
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
    --rootfs "$STOCK:4" --net0 "name=eth0,bridge=$PONT,ip=$IP,gw=$GW" --unprivileged 1 --features nesting=1 \
    --onboot 1 --ostype debian --password "$mdp_ct" --start 1 >/dev/null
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

# ------------------------------------------------------------------ Le code, dans le conteneur
etape "Téléchargement"
pct exec "$CTID" -- bash -c "set -e; export DEBIAN_FRONTEND=noninteractive
  apt-get update -qq; apt-get install -y -qq git ca-certificates python3-venv openssh-client >/dev/null
  if [ -d /opt/site/.git ]; then git -C /opt/site fetch -q --depth 1 origin '$BRANCHE'; git -C /opt/site checkout -q -B '$BRANCHE' FETCH_HEAD
  else git clone -q --depth 1 --branch '$BRANCHE' '$DEPOT' /opt/site; fi"

# ------------------------------------------------------------------ L'accès à Proxmox, limité
etape "Accès aux machines"
ip_pve="$(ip -4 route get "$ip_ct" | grep -oE 'src [0-9.]+' | awk '{print $2}')"
[ -n "$ip_pve" ] || { rouge "Adresse du nœud introuvable depuis le conteneur ($ip_ct)."; exit 1; }
cle_hote="$(awk '{print $1, $2; exit}' /etc/ssh/ssh_host_ed25519_key.pub)"
[[ "$cle_hote" =~ ^ssh-ed25519\ [A-Za-z0-9+/=]+$ ]] || { rouge "Clé SSH de Proxmox illisible."; exit 1; }

# La clé privée naît dans le conteneur et n'en sort pas. Une nouvelle à chaque installation : l'ancienne ne vaut plus rien.
cle="$(pct exec "$CTID" -- /opt/site/passerelle/consoles/installer.sh --cle)"
[[ "$cle" =~ ^ssh-ed25519\ [A-Za-z0-9+/=]+$ ]] || { rouge "La clé du conteneur n'a pas pu être créée."; exit 1; }
tmp="$(mktemp)"; trap 'rm -f "$tmp"' EXIT
chmod 600 "$tmp"
pct pull "$CTID" /opt/site/passerelle/consoles/acces-proxmox.sh "$tmp"
bash -n "$tmp" && install -m 755 -o root -g root "$tmp" "$ACCES"
mkdir -p -m 700 /root/.ssh
autres=""
[ -e "$CLES" ] && autres="$(grep -v " $MARQUE\$" "$CLES" || true)"
printf '%s%s\n' "${autres:+$autres$'\n'}" "restrict,pty,from=\"$ip_ct\",command=\"$ACCES\" $cle $MARQUE" >"$CLES"

# Essai pour de vrai, avant d'utiliser le code du hub : la clé donne la liste, et rien d'autre.
essai() {
  pct exec "$CTID" -- /opt/site/passerelle/consoles/installer.sh --essai "$ip_pve" "$port_ssh" "$cle_hote" "$1"
}
essai liste | grep -q "^$CTID " || { rouge "Le conteneur n'arrive pas à joindre Proxmox en SSH ($ip_pve, port $port_ssh)."; exit 1; }
if essai id >/dev/null 2>&1; then
  printf '%s\n' "$autres" >"$CLES"
  rouge "Proxmox accepte n'importe quelle commande avec cette clé : je l'ai retirée, rien n'est installé."
  exit 1
fi
echo "  La page peut voir tes conteneurs et entrer dedans. Pas de Shell de Proxmox, pas de machines virtuelles."

# ------------------------------------------------------------------ Installation dans le conteneur
etape "Installation"
printf '{"hub":"%s","code":"%s","ip":"%s","ssh_adresse":"%s","ssh_port":%s,"ssh_cle_hote":"%s","passerelle_ip":"%s"}\n' \
  "$HUB" "$CODE" "$ip_ct" "$ip_pve" "$port_ssh" "$cle_hote" "$IP_PASSERELLE" >"$tmp"
pct push "$CTID" "$tmp" /root/consoles-installation.json --perms 600
pct exec "$CTID" -- /opt/site/passerelle/consoles/installer.sh /root/consoles-installation.json

[ -n "${mdp_ct:-}" ] && printf '\n  Mot de passe root du CT %s : %s   (note-le, il ne sera plus affiché)\n' "$CTID" "$mdp_ct"
exit 0
