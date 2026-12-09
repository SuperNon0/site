#!/usr/bin/env bash
# Crée le petit LXC du site d'essai (1 cœur, 512 Mo) et y installe le site d'essai, en Python (port 8100,
# adresse essai.) ET en Node (port 8101, adresse essai-node.) : les deux kits essayés côte à côte.
# À lancer dans le shell du node Proxmox (Proxmox → le node → Shell), en root :
#
#   bash -c "$(curl -fsSL https://raw.githubusercontent.com/SuperNon0/site/main/passerelle/site-essai/creer-lxc.sh)"
#
# Si l'installation s'arrête en route, relance avec REPRENDRE=<numéro du CT> devant : le CT est gardé.
#
# Pour essayer la branche du panel avant sa fusion, mets BRANCHE devant (deux fois : l'adresse et la variable) :
#   BRANCHE=claude/project-thread-8luml2 bash -c "$(curl -fsSL https://raw.githubusercontent.com/SuperNon0/site/claude/project-thread-8luml2/passerelle/site-essai/creer-lxc.sh)"
#
# Ensuite, dans la Passerelle : ajoute les sites « Essai » (sous-domaine essai, IP:8100) et « Essai Node »
# (essai-node, IP:8101), réservés aux admins, puis pour chacun fiche → Clé → « Brancher l'agent » (pour Essai
# Node : « Deuxième site dans ce LXC » = essai-node), et colle les commandes dans la console du conteneur.
set -euo pipefail

DEPOT="${DEPOT:-https://github.com/SuperNon0/site.git}"
BRANCHE="${BRANCHE:-main}"
PORT=8100
PORT_NODE=8101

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
command -v pct >/dev/null 2>&1 || { rouge "« pct » introuvable : ce script se lance sur le node Proxmox."; exit 1; }

printf '\n\033[1mCréer le LXC du site d\x27essai\033[0m (branche %s)\n' "$BRANCHE"
echo "  Entrée = garder la valeur proposée entre crochets."

if [ -n "${REPRENDRE:-}" ]; then
  # Reprise dans un CT déjà créé par ce script (si l'installation s'était arrêtée en route).
  CTID="$REPRENDRE"
  pct status "$CTID" >/dev/null 2>&1 || { rouge "Le CT $CTID n'existe pas."; exit 1; }
  NOM="$(pct config "$CTID" | awk -F': ' '$1=="hostname" {print $2}')"
  IP="$(pct config "$CTID" | grep -oE 'ip=[0-9.]+/[0-9]+' | head -n1 | cut -d= -f2)"
  MDP="(celui de la première fois)"
  pct start "$CTID" >/dev/null 2>&1 || true
  for _ in $(seq 1 60); do pct exec "$CTID" -- getent hosts github.com >/dev/null 2>&1 && break; sleep 2; done
  vert "  ✓ Reprise dans le CT $CTID ($NOM, ${IP%/*})"
