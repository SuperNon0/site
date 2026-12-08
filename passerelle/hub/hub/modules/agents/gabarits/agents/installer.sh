#!/usr/bin/env bash
# Installe (ou réinstalle) l'agent du panel dans ce LXC. À lancer en root, avec la commande
# donnée par le hub (fiche du site → Clé) :
#   curl -fsSL {{ hub }}/agent/installer.sh | bash -s -- --jeton <jeton> --dossier <dossier du site>
#
# Le programme vient du hub, mais il n'est installé que si son empreinte SHA-256 est celle publiée
# sur GitHub (passerelle/agent/SHA256SUMS) : un hub modifié ne peut rien installer d'autre.
set -euo pipefail

HUB="{{ hub }}"
DEPOT="{{ depot }}"
BRANCHE="{{ branche }}"
JETON=""
DOSSIER=""

rouge() { printf '\033[31m%s\033[0m\n' "$*"; }
vert() { printf '\033[32m%s\033[0m\n' "$*"; }

while [ $# -gt 0 ]; do
  case "$1" in
    --jeton) JETON="${2:-}"; shift 2 ;;
    --dossier) DOSSIER="${2:-}"; shift 2 ;;
    --branche) BRANCHE="${2:-}"; shift 2 ;;
    *) rouge "Option inconnue : $1"; exit 2 ;;
  esac
done

[ "$(id -u)" = 0 ] || { rouge "À lancer en root (dans le LXC du site)."; exit 1; }
[[ "$JETON" =~ ^[A-Za-z0-9_-]{43}$ ]] || { rouge "Jeton absent ou invalide : recopie la commande du hub en entier."; exit 2; }
[[ "$DOSSIER" =~ ^/[A-Za-z0-9._/-]+$ ]] && [[ "$DOSSIER" != *..* ]] || { rouge "Dossier invalide : $DOSSIER"; exit 2; }
[[ "$BRANCHE" =~ ^[A-Za-z0-9/._-]+$ ]] && [[ "$BRANCHE" != *..* ]] && [[ "$BRANCHE" != -* ]] || { rouge "Branche invalide : $BRANCHE"; exit 2; }
[ -d "$DOSSIER" ] || { rouge "Le dossier $DOSSIER n'existe pas dans ce LXC."; exit 1; }
for outil in curl sha256sum systemctl git tar; do
  command -v "$outil" >/dev/null || { rouge "Il manque « $outil » : apt install $outil"; exit 1; }
done
[ -f "$DOSSIER/passerelle.json" ] || echo "  · Pas encore de passerelle.json dans $DOSSIER : l'agent se connecte, mais les mises à jour et sauvegardes attendront ce fichier."

case "$(uname -m)" in
  x86_64|amd64) ARCH=amd64 ;;
  aarch64|arm64) ARCH=arm64 ;;
  *) rouge "Processeur non pris en charge : $(uname -m)"; exit 1 ;;
esac
NOM="passerelle-agent-linux-$ARCH"

TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT
echo "→ Téléchargement de l'agent"
curl -fsSL "$HUB/agent/$NOM" -o "$TMP/agent"
curl -fsSL "$DEPOT/$BRANCHE/passerelle/agent/SHA256SUMS" -o "$TMP/SHA256SUMS"
ATTENDU="$(awk -v n="$NOM" '$2 == n || $2 == "*" n { print $1 }' "$TMP/SHA256SUMS")"
RECU="$(sha256sum "$TMP/agent" | awk '{ print $1 }')"
if [ -z "$ATTENDU" ] || [ "$ATTENDU" != "$RECU" ]; then
  rouge "✗ Le programme reçu ne correspond pas à l'empreinte publiée sur GitHub : installation arrêtée."
  exit 1
fi
vert "  ✓ Empreinte vérifiée sur GitHub"

install -m 0755 "$TMP/agent" /usr/local/bin/passerelle-agent
install -d -m 0700 /etc/passerelle-agent
install -d -m 0755 /var/lib/passerelle-agent
umask 077
printf '{"hub": "%s", "jeton": "%s", "dossier": "%s", "branche": "%s"}\n' "$HUB" "$JETON" "$DOSSIER" "$BRANCHE" \
  > /etc/passerelle-agent/agent.json.nouveau
mv /etc/passerelle-agent/agent.json.nouveau /etc/passerelle-agent/agent.json
chmod 600 /etc/passerelle-agent/agent.json
umask 022

cat > /etc/systemd/system/passerelle-agent.service <<'UNITE'
[Unit]
Description=Agent du panel (passerelle)
After=network-online.target
Wants=network-online.target

[Service]
ExecStart=/usr/local/bin/passerelle-agent
Restart=always
RestartSec=5

[Install]
WantedBy=multi-user.target
UNITE
systemctl daemon-reload
systemctl enable --quiet passerelle-agent
systemctl restart passerelle-agent

echo "→ Vérification"
/usr/local/bin/passerelle-agent verifier || true
vert "✓ Agent installé. Il apparaît « Connecté » dans le hub d'ici quelques secondes."
