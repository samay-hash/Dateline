PY := .venv/bin/python -I
SPLIT ?= test
SYSTEMS ?= vector,vector-k18,hybrid,bm25,oracle,graph,graph-nonet,graph-resolve
# The answer model, the same for every system: claude-haiku-5-5 (cheap) or claude-opus-5-5 (most accurate).
MODEL ?= claude-haiku-5-5
export DATELINE_MODEL := $(MODEL)
HYDRADB_IMAGE ?= ghcr.io/hydra-db/hydradb:latest

.PHONY: help setup data hydradb hydradb-stop graph graph-extract repair-report index app eval eval-quick eval-dev report retrieval-check store-archive docker space

help:
	@echo "The product"
	@echo "  make setup            create .venv and install dependencies"
	@echo "  make data             download the news archive (MultiHop-RAG: 609 articles, 2,556 questions) and verify checksums"
	@echo "  make hydradb          start a local HydraDB node in Docker"
	@echo "  make graph            build the news graph in HydraDB from the saved SelfGraph extractions (no LLM cost, about 20 minutes)"
	@echo "  make graph-extract    build it from scratch, running SelfGraph's LLM extraction on every article"
	@echo "  make repair-report    show what the entity repair changes in the saved extractions"
	@echo "  make app              run the Dateline web app on http://127.0.0.1:8000"
	@echo "The benchmark (see benchmark/README.md)"
	@echo "  make index            embed the passages for the vector baseline"
	@echo "  make eval             rerun every number: answer the test split with each system, then print the report."
	@echo "                        Haiku by default (about 10 dollars). MODEL=claude-opus-5-5 SYSTEMS=vector,graph-resolve"
	@echo "                        reruns the most-accurate tier (about 112 dollars). Answers go to benchmark/results/rerun-*,"
	@echo "                        so the committed answers stay as they are"
	@echo "  make eval-quick       the same on the first 100 test questions"
	@echo "  make report           re-score the committed answers without calling the LLM"
	@echo "  make retrieval-check  rerun retrieval only (no LLM) and compare it with the committed answers"

setup:
	uv venv --python 3.12 .venv
	uv pip install --python .venv/bin/python -e ".[eval]"

data:
	mkdir -p data/multihop-rag
	curl -sSL -o data/multihop-rag/MultiHopRAG.json https://huggingface.co/datasets/yixuantt/MultiHopRAG/resolve/main/MultiHopRAG.json
	curl -sSL -o data/multihop-rag/corpus.json https://huggingface.co/datasets/yixuantt/MultiHopRAG/resolve/main/corpus.json
	cd data/multihop-rag && shasum -a 256 -c ../../checksums.txt

hydradb:
	mkdir -p .hydradb/store
	test -f .hydradb/auth-token || (python3 -c "import secrets; print(secrets.token_urlsafe(32))" > .hydradb/auth-token && chmod 600 .hydradb/auth-token)
	docker run -d --name dateline-hydradb \
	  -p 127.0.0.1:7687:7687 -p 127.0.0.1:8443:8443 -p 127.0.0.1:9090:9090 \
	  -v "$(CURDIR)/.hydradb/store:/data" \
	  -v "$(CURDIR)/.hydradb/auth-token:/run/secrets/auth-token:ro" \
	  -e CLOUD_PROVIDER=local -e LOCAL_PATH=/data \
	  -e GRAPH_NAMESPACE=default -e GRAPH_ID=default \
	  -e GRAPH_CELL_ID=cell-0 -e GRAPH_CELLS=cell-0 -e GRAPH_NODE_ID=node-0 \
	  -e GRAPH_ADVERTISED_BOLT_ADDR=127.0.0.1:7687 \
	  -e GRAPH_BOLT_NODE_ADDRESSES=node-0=127.0.0.1:7687 \
	  -e GRAPH_AUTH_TOKEN_FILE=/run/secrets/auth-token -e GRAPH_ALLOW_PLAINTEXT=true \
	  -e GRAPH_WAL_FLUSH_INTERVAL_MS=1 \
	  -e GRAPH_DATA_CACHE_BYTES=1610612736 -e GRAPH_SLATE_DB_CACHE_BYTES=536870912 \
	  -e GRAPH_MAX_QUERY_RUNTIME_MS=240000 \
	  $(HYDRADB_IMAGE)
	@for i in 1 2 3 4 5 6 7 8 9 10 11 12 13 14 15; do curl -fsS -m 3 http://127.0.0.1:9090/readyz >/dev/null 2>&1 && echo "HydraDB ready" && exit 0; sleep 2; done; echo "HydraDB did not become ready"; exit 1

hydradb-stop:
	docker stop dateline-hydradb && docker rm dateline-hydradb

graph:
	$(PY) -m dateline.graph_build --from-cache

graph-extract:
	$(PY) -m dateline.graph_build

repair-report:
	$(PY) -m dateline.repair

app:
	.venv/bin/uvicorn dateline.app.server:app --host 127.0.0.1 --port 8000

index:
	$(PY) -c "from benchmark.vector import get_index; print(get_index().matrix.shape)"

eval:
	$(PY) -m benchmark.eval --systems $(SYSTEMS) --split $(SPLIT) --run rerun-$(SPLIT)-$(MODEL) --fresh

eval-quick:
	$(PY) -m benchmark.eval --systems $(SYSTEMS) --split $(SPLIT) --limit 100 --run quick --fresh

eval-dev:
	$(PY) -m benchmark.eval --systems $(SYSTEMS) --split dev --run rerun-dev-$(MODEL) --fresh

report:
	$(PY) -m benchmark.eval --systems $(SYSTEMS) --split $(SPLIT) --report-only

# Retrieval makes no model call for these systems, so it must match the committed answers exactly.
retrieval-check:
	$(PY) -m benchmark.check --systems graph,graph-nonet,bm25 --split $(SPLIT)

# Archive the local HydraDB data directory for the Docker image (stop writes first).
store-archive:
	tar -czf deploy/store.tar.gz -C .hydradb/store .
	@ls -lh deploy/store.tar.gz

docker:
	docker build -t dateline .

# Assemble the files a Hugging Face Docker Space needs into deploy/space/.
# Then: hf upload <user>/dateline deploy/space . --repo-type space
space: store-archive
	rm -rf deploy/space && mkdir -p deploy/space/deploy deploy/space/benchmark/results
	cp Dockerfile pyproject.toml .dockerignore deploy/space/
	cp -R dateline deploy/space/dateline
	find deploy/space/dateline -name __pycache__ -type d -prune -exec rm -rf {} +
	cp deploy/start.sh deploy/store.tar.gz deploy/space/deploy/
	cp benchmark/results/summary.json deploy/space/benchmark/results/
	cp deploy/space_README.md deploy/space/README.md
	@du -sh deploy/space
