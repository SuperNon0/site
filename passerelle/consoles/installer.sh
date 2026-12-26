#!/usr/bin/env bash
# Dans le conteneur « consoles » (lancé par proxmox.sh). installer.sh <fichier> : installe ; --maj : met à jour ;
# --cle : une nouvelle clé SSH (affiche la clé publique) ; --essai : une demande à Proxmox avec cette clé.
set -euo pipefail
ICI="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
CONF=/etc/passerelle-consoles DONNEES=/var/lib/passerelle-consoles VENV=/opt/consoles-venv
[ "$(id -u)" -eq 0 ] || { echo "À lancer en root." >&2; exit 1; }

if [ "${1:-}" = "--maj" ]; then
  branche="$(git -C /opt/site rev-parse --abbrev-ref HEAD)"
  git -C /opt/site fetch -q --depth 1 origin "$branche"
  git -C /opt/site reset -q --hard FETCH_HEAD
  "$VENV/bin/pip" install -q --disable-pip-version-check -r "$ICI/service/requirements.txt"
  install -m 644 "$ICI/passerelle-consoles.service" "$ICI/passerelle-consoles-maj.service" /etc/systemd/system/
  systemctl daemon-reload
  systemctl restart passerelle-consoles
  exit 0
fi

id consoles >/dev/null 2>&1 || useradd --system --home-dir "$DONNEES" --shell /usr/sbin/nologin consoles
install -d -m 750 -o root -g consoles "$CONF"

if [ "${1:-}" = "--cle" ]; then
  rm -f "$CONF/cle_ssh" "$CONF/cle_ssh.pub"
  ssh-keygen -q -t ed25519 -N "" -C "" -f "$CONF/cle_ssh"
  chown consoles:consoles "$CONF/cle_ssh"
  awk '{print $1, $2}' "$CONF/cle_ssh.pub"
  exit 0
fi
if [ "${1:-}" = "--essai" ]; then          # adresse, port, clé du nœud, demande
  connus="$(mktemp)"; trap 'rm -f "$connus"' EXIT
  printf '%s %s\n[%s]:%s %s\n' "$2" "$4" "$2" "$3" "$4" >"$connus"
  ssh -F /dev/null -T -i "$CONF/cle_ssh" -p "$3" -o BatchMode=yes -o IdentitiesOnly=yes -o ConnectTimeout=10 \
    -o StrictHostKeyChecking=yes -o UserKnownHostsFile="$connus" "root@$2" "$5" </dev/null
  exit
fi

fichier="${1:?fichier de réglages manquant}"
trap 'rm -f "$fichier"' EXIT          # il contient le code d'installation du hub
install -d -m 700 -o consoles -g consoles "$DONNEES"
[ -x "$VENV/bin/python" ] || python3 -m venv "$VENV"
"$VENV/bin/pip" install -q --disable-pip-version-check -r "$ICI/service/requirements.txt"

echo "  Inscription auprès du hub…"
umask 077
python3 - "$fichier" "$CONF/config.json" <<'PY'
import json, os, shutil, sys, urllib.error, urllib.request
d = json.load(open(sys.argv[1], encoding="utf-8"))
req = urllib.request.Request(d["hub"] + "/api/consoles/installer", method="POST",
                             data=json.dumps({"code": d.pop("code"), "ip": d.pop("ip")}).encode(),
                             headers={"Content-Type": "application/json", "User-Agent": "passerelle-consoles"})
try:
    with urllib.request.urlopen(req, timeout=90) as r:
        rep = json.load(r)
except urllib.error.HTTPError as e:
    try:
        message = json.load(e).get("message")
    except ValueError:
        message = None
    sys.exit(f"Le hub refuse : {message or e}")
except (OSError, ValueError) as e:
    sys.exit(f"Le hub ne répond pas : {e}")
if not rep.get("ok"):
    sys.exit(f"Le hub refuse : {rep.get('message')}")
rep.pop("ok")
tmp = sys.argv[2] + ".tmp"
with open(tmp, "w", encoding="utf-8") as f:
    json.dump({**d, **rep}, f, ensure_ascii=False, indent=1)
shutil.chown(tmp, "root", "consoles")
os.chmod(tmp, 0o640)
os.replace(tmp, sys.argv[2])
PY
umask 022

install -m 644 "$ICI/passerelle-consoles.service" "$ICI/passerelle-consoles-maj.service" /etc/systemd/system/
printf '#!/bin/sh\n# Un nouveau code (1 h, une fois) pour ajouter une clé d%saccès.\ncd %s && exec %s/bin/python -m service code\n' "'" "$ICI" "$VENV" >/usr/local/bin/consoles-code
chmod 755 /usr/local/bin/consoles-code
systemctl daemon-reload
systemctl enable -q passerelle-consoles
systemctl restart passerelle-consoles
port="$(python3 -c 'import json;print(json.load(open("/etc/passerelle-consoles/config.json"))["port"])')"
for _ in $(seq 1 20); do systemctl is-active -q passerelle-consoles && (exec 3<>"/dev/tcp/127.0.0.1/$port") 2>/dev/null && break; sleep 1; done
systemctl is-active -q passerelle-consoles || { journalctl -u passerelle-consoles -n 20 --no-pager; exit 1; }

hote="$(python3 -c 'import json;print(json.load(open("/etc/passerelle-consoles/config.json"))["hote"])')"

# Authentik met parfois une minute à connaître une nouvelle adresse. Avant ça, il renvoie vers sa propre bibliothèque.
echo "  J'attends que https://$hote réponde (deux minutes au plus)…"
python3 - "$hote" <<'PY' || echo "  Pas encore prête : si tu arrives encore sur la bibliothèque d'Authentik dans 5 minutes, redémarre Authentik (consoles/LISEZMOI.md)."
import sys, time, urllib.error, urllib.request
class Sans(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a):
        return None
ouvrir = urllib.request.build_opener(Sans).open
for _ in range(24):
    try:
        vers = ouvrir(urllib.request.Request(f"https://{sys.argv[1]}/", headers={
            "Accept": "text/html", "User-Agent": "passerelle-consoles"}), timeout=10).headers.get("Location") or ""
    except urllib.error.HTTPError as e:
        vers = e.headers.get("Location") or ""
    except OSError:
        vers = ""
    if "outpost.goauthentik.io" in vers or "/application/o/authorize" in vers:
        sys.exit(0)
    time.sleep(5)
sys.exit(1)
PY
printf '\n\033[1mC\x27est installé.\033[0m\n'
echo "  1. Ouvre https://$hote"
echo "  2. Ajoute ta clé d'accès avec ce code (1 heure, une seule fois) :"
printf '\n       \033[1m%s\033[0m\n\n' "$(/usr/local/bin/consoles-code)"
