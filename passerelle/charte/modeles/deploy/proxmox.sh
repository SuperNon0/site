#!/usr/bin/env bash
# MODÈLE de la charte (point A13) : crée le LXC d'un site sur le node Proxmox, installe le
# site dedans et pose le pare-feu (seule la passerelle entre). À copier dans chaque site en
# deploy/proxmox.sh, en changeant seulement DEPOT, NOM et PORT ci-dessous.
# À lancer dans le shell du node (Proxmox → le node → Shell), en root :
#
#   bash -c "$(curl -fsSL https://raw.githubusercontent.com/SuperNon0/<depot>/main/deploy/proxmox.sh)"
#
set -euo pipefail

DEPOT="${DEPOT:-https://github.com/SuperNon0/MON-SITE.git}"   # ← à changer
BRANCHE="${BRANCHE:-main}"
NOM_DEFAUT="${NOM_DEFAUT:-mon-site}"                            # ← à changer
PORT="${PORT:-8000}"                                            # ← le port du site
DOSSIER=/opt/site

vert() { printf '\033[32m%s\033[0m\n' "$*"; }
jaune() { printf '\033[33m%s\033[0m\n' "$*"; }
rouge() { printf '\033[31m%s\033[0m\n' "$*" >&2; }
etape() { printf '\n\033[1m→ %s\033[0m\n' "$*"; }
demander() {  # demander VAR "question" [défaut]
  local __var="$1" question="$2" defaut="${3:-}" val
  read -r -p "  $question${defaut:+ [$defaut]} : " val </dev/tty
  printf -v "$__var" '%s' "${val:-$defaut}"
}

[ "$(id -u)" -eq 0 ] || { rouge "Lance ce script en root, dans le shell du node Proxmox."; exit 1; }
command -v pct >/dev/null 2>&1 || { rouge "« pct » introuvable : ce script se lance sur le node Proxmox, pas dans un conteneur."; exit 1; }
[ -t 0 ] || [ -r /dev/tty ] || { rouge "Lance-le depuis un terminal (Shell du node)."; exit 1; }

printf '\n\033[1mCréer le LXC du site %s\033[0m\n' "$NOM_DEFAUT"
echo "  Entrée = garder la valeur proposée entre crochets."

etape "Le conteneur"
demander CTID "Numéro du conteneur (CT ID)" "$(pvesh get /cluster/nextid 2>/dev/null || echo 150)"
if pct status "$CTID" >/dev/null 2>&1; then rouge "Le CT $CTID existe déjà. Choisis un autre numéro."; exit 1; fi
demander NOM "Nom" "$NOM_DEFAUT"
demander COEURS "Cœurs" "1"
demander RAM "Mémoire (Mo)" "1024"
demander DISQUE "Disque (Go)" "8"
stockages_ct="$(pvesm status -content rootdir 2>/dev/null | awk 'NR>1 && $3=="active" {print $1}' | paste -sd' ' - || true)"
defaut_ct="local-lvm"; [[ " $stockages_ct " == *" local-lvm "* ]] || defaut_ct="${stockages_ct%% *}"
demander STOCK "Stockage du disque (${stockages_ct:-aucun trouvé})" "$defaut_ct"

etape "Le réseau"
pont_defaut="$(ip -o link show 2>/dev/null | awk -F': ' '$2 ~ /^vmbr/ {print $2; exit}' || true)"
demander PONT "Pont réseau" "${pont_defaut:-vmbr0}"
passerelle_defaut="$(ip route 2>/dev/null | awk '/^default/ {print $3; exit}' || true)"
ip_node="$(ip -4 -o addr show dev "$PONT" 2>/dev/null | awk '{print $4; exit}' || true)"   # ex. 192.168.0.12/24
en_entier() { local IFS=.; set -- $1; echo $(( ($1<<24) + ($2<<16) + ($3<<8) + $4 )); }
meme_reseau() {  # meme_reseau 192.168.0.40/24 192.168.0.1
  local ip="${1%/*}" masque="${1#*/}" m
  m=$(( (0xFFFFFFFF << (32 - masque)) & 0xFFFFFFFF ))
  [ $(( $(en_entier "$ip") & m )) -eq $(( $(en_entier "$2") & m )) ]
}
ip_libre() { ! ping -c1 -W1 "$1" >/dev/null 2>&1; }
ip_proposee=""
if [ -n "$ip_node" ]; then
  base="${ip_node%/*}"; base="${base%.*}"; masque_node="${ip_node#*/}"
  for n in 40 41 42 43 44 45 46 47 48 49 50; do
    if ip_libre "$base.$n"; then ip_proposee="$base.$n/$masque_node"; break; fi
  done
  echo "  Ton node est en ${ip_node} : le conteneur doit être dans le même réseau."
fi
echo "  Mets une IP fixe libre : le hub joindra le site à cette adresse."
while :; do
  demander IP "IP du LXC avec le masque (ou « dhcp »)" "$ip_proposee"
  if [ "$IP" = dhcp ]; then break; fi
  if ! [[ "$IP" =~ ^[0-9]+\.[0-9]+\.[0-9]+\.[0-9]+/[0-9]+$ ]]; then
    jaune "  Format attendu : ${ip_proposee:-192.168.0.40/24} (avec le /24), ou dhcp."; continue
  fi
  if [ -n "$ip_node" ] && ! meme_reseau "$IP" "${ip_node%/*}"; then
    jaune "  $IP n'est pas dans le réseau de ton node ($ip_node). Choisis une IP comme ${ip_proposee:-celle du node}."; continue
  fi
  if ! ip_libre "${IP%/*}"; then
    jaune "  ${IP%/*} répond déjà : elle est prise par une autre machine. Choisis-en une autre."; continue
  fi
  break