else
  etape "Le conteneur"
  demander CTID "Numéro du conteneur (CT ID)" "$(pvesh get /cluster/nextid 2>/dev/null || echo 150)"
  if pct status "$CTID" >/dev/null 2>&1; then rouge "Le CT $CTID existe déjà. Choisis un autre numéro."; exit 1; fi
  demander NOM "Nom" "essai"
  stockages_ct="$(pvesm status -content rootdir 2>/dev/null | awk 'NR>1 && $3=="active" {print $1}' | paste -sd' ' - || true)"
  defaut_ct="local-lvm"; [[ " $stockages_ct " == *" local-lvm "* ]] || defaut_ct="${stockages_ct%% *}"
  demander STOCK "Stockage du disque (${stockages_ct:-aucun trouvé})" "$defaut_ct"

  etape "Le réseau"
  pont_defaut="$(ip -o link show 2>/dev/null | awk -F': ' '$2 ~ /^vmbr/ {print $2; exit}' || true)"
  demander PONT "Pont réseau" "${pont_defaut:-vmbr0}"
  ip_node="$(ip -4 -o addr show dev "$PONT" 2>/dev/null | awk '{print $4; exit}' || true)"
  ip_proposee=""
  if [ -n "$ip_node" ]; then
    base="${ip_node%/*}"; base="${base%.*}"
    for n in 60 61 62 63 64 65 66 67 68 69; do
      if ! ping -c1 -W1 "$base.$n" >/dev/null 2>&1; then ip_proposee="$base.$n/${ip_node#*/}"; break; fi
    done
  fi
  echo "  Une IP fixe libre : c'est elle que la Passerelle appellera (IP:$PORT)."
  while :; do
    demander IP "IP du LXC avec le masque" "$ip_proposee"
    [[ "$IP" =~ ^[0-9]+\.[0-9]+\.[0-9]+\.[0-9]+/[0-9]+$ ]] && break
    jaune "  Format attendu : ${ip_proposee:-192.168.0.60/24} (avec le /24)."
  done
  demander GW "Passerelle réseau (l'IP de ta box)" "$(ip route 2>/dev/null | awk '/^default/ {print $3; exit}' || true)"
  MDP="$(openssl rand -base64 18 | tr -d '/+=' | cut -c1-16)"

  etape "Modèle Debian"
  stock_modeles="$(pvesm status -content vztmpl 2>/dev/null | awk 'NR>1 && $3=="active" {print $1; exit}' || true)"
  stock_modeles="${stock_modeles:-local}"
  pveam update >/dev/null 2>&1 || true
  MODELE="$(pveam list "$stock_modeles" 2>/dev/null | awk '{print $1}' | grep -oE 'debian-1[32]-standard_[^ ]+' | sort -V | tail -n1 || true)"
  if [ -z "$MODELE" ]; then
    MODELE="$(pveam available --section system 2>/dev/null | awk '{print $2}' | grep -E '^debian-1[32]-standard' | sort -V | tail -n1 || true)"
    [ -n "$MODELE" ] || { rouge "Aucun modèle Debian trouvé."; exit 1; }
    pveam download "$stock_modeles" "$MODELE" >/dev/null
  fi
  vert "  ✓ $MODELE"

  etape "Création du CT $CTID (1 cœur, 512 Mo, 4 Go)"
  pct create "$CTID" "$stock_modeles:vztmpl/$MODELE" \
    --hostname "$NOM" --cores 1 --memory 512 --swap 256 \
    --rootfs "$STOCK:4" --net0 "name=eth0,bridge=$PONT,ip=$IP,gw=$GW" \
    --unprivileged 1 --features nesting=1 --onboot 1 --ostype debian --password "$MDP" --start 1 >/dev/null
  for _ in $(seq 1 60); do pct exec "$CTID" -- getent hosts github.com >/dev/null 2>&1 && break; sleep 2; done
  pct exec "$CTID" -- getent hosts github.com >/dev/null 2>&1 || { rouge "Pas d'Internet dans le conteneur (IP, passerelle, pont ?)."; exit 1; }
  vert "  ✓ CT $CTID créé, réseau OK"
fi

etape "Installation du site d'essai"
pct exec "$CTID" -- bash -s -- "$DEPOT" "$BRANCHE" "$PORT" "$PORT_NODE" <<'DANS_LE_CT'
set -euo pipefail
DEPOT="$1"; BRANCHE="$2"; PORT="$3"; PORT_NODE="$4"
export DEBIAN_FRONTEND=noninteractive LC_ALL=C.UTF-8 LANG=C.UTF-8
export PATH="/usr/local/bin:/usr/local/sbin:/usr/sbin:/usr/bin:/sbin:/bin"
apt-get update -qq && apt-get install -y -qq git curl ca-certificates python3 python3-venv >/dev/null
id essai >/dev/null 2>&1 || useradd --system --create-home --shell /usr/sbin/nologin essai
[ -d /opt/site/.git ] || git clone -q --branch "$BRANCHE" "$DEPOT" /opt/site
chown -R essai:essai /opt/site
install -d -o essai -g essai -m 0750 /var/lib/essai
SITE=/opt/site/passerelle/site-essai/python
runuser -u essai -- python3 -m venv "$SITE/.venv"
runuser -u essai -- "$SITE/.venv/bin/pip" install --quiet -r "$SITE/requirements.txt"
cat > /etc/systemd/system/essai.service <<UNITE
[Unit]
Description=Site d'essai de la Passerelle (Python)
After=network-online.target

