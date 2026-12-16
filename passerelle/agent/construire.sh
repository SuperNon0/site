#!/usr/bin/env bash
# Construit l'agent pour les LXC (amd64 et arm64), pour Windows (logiciel PC, amd64) et écrit SHA256SUMS.
# Construction reproductible : même version de Go (voir GO_VERSION) = mêmes octets = même empreinte.
# Le hub construit les mêmes binaires dans son image Docker (hub/Dockerfile) ; l'agent n'accepte
# une mise à jour que si son empreinte est dans SHA256SUMS sur GitHub.
#
#   ./construire.sh            construit dans dist/ et met à jour SHA256SUMS (à committer)
#   ./construire.sh --verifier vérifie que SHA256SUMS correspond au code
set -euo pipefail
cd "$(dirname "$0")"
GO_VERSION="go1.24.7"
if [ "$(go env GOVERSION)" != "$GO_VERSION" ]; then
  echo "Il faut $GO_VERSION (installé : $(go env GOVERSION)) : sinon les empreintes changent." >&2
  exit 1
fi
mkdir -p dist
for arch in amd64 arm64; do
  CGO_ENABLED=0 GOOS=linux GOARCH="$arch" GOFLAGS= go build -trimpath -buildvcs=false \
    -ldflags "-s -w -buildid=" -o "dist/passerelle-agent-linux-$arch" .
done
# Windows : l'agent du logiciel PC (genre « logiciel », passerelle.json).
CGO_ENABLED=0 GOOS=windows GOARCH=amd64 GOFLAGS= go build -trimpath -buildvcs=false \
  -ldflags "-s -w -buildid=" -o "dist/passerelle-agent-windows-amd64.exe" .
(cd dist && sha256sum passerelle-agent-linux-amd64 passerelle-agent-linux-arm64 passerelle-agent-windows-amd64.exe) > dist/SHA256SUMS
if [ "${1:-}" = "--verifier" ]; then
  diff -u SHA256SUMS dist/SHA256SUMS && echo "✓ SHA256SUMS correspond au code"
else
  cp dist/SHA256SUMS SHA256SUMS
  echo "✓ dist/ construit, SHA256SUMS à jour :"
  cat SHA256SUMS
fi
