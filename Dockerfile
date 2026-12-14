# Dateline in one container: a HydraDB node on the prebuilt news graph, and the web app.
# Works as a Hugging Face Docker Space (port 7860, uid 1000) and on any Docker host.
# The base image is Ubuntu 24.04, where uid 1000 already exists (user `ubuntu`); we run as it.
#
#   make hydradb graph          # build the graph (no LLM cost), then stop writes
#   make store-archive          # writes deploy/store.tar.gz from the local HydraDB data
#   docker build -t dateline . && docker run -p 7860:7860 -e ANTHROPIC_API_KEY=... dateline
# Pinned to the HydraDB build the graph archive was written with (ghcr.io/hydra-db/hydradb:latest on 2026-11-20).
FROM ghcr.io/hydra-db/hydradb@sha256:6edb164cfe06015443bbc67003c68ee5e04e42b2d4f088779867ff1654b9bc0b

USER root
RUN apt-get update \
 && apt-get install -y --no-install-recommends python3 python3-venv ca-certificates curl \
 && rm -rf /var/lib/apt/lists/* \
 && mkdir -p /home/app \
 && python3 -m venv /opt/venv

WORKDIR /home/app/src
COPY pyproject.toml ./
COPY dateline ./dateline
RUN /opt/venv/bin/pip install --no-cache-dir .

# The graph: HydraDB's data directory, built once with `make graph` and archived.
COPY deploy/store.tar.gz /tmp/store.tar.gz
RUN mkdir -p /home/app/data/store /home/app/data/cache \
 && tar -xzf /tmp/store.tar.gz -C /home/app/data/store \
 && rm /tmp/store.tar.gz \
 && chown -R 1000:1000 /home/app
COPY --chown=1000:1000 deploy/start.sh /home/app/start.sh
COPY --chown=1000:1000 benchmark/results/summary.json /home/app/src/results/summary.json

USER 1000
ENV HOME=/home/app DATELINE_DATA=/home/app/data DATELINE_RESULTS=/home/app/src/results PORT=7860
EXPOSE 7860
ENTRYPOINT ["/home/app/start.sh"]
