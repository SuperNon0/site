#!/usr/bin/env bash
# Met à jour le site. Le MÊME sur tous les sites (charte, points A1 et A3).
# Lancé par Paramètres → Mise à jour (via maj/agent.sh), ou à la main : sudo ./mettre-a-jour.sh
#   1. sauvegarde datée de la base (data/sauvegardes/, les 10 dernières gardées)
#   2. nouveau code (git pull), dépendances, redémarrage
#   3. si le site ne répond pas sur /sante en 90 s : retour TOUT SEUL à l'ancienne
#      version et à la base d'avant, puis data/maj/annulee.json (le site prévient Noë)
#   --revenir : revient à la version d'avant la dernière mise à jour (bouton « Revenir »)
# Sortie : 0 = à jour, 2 = mise à jour annulée (ancienne version remise), 1 = échec.
# Ne touche JAMAIS au fichier .env.
set -euo pipefail
cd "$(dirname "$(readlink -f "$0")")"
SERVICE="$(sed -n 's/^NOM_SERVICE=//p' .env 2>/dev/null | tail -1)"; SERVICE="${SERVICE:-site}"
PORT="$(sed -n 's/^PORT=//p' .env 2>/dev/null | tail -1)"; PORT="${PORT:-8000}"
mkdir -p data/maj data/sauvegardes

sauvegarder() {  # sauvegarder RAISON → affiche le chemin de la copie (vide s'il n'y a pas de base)
  [ -f data/site.db ] || return 0
  local f="data/sauvegardes/site-$(date +%Y%m%d-%H%M%S)-$1.db"
  python3 -c "import sqlite3,sys; s=sqlite3.connect(sys.argv[1]); d=sqlite3.connect(sys.argv[2]); s.backup(d); d.close()" data/site.db "$f"
  chown --reference=data/site.db "$f" 2>/dev/null || true
  ls -1t data/sauvegardes/site-*.db 2>/dev/null | tail -n +11 | xargs -r rm -f
  echo "$f"
}
restaurer() {    # restaurer FICHIER : remet la base (service arrêté)
  [ -n "$1" ] && [ -f "$1" ] || return 0
  python3 -c "import sqlite3,sys; s=sqlite3.connect(sys.argv[1]); d=sqlite3.connect(sys.argv[2]); s.backup(d); d.close()" "$1" data/site.db
}
sante() {        # attend que le site réponde (90 s au plus)
  for _ in $(seq 1 45); do
    curl -fsS --max-time 3 "http://127.0.0.1:$PORT/sante" >/dev/null 2>&1 && return 0
    sleep 2
  done
  return 1
}
dependances() { .venv/bin/pip install --quiet -r requirements.txt; }

if [ "${1:-}" = "--revenir" ]; then
  CIBLE="$(cat data/maj/precedente 2>/dev/null || true)"
  [ -n "$CIBLE" ] || { echo "Aucune version précédente connue."; exit 1; }
  echo "→ Sauvegarde de la base : $(sauvegarder avant-retour)"
  echo "→ Retour à la version $(git rev-parse --short "$CIBLE")"
  git reset -q --hard "$CIBLE"
  dependances
  systemctl restart "$SERVICE"
  sante && { echo "✅ Revenu à la version précédente."; exit 0; }
  echo "❌ Le site ne répond pas après le retour."; exit 1
fi

AVANT="$(git rev-parse HEAD)"
echo "$AVANT" > data/maj/precedente
echo "→ Sauvegarde de la base"
SAUVEGARDE="$(sauvegarder avant-maj)"
echo "  ${SAUVEGARDE:-pas encore de base}"

echo "→ Récupération du code"
git pull --ff-only
APRES="$(git rev-parse HEAD)"
[ "$AVANT" != "$APRES" ] || echo "  déjà à jour"

echo "→ Dépendances"
dependances

echo "→ Redémarrage de $SERVICE"
systemctl restart "$SERVICE"
if sante; then
  ./maj/installer-service.sh >/dev/null || true
  echo "✅ À jour ($(git rev-parse --short HEAD))."
  exit 0
fi

echo "⚠ La nouvelle version ne répond pas : retour à l'ancienne ($(git rev-parse --short "$AVANT"))…"
journalctl -u "$SERVICE" -n 30 --no-pager 2>/dev/null || true
systemctl stop "$SERVICE" || true
git reset -q --hard "$AVANT"
dependances || true
restaurer "$SAUVEGARDE"
systemctl start "$SERVICE"
python3 - "$(git rev-parse --short "$APRES")" "$(git rev-parse --short "$AVANT")" <<'PY'
import json, sys, datetime
json.dump({"essayee": sys.argv[1], "revenu_a": sys.argv[2],
           "quand": datetime.datetime.now().astimezone().isoformat(timespec="seconds")},
          open("data/maj/annulee.json", "w", encoding="utf-8"), ensure_ascii=False)
PY
chmod 666 data/maj/annulee.json
if sante; then echo "↩ Ancienne version remise : le site marche comme avant la mise à jour."; exit 2; fi
echo "❌ Le site ne répond plus, même avec l'ancienne version."; exit 1
