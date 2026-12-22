# 1. L'agent du panel (passerelle/agent, en Go), construit pour les LXC amd64 et arm64, et pour Windows (logiciel PC).
#    Construction reproductible : mêmes octets que ./construire.sh, donc mêmes empreintes que SHA256SUMS
#    (l'agent refuse un binaire dont l'empreinte n'est pas publiée sur GitHub).
FROM golang:1.24.7-alpine AS construction-agent
WORKDIR /src
COPY --from=agent . .
# Le cache de Go est gardé d'une construction à l'autre (BuildKit) : quand l'agent change, seule la
# partie changée se recompile (mêmes octets : -trimpath et -buildid= rendent la sortie indépendante du cache).
RUN --mount=type=cache,target=/root/.cache/go-build --mount=type=cache,target=/go/pkg/mod \
    mkdir -p /out && for arch in amd64 arm64; do \
      CGO_ENABLED=0 GOOS=linux GOARCH=$arch GOFLAGS= GOTOOLCHAIN=local go build -trimpath -buildvcs=false \
        -ldflags "-s -w -buildid=" -o /out/passerelle-agent-linux-$arch . ; \
    done && \
    CGO_ENABLED=0 GOOS=windows GOARCH=amd64 GOFLAGS= GOTOOLCHAIN=local go build -trimpath -buildvcs=false \
      -ldflags "-s -w -buildid=" -o /out/passerelle-agent-windows-amd64.exe . && \
    cp VERSION SHA256SUMS /out/ && \
    (cd /out && sha256sum -c SHA256SUMS || echo "ATTENTION : agent différent de SHA256SUMS (lancer agent/construire.sh)")

# 2. Le hub.
FROM python:3.13-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1
WORKDIR /app
COPY requirements.txt .
RUN pip install -r requirements.txt && useradd -r -u 1000 -m hub && mkdir -p /data && chown hub /data
COPY hub ./hub
COPY --from=construction-agent /out /app/agent
COPY --from=kits . /app/kits
USER hub
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --retries=3 CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/sante', timeout=4)"
# 8 fils par processus : un appel lent (Authentik, BotPanel) n'arrête pas les autres pages.
CMD ["gunicorn", "-b", "0.0.0.0:8000", "-w", "2", "--threads", "8", "--access-logfile", "-", "hub:create_app()"]
