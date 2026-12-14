"""Paths, model names and prices. Everything an experiment depends on is named here."""

from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env")

DATA_DIR = ROOT / "data" / "multihop-rag"
# The archive: a JSON list of reports, each with title, source, published_at, url and body.
# Point DATELINE_CORPUS at your own feed (and DATELINE_NAMESPACE at a new name) to build a graph from it.
CORPUS_PATH = Path(os.environ.get("DATELINE_CORPUS", DATA_DIR / "corpus.json"))
QUERIES_PATH = DATA_DIR / "MultiHopRAG.json"
ARTIFACTS = ROOT / "artifacts"  # rebuilt indexes and caches, never committed
RESULTS = Path(os.environ.get("DATELINE_RESULTS", ROOT / "benchmark" / "results"))  # predictions and reports, committed

# One LLM for every system under test, so the retriever is the only variable.
MODEL = os.environ.get("DATELINE_MODEL", "claude-haiku-5-5")
EFFORT = os.environ.get("DATELINE_EFFORT", "low")
MAX_TOKENS = int(os.environ.get("DATELINE_MAX_TOKENS", "8000"))  # thinking counts toward this
CONCURRENCY = int(os.environ.get("DATELINE_CONCURRENCY", "8"))

# USD per million tokens (input, output). Used only to report cost per question.
PRICES = {
    "claude-haiku-5-5": (0.10, 0.50),
    "claude-sonnet-5-5": (2.00, 10.00),
    "claude-opus-5-5": (4.00, 20.00),
}

EMBED_MODEL = os.environ.get("DATELINE_EMBED_MODEL", "BAAI/bge-base-en-v1.5")

# HydraDB (self-hosted) connection, read by SelfGraph.
HYDRADB_URI = os.environ.get("HYDRADB_URI", "bolt://127.0.0.1:7687")
HYDRADB_TOKEN_FILE = Path(os.environ.get("HYDRADB_TOKEN_FILE", ROOT / ".hydradb" / "auth-token"))
NAMESPACE = os.environ.get("DATELINE_NAMESPACE", "news")
# SelfGraph's extraction of every article, saved so the graph rebuilds without paying for the LLM again.
EXTRACTION_DIR = ROOT / "graph_cache" / ("extraction" if NAMESPACE == "news" else f"extraction-{NAMESPACE}")


def hydradb_token() -> str:
    token = os.environ.get("HYDRADB_TOKEN")
    if token:
        return token.strip()
    return HYDRADB_TOKEN_FILE.read_text(encoding="utf-8").strip()


def cost_usd(model: str, input_tokens: int, output_tokens: int) -> float:
    price_in, price_out = PRICES.get(model, (0.0, 0.0))
    return (input_tokens * price_in + output_tokens * price_out) / 1_000_000