done
GW=""
if [ "$IP" != dhcp ]; then
  while :; do
    demander GW "Passerelle réseau (l'IP de ta box)" "$passerelle_defaut"
    [ -n "$GW" ] && meme_reseau "$IP" "$GW" && break
    jaune "  La passerelle doit être dans le même réseau que $IP (souvent ${IP%.*}.1)."; GW=""
  done
fi

etape "Pare-feu : qui peut joindre le site"
echo "  Seule la passerelle (et BotPanel s'il appelle le site) atteint le port $PORT."
demander IP_PASSERELLE "IP du LXC de la passerelle" "192.168.0.115"
demander IP_BOTPANEL "IP de BotPanel (vide = aucune)" ""

etape "Mot de passe root du conteneur"
read -r -s -p "  Mot de passe (Entrée = en inventer un) : " MDP </dev/tty; echo
MDP_INVENTE=0
if [ -z "$MDP" ]; then MDP="$(openssl rand -base64 18 | tr -d '/+=' | cut -c1-16)"; MDP_INVENTE=1; fi

# ------------------------------------------------------------------ Modèle Debian
etape "Modèle Debian"
stock_modeles="$(pvesm status -content vztmpl 2>/dev/null | awk 'NR>1 && $3=="active" {print $1; exit}' || true)"
stock_modeles="${stock_modeles:-local}"
pveam update >/dev/null 2>&1 || jaune "  (liste des modèles pas mise à jour, on continue)"
MODELE="$(pveam list "$stock_modeles" 2>/dev/null | awk '{print $1}' | grep -oE 'debian-1[32]-standard_[^ ]+' | sort -V | tail -n1 || true)"
if [ -z "$MODELE" ]; then
  MODELE="$(pveam available --section system 2>/dev/null | awk '{print $2}' | grep -E '^debian-13-standard' | sort -V | tail -n1 || true)"
  [ -n "$MODELE" ] || MODELE="$(pveam available --section system 2>/dev/null | awk '{print $2}' | grep -E '^debian-12-standard' | sort -V | tail -n1 || true)"
  [ -n "$MODELE" ] || { rouge "Aucun modèle Debian trouvé (pveam available)."; exit 1; }
  echo "  Téléchargement de $MODELE…"
  pveam download "$stock_modeles" "$MODELE" >/dev/null
fi
vert "  ✓ $MODELE"

# ------------------------------------------------------------------ Création
etape "Création du CT $CTID"
reseau="name=eth0,bridge=$PONT,ip=$IP,firewall=1"; [ -n "$GW" ] && reseau="$reseau,gw=$GW"
pct create "$CTID" "$stock_modeles:vztmpl/$MODELE" \
  --hostname "$NOM" --cores "$COEURS" --memory "$RAM" --swap 512 \
  --rootfs "$STOCK:$DISQUE" --net0 "$reseau" \
  --features nesting=1 --unprivileged 1 --onboot 1 \
  --ostype debian --password "$MDP" --start 1 >/dev/null
vert "  ✓ CT $CTID créé et démarré"

# Pare-feu Proxmox du conteneur : tout est refusé, sauf la passerelle (et BotPanel) sur le port.
mkdir -p /etc/pve/firewall
{
  echo "[OPTIONS]"; echo "enable: 1"; echo "policy_in: DROP"; echo
  echo "[RULES]"
  echo "IN ACCEPT -source $IP_PASSERELLE -p tcp -dport $PORT # passerelle"
  [ -n "$IP_BOTPANEL" ] && echo "IN ACCEPT -source $IP_BOTPANEL -p tcp -dport $PORT # BotPanel"
  echo "IN ACCEPT -p icmp # ping"
} > "/etc/pve/firewall/$CTID.fw"
vert "  ✓ Pare-feu posé (le pare-feu du datacenter doit être activé : Datacenter → Pare-feu → Options)"

echo "  Attente du réseau…"
for _ in $(seq 1 60); do
  pct exec "$CTID" -- getent hosts github.com >/dev/null 2>&1 && break
  sleep 2
done
pct exec "$CTID" -- getent hosts github.com >/dev/null 2>&1 || { rouge "Le conteneur n'accède pas à Internet. Vérifie l'IP, la passerelle et le pont, puis relance (pct destroy $CTID d'abord)."; exit 1; }

etape "Récupération du code et installation"
pct exec "$CTID" -- bash -c "export DEBIAN_FRONTEND=noninteractive; apt-get update -qq && apt-get install -y -qq git curl ca-certificates python3 >/dev/null"
pct exec "$CTID" -- bash -c "[ -d $DOSSIER/.git ] || git clone -q --branch '$BRANCHE' '$DEPOT' $DOSSIER"
pct exec "$CTID" -- bash -c "cd $DOSSIER && sed -i 's/^PORT=.*/PORT=$PORT/' .env.example && ./deploy/installer.sh"
vert "  ✓ Site installé dans $DOSSIER"

ip_vue="$(pct exec "$CTID" -- hostname -I 2>/dev/null | awk '{print $1}')"
printf '\n\033[1mC\x27est fait.\033[0m\n'
echo "  Conteneur : CT $CTID ($NOM), IP ${ip_vue:-${IP%/*}}, port $PORT"
[ "$MDP_INVENTE" = 1 ] && echo "  Mot de passe root du conteneur : $MDP   (note-le, il ne sera plus affiché)"
echo "  Il reste à faire dans le hub : Sites → Ajouter (sous-domaine, ${ip_vue:-${IP%/*}}:$PORT),"
echo "  puis coller PASSERELLE_CLE (hub → Brancher un projet) dans $DOSSIER/.env et : pct exec $CTID -- systemctl restart \$(sed -n 's/^NOM_SERVICE=//p' $DOSSIER/.env)"
