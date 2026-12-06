#!/usr/bin/env bash
# Agent de mise à jour du site, lancé par systemd (<nom>-maj.path / .timer).
# Le MÊME sur tous les sites qui suivent la charte : ne pas le modifier dans un site.
#
# Le site ne se met pas à jour lui-même (exprès) : il dépose une demande dans data/maj/
# (Paramètres → Mise à jour), systemd la voit et lance ce script en root dans le LXC.
#   demande-verif  → regarde s'il y a du nouveau sur GitHub (dispo.json)
#   demande-maj    → lance ./mettre-a-jour.sh (etat.json + journal.txt)
#                    sortie 2 = la nouvelle version ne démarrait pas : ancienne remise (etat « annulee »)
#   demande-retour → ./mettre-a-jour.sh --revenir (version d'avant la dernière mise à jour)
#   --verifier     → vérification programmée (timer, toutes les 6 h)
#
# Tout est dans une fonction : « git pull » peut réécrire ce fichier pendant qu'il tourne.
principal() {
  set -uo pipefail
  cd "$(dirname "$(readlink -f "$0")")/.." || exit 1   # dossier du site
  local D=data/maj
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
    json "$D/version.json" "id=$(git -C . rev-parse --short HEAD 2>/dev/null)" \
      "date=$(git -C . log -1 --format=%cI 2>/dev/null)" "titre=$(git -C . log -1 --format=%s 2>/dev/null)"
  }

  verifier() {
    local amont
    if ! git -C . fetch -q 2>"$D/fetch.err"; then
      json "$D/dispo.json" "etat=erreur" "message=GitHub injoignable : $(head -c 200 "$D/fetch.err")" "verifie_le=$(date -Iseconds)"
      return
    fi
    rm -f "$D/fetch.err"
    amont="$(git -C . rev-parse --abbrev-ref --symbolic-full-name '@{u}' 2>/dev/null || echo origin/main)"
    python3 - "$D/dispo.json" "$amont" <<'PY'
import json, os, subprocess, sys, datetime
fichier, amont = sys.argv[1], sys.argv[2]
def git(*a):
    return subprocess.run(["git", "-C", ".", *a], capture_output=True, text=True).stdout.strip()
lignes = git("log", "--format=%h%x09%cI%x09%s", f"HEAD..{amont}").splitlines()
nouveautes = [dict(zip(("id", "date", "titre"), l.split("\t", 2))) for l in lignes if l.count("\t") >= 2][:30]
prochaine = {}
try:
    loin = json.loads(git("show", f"{amont}:nouveautes.json") or "[]")
    ici = json.loads(open("nouveautes.json", encoding="utf-8").read())
    if loin and (not ici or loin[0].get("version") != ici[0].get("version")):
        prochaine = {k: loin[0].get(k) for k in ("version", "titre", "resume", "ajouts")}
except Exception:  # pas de nouveautes.json : on garde la liste des changements seule
    pass
d = {"etat": "nouveau" if nouveautes else "a_jour", "prochaine": prochaine, "local": git("rev-parse", "--short", "HEAD"),
     "distant": git("rev-parse", "--short", amont), "nombre": len(lignes), "nouveautes": nouveautes,
     "verifie_le": datetime.datetime.now().astimezone().isoformat(timespec="seconds")}
tmp = fichier + ".tmp"
with open(tmp, "w", encoding="utf-8") as f:
    json.dump(d, f, ensure_ascii=False)
os.chmod(tmp, 0o644)
os.replace(tmp, fichier)
PY
  }

  if [ -e "$D/demande-maj" ] || [ -e "$D/demande-retour" ]; then
    local option="" fini="fini"
    if [ -e "$D/demande-retour" ] && [ ! -e "$D/demande-maj" ]; then option="--revenir"; fini="revenu"; fi
    rm -f "$D/demande-maj" "$D/demande-verif" "$D/demande-retour"
    json "$D/etat.json" "etat=en_cours" "debut=$(date -Iseconds)"
    ./mettre-a-jour.sh $option >"$D/journal.txt" 2>&1
    case $? in
      0) json "$D/etat.json" "etat=$fini" "fin=$(date -Iseconds)" "version=$(git -C . rev-parse --short HEAD)" ;;
      2) json "$D/etat.json" "etat=annulee" "fin=$(date -Iseconds)" "version=$(git -C . rev-parse --short HEAD)" ;;
      *) json "$D/etat.json" "etat=echec" "fin=$(date -Iseconds)" ;;
    esac
    version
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
