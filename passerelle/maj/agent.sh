#!/usr/bin/env bash
# Agent de mise à jour de la passerelle, lancé par systemd (passerelle-maj.path / .timer).
#
# Le hub ne pilote pas Docker (exprès) : il dépose une demande dans data/hub/maj/,
# systemd la voit et lance ce script en root dans le LXC.
#   demande-verif  → regarde s'il y a du nouveau sur GitHub (dispo.json)
#   demande-maj    → lance ./mettre-a-jour.sh (etat.json + journal.txt)
#   --verifier     → vérification programmée (timer, toutes les 5 min)
#
# Tout est dans une fonction : « git pull » peut réécrire ce fichier pendant qu'il tourne.
principal() {
  set -uo pipefail
  cd "$(dirname "$(readlink -f "$0")")/.." || exit 1   # dossier passerelle/
  local D=data/hub/maj
  mkdir -p "$D"

  json() {  # json FICHIER CLE=VALEUR... (valeurs texte), écrit de façon atomique
    python3 - "$@" <<'PY'
import json, os, sys, tempfile
fichier, paires = sys.argv[1], sys.argv[2:]
d = {}
for p in paires:
    k, _, v = p.partition("=")
    d[k] = v
tmp = tempfile.NamedTemporaryFile("w", dir=os.path.dirname(fichier) or ".", delete=False, encoding="utf-8")
json.dump(d, tmp, ensure_ascii=False)
tmp.close()
os.chmod(tmp.name, 0o644)
os.replace(tmp.name, fichier)
PY
  }

  version() {
    json "$D/version.json" "id=$(git -C .. rev-parse --short HEAD 2>/dev/null)" \
      "date=$(git -C .. log -1 --format=%cI 2>/dev/null)" "titre=$(git -C .. log -1 --format=%s 2>/dev/null)"
  }

  verifier() {
    local amont
    if ! git -C .. fetch -q 2>"$D/fetch.err"; then
      json "$D/dispo.json" "etat=erreur" "message=GitHub injoignable : $(head -c 200 "$D/fetch.err")" "verifie_le=$(date -Iseconds)"
      return
    fi
    rm -f "$D/fetch.err"
    amont="$(git -C .. rev-parse --abbrev-ref --symbolic-full-name '@{u}' 2>/dev/null || echo origin/main)"
    python3 - "$D/dispo.json" "$amont" <<'PY'
import json, os, subprocess, sys, datetime
fichier, amont = sys.argv[1], sys.argv[2]
def git(*a):
    return subprocess.run(["git", "-C", "..", *a], capture_output=True, text=True).stdout.strip()
lignes = git("log", "--format=%h%x09%cI%x09%s", f"HEAD..{amont}").splitlines()
nouveautes = [dict(zip(("id", "date", "titre"), l.split("\t", 2))) for l in lignes if l.count("\t") >= 2][:30]
d = {"etat": "nouveau" if nouveautes else "a_jour", "local": git("rev-parse", "--short", "HEAD"),
     "distant": git("rev-parse", "--short", amont), "nombre": len(lignes), "nouveautes": nouveautes,
     "verifie_le": datetime.datetime.now().astimezone().isoformat(timespec="seconds")}
tmp = fichier + ".tmp"
with open(tmp, "w", encoding="utf-8") as f:
    json.dump(d, f, ensure_ascii=False)
os.chmod(tmp, 0o644)
os.replace(tmp, fichier)
PY
  }

  if [ -e "$D/demande-maj" ]; then
    rm -f "$D/demande-maj" "$D/demande-verif"
    json "$D/etat.json" "etat=en_cours" "debut=$(date -Iseconds)"
    # « vivant » : touché toutes les 20 s tant que la mise à jour tourne. Le hub voit ainsi
    # qu'elle est vraiment en cours ; s'il n'est plus touché (service coupé), le verrou tombe.
    touch "$D/vivant"; chmod 644 "$D/vivant" 2>/dev/null
    ( while sleep 20; do touch "$D/vivant" 2>/dev/null || exit 0; done ) &
    local pouls=$!
    trap 'kill "$pouls" 2>/dev/null; json "$D/etat.json" "etat=echec" "fin=$(date -Iseconds)" "message=Mise à jour coupée en route"; rm -f "$D/vivant"; exit 1' TERM INT
    if ./mettre-a-jour.sh >"$D/journal.txt" 2>&1; then
      version
      json "$D/etat.json" "etat=fini" "fin=$(date -Iseconds)" "version=$(git -C .. rev-parse --short HEAD)"
    else
      json "$D/etat.json" "etat=echec" "fin=$(date -Iseconds)"
    fi
    trap - TERM INT
    kill "$pouls" 2>/dev/null
    rm -f "$D/vivant"
    chmod 644 "$D/journal.txt" 2>/dev/null
    verifier
  elif [ -e "$D/demande-verif" ] || [ "${1:-}" = "--verifier" ]; then
    rm -f "$D/demande-verif"
    verifier
    version
  fi
}
principal "$@"
exit $?
