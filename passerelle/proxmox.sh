#!/usr/bin/env bash
# Crée le LXC « passerelle » sur un node Proxmox, puis lance l'installation dedans.
# À lancer dans le shell du node (Proxmox → le node → Shell), en root :
#
#   bash -c "$(curl -fsSL https://raw.githubusercontent.com/SuperNon0/site/main/passerelle/proxmox.sh)"
#
# Le script pose quelques questions (Entrée = valeur proposée entre crochets), crée le conteneur
# (Debian, non privilégié, nesting + keyctl, démarrage au boot), récupère le code, puis lance
# ./installer.sh qui pose à son tour les questions de la passerelle.
set -euo pipefail

DEPOT="${DEPOT:-https://github.com/SuperNon0/site.git}"
BRANCHE="${BRANCHE:-main}"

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

printf '\n\033[1mCréer le LXC de la passerelle super-nono.cc\033[0m\n'
echo "  Entrée = garder la valeur proposée entre crochets."

# ------------------------------------------------------------------ Questions
etape "Le conteneur"
demander CTID "Numéro du conteneur (CT ID)" "$(pvesh get /cluster/nextid 2>/dev/null || echo 140)"
if pct status "$CTID" >/dev/null 2>&1; then rouge "Le CT $CTID existe déjà. Choisis un autre numéro."; exit 1; fi
demander NOM "Nom" "passerelle"
demander COEURS "Cœurs" "2"
demander RAM "Mémoire (Mo)" "4096"
demander DISQUE "Disque (Go)" "16"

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
echo "  Mets une IP fixe libre : elle servira au pare-feu de tes sites (seule cette IP entrera)."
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
reseau="name=eth0,bridge=$PONT,ip=$IP"; [ -n "$GW" ] && reseau="$reseau,gw=$GW"
pct create "$CTID" "$stock_modeles:vztmpl/$MODELE" \
  --hostname "$NOM" --cores "$COEURS" --memory "$RAM" --swap 512 \
  --rootfs "$STOCK:$DISQUE" --net0 "$reseau" \
  --features nesting=1,keyctl=1 --unprivileged 1 --onboot 1 \
  --ostype debian --password "$MDP" --start 1 >/dev/null
vert "  ✓ CT $CTID créé et démarré"

echo "  Attente du réseau…"
for _ in $(seq 1 60); do
  pct exec "$CTID" -- getent hosts github.com >/dev/null 2>&1 && break
  sleep 2
done
pct exec "$CTID" -- getent hosts github.com >/dev/null 2>&1 || { rouge "Le conteneur n'accède pas à Internet. Vérifie l'IP, la passerelle et le pont, puis relance (pct destroy $CTID d'abord)."; exit 1; }
vert "  ✓ Réseau OK"

# ------------------------------------------------------------------ Code
etape "Récupération du code"
pct exec "$CTID" -- bash -c "export DEBIAN_FRONTEND=noninteractive; apt-get update -qq && apt-get install -y -qq git curl ca-certificates openssl python3 >/dev/null"
pct exec "$CTID" -- bash -c "[ -d /opt/site/.git ] || git clone -q --branch '$BRANCHE' '$DEPOT' /opt/site"
vert "  ✓ Code dans /opt/site"

# ------------------------------------------------------------------ Installation
etape "Installation de la passerelle (dans le CT $CTID)"
if ! pct exec "$CTID" -- bash -c '[ -t 0 ]' </dev/tty 2>/dev/null; then
  jaune "  Ce terminal ne permet pas de répondre aux questions à travers « pct exec »."
  echo "  Le conteneur est prêt. Termine l'installation avec :"
  echo "    pct enter $CTID"
  echo "    cd /opt/site/passerelle && ./installer.sh"
  [ "$MDP_INVENTE" = 1 ] && echo "  (mot de passe root du conteneur : $MDP)"
  exit 0
fi
echo "  Les questions de la passerelle arrivent : domaine, jeton du tunnel, Google, Brevo, BotPanel."
pct exec "$CTID" -- bash -c "cd /opt/site/passerelle && ./installer.sh" </dev/tty || {
  rouge "L'installation s'est arrêtée. Le conteneur est créé : reprends avec"
  echo "    pct enter $CTID"
  echo "    cd /opt/site/passerelle && ./installer.sh"
  exit 1
}

# ------------------------------------------------------------------ Résumé
ip_vue="$(pct exec "$CTID" -- hostname -I 2>/dev/null | awk '{print $1}')"
printf '\n\033[1mC\x27est fait.\033[0m\n'
echo "  Conteneur      : CT $CTID ($NOM), IP ${ip_vue:-${IP%/*}}"
if [ "$MDP_INVENTE" = 1 ]; then
  echo "  Mot de passe root du conteneur : $MDP   (note-le, il ne sera plus affiché)"
fi
echo "  Console        : pct enter $CTID"
echo "  Mise à jour    : pct exec $CTID -- /opt/site/passerelle/mettre-a-jour.sh"
echo "  Garde l'IP ${ip_vue:-${IP%/*}} : c'est elle que tes sites laisseront entrer dans leur pare-feu."
