#!/usr/bin/env bash
# Installe (ou réinstalle sans rien casser) la passerelle dans ce LXC :
#   Docker, le fichier .env (secrets aléatoires), Authentik + hub + tunnel, puis la configuration d'Authentik.
# Usage :  sudo ./installer.sh             (pose les questions, puis installe)
#          sudo ./installer.sh --reglages  (repose toutes les questions, puis applique)
set -euo pipefail
cd "$(dirname "$0")"

vert() { printf '\033[32m%s\033[0m\n' "$*"; }
jaune() { printf '\033[33m%s\033[0m\n' "$*"; }
rouge() { printf '\033[31m%s\033[0m\n' "$*" >&2; }
etape() { printf '\n\033[1m→ %s\033[0m\n' "$*"; }

[ "$(id -u)" -eq 0 ] || { rouge "Lance ce script en root (sudo ./installer.sh)."; exit 1; }

# ------------------------------------------------------------------ Docker
etape "Docker"
if ! command -v docker >/dev/null 2>&1; then
  apt-get update -qq
  apt-get install -y -qq ca-certificates curl openssl >/dev/null
  curl -fsSL https://get.docker.com | sh
fi
docker compose version >/dev/null 2>&1 || { rouge "« docker compose » introuvable."; exit 1; }
# Le hub construit aussi l'agent du panel (additional_contexts) : il faut Docker Compose 2.17 ou plus.
v="$(docker compose version --short 2>/dev/null | sed 's/^v//')"
if [ -n "$v" ] && [ "$(printf '%s\n2.17.0\n' "$v" | sort -V | head -1)" != "2.17.0" ]; then
  rouge "Docker Compose $v est trop ancien (2.17 ou plus) : apt update && apt install docker-compose-plugin"; exit 1
fi
vert "  ✓ $(docker --version)"

# ------------------------------------------------------------------ .env
etape "Réglages (.env)"
PREMIERE=0
[ -f .env ] || { cp .env.example .env; PREMIERE=1; vert "  ✓ .env créé à partir de .env.example"; }
chmod 600 .env

lire() { grep -E "^$1=" .env | tail -n1 | cut -d= -f2- || true; }
ecrire() {  # ecrire CLE valeur (remplace la ligne, ou l'ajoute)
  local cle="$1" val="$2"
  if grep -qE "^$cle=" .env; then
    python3 - "$cle" "$val" <<'PY'
import sys, re
cle, val = sys.argv[1], sys.argv[2]
t = open(".env", encoding="utf-8").read()
t = re.sub(rf"^{re.escape(cle)}=.*$", lambda m: f"{cle}={val}", t, flags=re.M)
open(".env", "w", encoding="utf-8").write(t)
PY
  else
    printf '%s=%s\n' "$cle" "$val" >> .env
  fi
}
aleatoire() { openssl rand -base64 "$1" | tr -d '\n/+=' | cut -c1-"$2"; }

for cle in PG_PASS:36:32 AUTHENTIK_SECRET_KEY:60:60 AUTHENTIK_BOOTSTRAP_TOKEN:48:48 \
           AUTHENTIK_BOOTSTRAP_PASSWORD:36:24 PASSERELLE_CLE:48:48 HUB_SECRET:48:48; do
  nom="${cle%%:*}"; reste="${cle#*:}"; octets="${reste%%:*}"; long="${reste#*:}"
  if [ -z "$(lire "$nom")" ]; then ecrire "$nom" "$(aleatoire "$octets" "$long")"; vert "  ✓ $nom généré"; fi
done

# Les questions : Entrée garde la valeur proposée [entre crochets]. Au premier lancement tout est
# demandé ; ensuite seulement ce qui manque. « ./installer.sh --reglages » repose toutes les questions.
TOUT=0; [ "${1:-}" = "--reglages" ] && TOUT=1
demander() {  # demander CLE "question" [défaut] [secret|facultatif]
  local cle="$1" question="$2" defaut="${3:-}" genre="${4:-}" actuel val montre
  actuel="$(lire "$cle")"
  [ -t 0 ] || return 0
  if [ -n "$actuel" ] && [ "$TOUT" = 0 ] && [ "$PREMIERE" = 0 ]; then return 0; fi
  [ -n "$actuel" ] && defaut="$actuel"
  montre="$defaut"; [ "$genre" = secret ] && [ -n "$defaut" ] && montre="déjà rempli"
  if [ "$genre" = secret ]; then
    read -r -s -p "  $question${montre:+ [$montre]} : " val; echo
  else
    read -r -p "  $question${montre:+ [$montre]} : " val
  fi
  val="${val:-$defaut}"
  val="$(printf '%s' "$val" | tr -d '\r\n')"
  [ "$val" = "-" ] && val=""   # « - » vide le réglage
  ecrire "$cle" "$val"
}
titre() { [ -t 0 ] && printf '\n  \033[1m%s\033[0m\n' "$*"; return 0; }