[Service]
User=essai
WorkingDirectory=$SITE
Environment=ESSAI_DONNEES=/var/lib/essai
Environment=PASSERELLE_SITE_JSON=/var/lib/passerelle-agent/site.json
ExecStart=$SITE/.venv/bin/gunicorn --workers 2 --threads 4 --bind 0.0.0.0:$PORT app:app
Restart=always

[Install]
WantedBy=multi-user.target
UNITE
systemctl daemon-reload
systemctl enable --now --quiet essai
for _ in $(seq 1 20); do curl -fsS "http://127.0.0.1:$PORT/sante" >/dev/null 2>&1 && break; sleep 1; done
curl -fsS "http://127.0.0.1:$PORT/sante" >/dev/null

# --- La version Node (kit Node) : Node 22 officiel, empreinte vérifiée sur nodejs.org
ARCH="$(dpkg --print-architecture)"; [ "$ARCH" = amd64 ] && ARCH=x64
cd /tmp
curl -fsSLO https://nodejs.org/dist/latest-v22.x/SHASUMS256.txt
TAR="$(grep -oE "node-v22\.[0-9.]+-linux-$ARCH\.tar\.xz" SHASUMS256.txt | head -n1)"
curl -fsSLO "https://nodejs.org/dist/latest-v22.x/$TAR"
grep " $TAR\$" SHASUMS256.txt | sha256sum -c --quiet -
tar -xJf "$TAR" -C /usr/local --strip-components=1 --exclude CHANGELOG.md --exclude LICENSE --exclude README.md
rm -f "$TAR" SHASUMS256.txt
SITE_NODE=/opt/site/passerelle/site-essai/node
install -d -o essai -g essai -m 0750 /var/lib/essai-node
# Chemin complet : « pct exec » et « runuser » ne cherchent pas toujours dans /usr/local/bin.
(cd "$SITE_NODE" && runuser -u essai -- env PATH="$PATH" HOME=/home/essai /usr/local/bin/npm ci --omit=dev --no-audit --no-fund --silent)
cat > /etc/systemd/system/essai-node.service <<UNITE
[Unit]
Description=Site d'essai de la Passerelle (Node)
After=network-online.target

[Service]
User=essai
WorkingDirectory=$SITE_NODE
Environment=PORT=$PORT_NODE
Environment=ESSAI_DONNEES=/var/lib/essai-node
Environment=PASSERELLE_SITE_JSON=/var/lib/passerelle-agent-essai-node/site.json
ExecStart=/usr/local/bin/node --no-warnings app.ts
Restart=always

[Install]
WantedBy=multi-user.target
UNITE
systemctl daemon-reload
systemctl enable --now --quiet essai-node
for _ in $(seq 1 20); do curl -fsS "http://127.0.0.1:$PORT_NODE/sante" >/dev/null 2>&1 && break; sleep 1; done
curl -fsS "http://127.0.0.1:$PORT_NODE/sante" >/dev/null
DANS_LE_CT
vert "  ✓ Sites d'essai lancés (service essai, port $PORT ; service essai-node, port $PORT_NODE)"

printf '\n\033[1mC\x27est fait.\033[0m\n'
echo "  Conteneur : CT $CTID ($NOM), IP ${IP%/*}, mot de passe root : $MDP (note-le)"
echo "  Ensuite, dans la Passerelle :"
echo "    1. Panel → Nouveau site : « Essai », sous-domaine « essai », adresse ${IP%/*}:$PORT, réservé aux admins,"
echo "       dossier /opt/site/passerelle/site-essai/python (branche : $BRANCHE)."
echo "    2. Panel → Nouveau site : « Essai Node », sous-domaine « essai-node », adresse ${IP%/*}:$PORT_NODE,"
echo "       dossier /opt/site/passerelle/site-essai/node, deuxième site dans ce LXC : essai-node."
echo "    3. Colle les deux commandes de l'agent ici :  pct enter $CTID"
echo "  Les sites s'ouvrent ensuite sur https://essai.<ton domaine> et https://essai-node.<ton domaine>."
