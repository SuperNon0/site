#!/usr/bin/env bash
# Ce qui suit la récupération du code : images, hub (avec l'agent), Authentik reconfiguré.
# Lancé par mettre-a-jour.sh, et par l'agent du panel (passerelle.json à la racine du dépôt,
# commande « installer ») : l'agent a déjà fait la sauvegarde et le « git » avant.
#
# Pour aller vite, les deux étapes lentes ne se font que si c'est utile :
#   - les images (docker compose pull) : seulement si compose.yml a changé depuis la dernière fois ;
#   - la configuration d'Authentik : seulement si un fichier qu'elle lit a changé (ou le .env).
# TOUT=1 (`./mettre-a-jour.sh --tout`) refait tout, comme avant.
set -euo pipefail
cd "$(dirname "$(readlink -f "$0")")/.."   # dossier passerelle/

# Pas en même temps que « Réparer » (maj/reparer.py) : on attend qu'il ait fini (15 min au plus). Lui refuse de
# commencer tant que ce verrou est tenu, donc jamais de ménage au milieu d'une mise à jour.
exec 9>/run/lock/passerelle-travaux.lock
flock -n 9 || { echo "→ Attente de la fin du ménage « Réparer »"; flock -w 900 9; }

MEMO=data/panel/maj-empreintes
mkdir -p "$MEMO"
t0=$(date +%s)
etape() { echo "→ $* ($(( $(date +%s) - t0 )) s)"; }
empreinte() { { cat "$@" 2>/dev/null || true; } | sha256sum | cut -c1-16; }
a_change() {  # a_change NOM fichiers… : vrai si leur empreinte n'est plus celle notée
  local nom="$1"; shift
  [ "${TOUT:-0}" = "1" ] && return 0
  [ "$(cat "$MEMO/$nom" 2>/dev/null)" != "$(empreinte "$@")" ]
}
noter() { local nom="$1"; shift; empreinte "$@" > "$MEMO/$nom"; }

IMAGES=(compose.yml)
CONFIG=(.env compose.yml hub/hub/configurer.py hub/hub/authentik.py hub/hub/config.py hub/hub/marque.py
        hub/hub/sites.py hub/hub/reglages_hub.py hub/hub/authentik.css)
[ -d authentik ] && while IFS= read -r f; do CONFIG+=("$f"); done < <(find authentik -type f | sort)

if a_change images "${IMAGES[@]}"; then
  etape "Images (compose.yml a changé)"
  docker compose pull --quiet postgresql server worker aiguillage cloudflared
  noter images "${IMAGES[@]}"
else
  etape "Images : rien de nouveau, on garde celles en place"
fi

# La branche du code en place : le hub la donne à l'installeur de l'agent et aux agents, pour qu'ils
# vérifient l'empreinte du programme sur CETTE branche du dépôt (celle d'où vient le programme servi).
b="$(git -C .. rev-parse --abbrev-ref HEAD 2>/dev/null || true)"
if [[ "$b" =~ ^[A-Za-z0-9/._-]+$ ]] && [ "$b" != HEAD ]; then
  mkdir -p data/hub && printf '%s\n' "$b" > data/hub/branche-du-code
fi
# Et le commit exact : l'empreinte se lit sur CE commit, pour qu'une branche qui avance sur GitHub avant la
# mise à jour du hub ne fasse pas refuser l'agent qu'il sert encore.
c="$(git -C .. rev-parse HEAD 2>/dev/null || true)"
mkdir -p data/hub
if [[ "$c" =~ ^[0-9a-f]{40}$ ]]; then printf '%s\n' "$c" > data/hub/commit-du-code; else rm -f data/hub/commit-du-code; fi

etape "Construction du hub"
docker compose build --quiet hub
etape "Démarrage"
docker compose up -d --remove-orphans
# Ménage Docker : chaque mise à jour reconstruit le hub et laisse l'ancienne image (et parfois d'anciennes
# images d'Authentik). Sans ménage, le disque du LXC se remplit peu à peu (6 % libre le 17/12/2026).
# Seules les images qu'aucun conteneur n'utilise partent ; le cache de construction, lui, est gardé jusqu'à 4 Go. Il était
# effacé après 3 jours : chaque mise à jour retéléchargeait Go et recompilait l'agent (22/12/2026).
etape "Ménage des anciennes images Docker"
docker image prune -af >/dev/null 2>&1 || true
docker builder prune -f --max-used-space 4GB >/dev/null 2>&1 \
  || docker builder prune -f --keep-storage 4GB >/dev/null 2>&1 || true   # l'option des Docker plus anciens
# L'aiguillage (nginx) ne relit son fichier qu'au redémarrage.
if a_change aiguillage aiguillage/passerelle.conf.template; then
  docker compose restart aiguillage >/dev/null
  noter aiguillage aiguillage/passerelle.conf.template
fi

if a_change configuration "${CONFIG[@]}"; then
  etape "Attente d'Authentik"
  for i in $(seq 1 90); do
    docker compose exec -T hub python -c "import urllib.request as u; u.urlopen('http://server:9000/-/health/ready/', timeout=3)" >/dev/null 2>&1 && break
    sleep 2
  done
  etape "Configuration d'Authentik"
  docker compose exec -T hub python -m hub.configurer
  docker compose restart hub >/dev/null
  noter configuration "${CONFIG[@]}"
else
  etape "Configuration d'Authentik : rien n'a changé, étape sautée"
fi
# Les services du ménage (dimanche) et du bouton Réparer. Ici et pas dans mettre-a-jour.sh : une mise à jour lancée
# depuis le hub passe par l'agent, qui ne lance que ce fichier.
chmod +x maj/installer-menage.sh
./maj/installer-menage.sh || echo "  · bouton Réparer pas installé (pas grave)"
# Tout est installé : on note le commit en place. L'agent lit ce fichier (passerelle.json, « commit_en_place ») : sans
# lui, une mise à jour à la main laissait l'ancienne version affichée dans le panel (22/12/2026).
[ -z "$c" ] || printf '%s\n' "$c" > data/panel/commit-en-place
etape "✓ Passerelle à jour"
