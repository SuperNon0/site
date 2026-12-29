#!/usr/bin/env bash
# Pose le style « Encre » dans l'appli Monsieur cuisine. Usage, depuis le dépôt de l'appli (CookLog) :
#   bash <dossier style-android>/appliquer.sh
# S'arrête sans rien changer si le correctif ne passe pas ; ne committe rien.
set -euo pipefail
ici="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$(git rev-parse --show-toplevel)"
polices=app/src/main/assets/fonts
[ -d "$polices" ] || { echo "Ce n'est pas le dépôt de l'appli Monsieur cuisine." >&2; exit 1; }
[ -z "$(git status --porcelain --untracked-files=no)" ] || { echo "Des changements ne sont pas enregistrés : commit d'abord." >&2; exit 1; }
if ! git apply --check "$ici/style-encre.patch" 2>/dev/null; then
  echo "Le code a changé depuis le commit 99b4ebc : le correctif ne passe pas tel quel." >&2
  echo "Sur une branche à part : git apply --3way '$ici/style-encre.patch', puis régler les conflits (LISEZMOI, § 2)." >&2
  exit 1
fi
git apply "$ici/style-encre.patch"
cp "$ici"/polices/*.ttf "$polices/"
rm -f "$polices/Poppins-Bold.ttf" "$polices/Poppins-Light.ttf"
echo "Style posé. Vérifie avec : ./gradlew :core:test :app:testDebugUnitTest (images dans app/build/captures)."
