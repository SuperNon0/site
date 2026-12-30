#!/usr/bin/env bash
# Pose le style « Encre » dans l'appli Monsieur cuisine. Usage, depuis le dépôt de l'appli (CookLog) :
#   bash <dossier style-android>/appliquer.sh
# Prend le correctif qui va avec le code présent ; s'arrête sans rien changer si aucun ne passe ; ne committe rien.
set -euo pipefail
ici="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$(git rev-parse --show-toplevel)"
polices=app/src/main/assets/fonts
marque=personnalisation/marque
[ -d "$polices" ] || { echo "Ce n'est pas le dépôt de l'appli Monsieur cuisine." >&2; exit 1; }
[ -z "$(git status --porcelain --untracked-files=no)" ] || { echo "Des changements ne sont pas enregistrés : commit d'abord." >&2; exit 1; }
choix=""
for p in style-encre-recettes-guidees.patch style-encre.patch; do
  if git apply --check "$ici/$p" 2>/dev/null; then choix="$p"; break; fi
done
if [ -z "$choix" ]; then
  echo "Le code a changé depuis : aucun correctif ne passe tel quel." >&2
  echo "Sur une branche à part : git apply --3way '$ici/style-encre-recettes-guidees.patch', puis LISEZMOI, § 2." >&2
  exit 1
fi
git apply "$ici/$choix"
cp "$ici"/polices/*.ttf "$polices/"
# Poppins ne sert plus à l'appli, mais marque.py (logo d'allumage du robot) la lit : elle va à côté de lui.
for f in Poppins-Bold.ttf Poppins-Light.ttf; do
  if [ -f "$polices/$f" ]; then mv "$polices/$f" "$marque/$f"; fi
done
sed -i 's|^_FONTS = .*|_FONTS = os.path.dirname(os.path.abspath(__file__))|' "$marque/marque.py"
echo "Style posé ($choix). Vérifie avec : ./gradlew :core:test :app:testDebugUnitTest (images dans app/build/captures)."