if [ -t 0 ] && { [ "$PREMIERE" = 1 ] || [ "$TOUT" = 1 ]; }; then
  echo "  Réponds aux questions (Entrée = garder la valeur entre crochets, « - » = laisser vide)."
  echo "  Nom, Google, Brevo et BotPanel se changent aussi plus tard dans le hub : Paramètres → Connexions."
  echo "  (Ce qui est réglé dans le hub passe avant ce fichier.)"
fi
titre "Ton domaine"
demander DOMAINE "Domaine principal (le hub y sera)" "super-nono.cc"
demander NOM_SITE "Nom affiché du hub" "Passerelle"
titre "Ton compte administrateur"
demander ADMIN_EMAIL "Ton adresse e-mail (celle de Google si tu veux le bouton Google)"
demander ADMIN_NOM "Ton prénom et nom" "Noë"
titre "Cloudflare (phase 3 du guide)"
demander CLOUDFLARE_TUNNEL_TOKEN "Jeton du tunnel (la longue valeur après --token)" "" secret
titre "Google (facultatif, phase 2 : Entrée pour passer)"
demander GOOGLE_CLIENT_ID "ID client Google"
[ -n "$(lire GOOGLE_CLIENT_ID)" ] && demander GOOGLE_CLIENT_SECRET "Code secret du client Google" "" secret
titre "E-mails avec Brevo (phase 1 : Entrée pour passer)"
demander SMTP_USER "Identifiant SMTP Brevo (souvent xxx@smtp-brevo.com)"
[ -n "$(lire SMTP_USER)" ] && demander SMTP_PASSWORD "Clé SMTP Brevo" "" secret
DOM="$(lire DOMAINE)"; [ "$PREMIERE" = 1 ] && ecrire SMTP_FROM "$(lire NOM_SITE) <noreply@${DOM}>"
demander SMTP_FROM "Expéditeur des e-mails (Nom <adresse>)" "$(lire NOM_SITE) <noreply@${DOM}>"
while [ -t 0 ] && [ -n "$(lire SMTP_FROM)" ] && ! lire SMTP_FROM | grep -qE '@[^@ >]+\.[^@ >]+'; do
  jaune "  Il faut une adresse, par exemple : $(lire NOM_SITE) <noreply@${DOM}>"
  TOUT=1 demander SMTP_FROM "Expéditeur des e-mails (Nom <adresse>)" "$(lire NOM_SITE) <noreply@${DOM}>"
done
titre "BotPanel (phase 7 : Entrée pour passer)"
demander BOTPANEL_URL "Adresse locale de BotPanel, sans / à la fin" "http://192.168.1.50:8080"
demander BOTPANEL_WEBHOOK_SECRET "Secret webhook de BotPanel (Paramètres → Intégrations)" "" secret
echo

[ -n "$(lire AUTHENTIK_BOOTSTRAP_EMAIL)" ] || ecrire AUTHENTIK_BOOTSTRAP_EMAIL "akadmin@localhost"
if [ -z "$(lire CLOUDFLARE_TUNNEL_TOKEN)" ]; then
  rouge "Il faut le jeton du tunnel Cloudflare : relance ./installer.sh et colle-le quand il est demandé."
  exit 1
fi
[ -n "$(lire SMTP_PASSWORD)" ] || jaune "  · Pas de réglages Brevo : les e-mails ne partiront pas (plus tard : dans le hub, Paramètres → Connexions)."
[ -n "$(lire GOOGLE_CLIENT_ID)" ] || jaune "  · Pas de Google : connexion par e-mail + mot de passe seulement (plus tard : dans le hub, Paramètres → Connexions)."

# ------------------------------------------------------------------ dossiers
etape "Dossiers de données"
mkdir -p data/postgres data/authentik data/hub authentik/templates
chown -R 1000:1000 data/authentik data/hub authentik/templates
vert "  ✓ data/ prêt (sauvegarde ce dossier + .env)"

# ------------------------------------------------------------------ démarrage
etape "Démarrage (le premier téléchargement prend quelques minutes)"
docker compose pull --quiet postgresql server worker aiguillage cloudflared
docker compose build --quiet hub
docker compose up -d

etape "Attente d'Authentik"
for i in $(seq 1 90); do
  if docker compose exec -T hub python -c "import urllib.request as u; u.urlopen('http://server:9000/-/health/ready/', timeout=3)" >/dev/null 2>&1; then
    vert "  ✓ Authentik répond"; break
  fi
  [ "$i" -eq 90 ] && { rouge "Authentik ne répond toujours pas. Regarde : docker compose logs server"; exit 1; }
  sleep 5
done

# ------------------------------------------------------------------ configuration
etape "Configuration d'Authentik"
docker compose run --rm hub python -m hub.configurer
docker compose restart hub >/dev/null

etape "Bouton « Mettre à jour » du hub"
./maj/installer-service.sh || jaune "  · service de mise à jour pas installé (tu peux toujours lancer ./mettre-a-jour.sh)"

DOMAINE="$(lire DOMAINE)"
vert "
Terminé. Ouvre https://${DOMAINE:-ton-domaine} sur ton téléphone et connecte-toi.
Pour mettre à jour plus tard : dans le hub, Paramètres → Mise à jour (ou ./mettre-a-jour.sh ici)."
