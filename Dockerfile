# 15.0.2 · ArchGuard AI Linux image
#
#   docker build -t archguard-ai:0.13.0-rc.1 .
#   docker run --rm archguard-ai:0.13.0-rc.1 version
#   docker run --rm --user "$(id -u):$(id -g)" -v "$PWD:/work" archguard-ai:0.13.0-rc.1 check old-contract.json new-contract.json --consumers src
#
# The parsers of every language are in the image: the Go analyzer is compiled, the Node packages for TypeScript
# come from the lock file, a JDK serves Java, and the C#, Rust, API and migration parsers and the vault
# dependencies are installed from the pinned versions in requirements-*.txt. Base images are pinned by
# version tag, not yet by digest (known limitation D6).
FROM golang:1.27.5-bookworm AS go
WORKDIR /src
COPY go-producer/ go-producer/
RUN CGO_ENABLED=0 GOTOOLCHAIN=local go build -trimpath -o /out/archguard-go go-producer/main.go

FROM node:22-bookworm-slim AS node
WORKDIR /src
COPY package.json package-lock.json ./
RUN npm ci --ignore-scripts --no-audit --no-fund

FROM python:3.13-slim-bookworm
RUN apt-get update \
 && apt-get install -y --no-install-recommends git openjdk-17-jdk-headless \
 && rm -rf /var/lib/apt/lists/*
COPY --from=node /usr/local/bin/node /usr/local/bin/node
WORKDIR /opt/archguard
COPY . .
COPY --from=node /src/node_modules node_modules
COPY --from=go /out/archguard-go .ci-bin/archguard-go
RUN for part in security csharp rust api migrate sarif perf; do python tools/project.py "$part"; done \
 && pip install --no-cache-dir --no-deps -e . \
 && useradd --create-home --uid 10001 archguard \
 && mkdir -p lab-local /work && chown -R archguard lab-local /work \
 && git config --system --add safe.directory '*'
USER archguard
WORKDIR /work
ENTRYPOINT ["archguard"]
CMD ["--help"]
