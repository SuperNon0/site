#!/usr/bin/env bash
# Installe (ou réinstalle) l'agent du panel dans ce LXC. À lancer en root, avec la commande
# donnée par le hub (fiche du site → Clé) :
#   curl -fsSL {{ hub }}/agent/installer.sh | bash -s -- --jeton <jeton> --dossier <dossier du site>
#
# Deux sites dans le même LXC (ex. le site d'essai Python et Node) : le second a « --instance <nom> »,
# avec sa configuration, son dossier d'état et son service à lui (passerelle-agent-<nom>). Son site lit alors
# PASSERELLE_SITE_JSON=/var/lib/passerelle-agent-<nom>/site.json.
#
# Le programme vient du hub, mais il n'est installé que si son empreinte SHA-256 est celle publiée
# sur GitHub (passerelle/agent/SHA256SUMS) : un hub modifié ne peut rien installer d'autre.
set -euo pipefail

HUB="{{ hub }}"
DEPOT="{{ depot }}"
BRANCHE="{{ branche }}"        # branche du SITE (son dépôt à lui), changée par --branche
BRANCHE_HUB="{{ branche_hub }}"  # branche du hub : c'est là qu'est publiée l'empreinte du programme
JETON=""
DOSSIER=""
INSTANCE=""

rouge() { printf '\033[31m%s\033[0m\n' "$*"; }
vert() { printf '\033[32m%s\033[0m\n' "$*"; }

while [ $# -gt 0 ]; do
  case "$1" in
    --jeton) JETON="${2:-}"; shift 2 ;;
    --dossier) DOSSIER="${2:-}"; shift 2 ;;
    --branche) BRANCHE="${2:-}"; shift 2 ;;
    --instance) INSTANCE="${2:-}"; shift 2 ;;
    *) rouge "Option inconnue : $1"; exit 2 ;;
  esac
done

[ "$(id -u)" = 0 ] || { rouge "À lancer en root (dans le LXC du site)."; exit 1; }
[[ "$JETON" =~ ^[A-Za-z0-9_-]{43}$ ]] || { rouge "Jeton absent ou invalide : recopie la commande du hub en entier."; exit 2; }
[[ "$DOSSIER" =~ ^/[A-Za-z0-9._/-]+$ ]] && [[ "$DOSSIER" != *..* ]] || { rouge "Dossier invalide : $DOSSIER"; exit 2; }
[[ "$BRANCHE" =~ ^[A-Za-z0-9/._-]+$ ]] && [[ "$BRANCHE" != *..* ]] && [[ "$BRANCHE" != -* ]] || { rouge "Branche invalide : $BRANCHE"; exit 2; }
[[ "$BRANCHE_HUB" =~ ^[A-Za-z0-9/._-]+$ ]] && [[ "$BRANCHE_HUB" != *..* ]] && [[ "$BRANCHE_HUB" != -* ]] || BRANCHE_HUB=main
[ -z "$INSTANCE" ] || [[ "$INSTANCE" =~ ^[a-z0-9][a-z0-9-]{0,29}$ ]] || { rouge "Instance invalide : $INSTANCE"; exit 2; }
[ -d "$DOSSIER" ] || { rouge "Le dossier $DOSSIER n'existe pas dans ce LXC."; exit 1; }
SUFFIXE="${INSTANCE:+-$INSTANCE}"
CONF="/etc/passerelle-agent$SUFFIXE"
ETAT="/var/lib/passerelle-agent$SUFFIXE"
SERVICE="passerelle-agent$SUFFIXE"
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
if ! curl -fsSL "$DEPOT/$BRANCHE_HUB/passerelle/agent/SHA256SUMS" -o "$TMP/SHA256SUMS"; then
  rouge "✗ Empreinte introuvable sur GitHub (branche $BRANCHE_HUB du hub) : mets le hub à jour puis recommence."
  exit 1
fi
ATTENDU="$(awk -v n="$NOM" '$2 == n || $2 == "*" n { print $1 }' "$TMP/SHA256SUMS")"
RECU="$(sha256sum "$TMP/agent" | awk '{ print $1 }')"
if [ -z "$ATTENDU" ] || [ "$ATTENDU" != "$RECU" ]; then
  rouge "✗ Le programme reçu ne correspond pas à l'empreinte publiée sur GitHub : installation arrêtée."
  rouge "  Mets la Passerelle à jour (Paramètres du hub → Mise à jour), puis relance cette commande."
  exit 1
fi
vert "  ✓ Empreinte vérifiée sur GitHub"

install -m 0755 "$TMP/agent" /usr/local/bin/passerelle-agent
install -d -m 0700 "$CONF"
install -d -m 0755 "$ETAT"
umask 077
printf '{"hub": "%s", "jeton": "%s", "dossier": "%s", "branche": "%s"}\n' "$HUB" "$JETON" "$DOSSIER" "$BRANCHE" \
  > "$CONF/agent.json.nouveau"
mv "$CONF/agent.json.nouveau" "$CONF/agent.json"
chmod 600 "$CONF/agent.json"
umask 022

cat > "/etc/systemd/system/$SERVICE.service" <<UNITE
[Unit]
Description=Agent du panel (passerelle${INSTANCE:+, $INSTANCE})
After=network-online.target
Wants=network-online.target

[Service]
ExecStart=/usr/local/bin/passerelle-agent
Environment=PASSERELLE_AGENT_CONF=$CONF/agent.json
Environment=PASSERELLE_AGENT_ETAT=$ETAT
Restart=always
RestartSec=5

[Install]
WantedBy=multi-user.target
UNITE
systemctl daemon-reload
systemctl enable --quiet "$SERVICE"
systemctl restart "$SERVICE"

echo "→ Vérification"
OK=1
PASSERELLE_AGENT_CONF="$CONF/agent.json" PASSERELLE_AGENT_ETAT="$ETAT" /usr/local/bin/passerelle-agent verifier || OK=0
[ -z "$INSTANCE" ] || echo "  · Le site de ce dossier doit lire PASSERELLE_SITE_JSON=$ETAT/site.json (dans son service)."
if [ "$OK" = 1 ]; then
  vert "✓ Agent installé et connecté au hub : il apparaît « Connecté » dans le panel."
else
  rouge "✗ L'agent est installé mais il ne joint PAS le hub (voir la ligne ✗ au-dessus)."
  echo "  Il réessaie tout seul toutes les 5 secondes. Ce qu'il dit : journalctl -u $SERVICE -n 20"
  exit 1
fi
