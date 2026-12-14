"""The vector RAG baseline: dense embeddings over passages, cosine top-k.

Follows the official MultiHop-RAG baseline (simple_retrieval.py): 256-token chunks with a
25-token overlap, the article's title, source and publication time embedded with each
chunk, and the top 10 chunks passed to the LLM. `hybrid_search` adds BM25 with reciprocal
rank fusion, the stronger variant the benchmark repository also ships.
"""

from __future__ import annotations

import sys
from functools import lru_cache
from pathlib import Path

import numpy as np

from dateline.bm25 import BM25
from dateline.config import ARTIFACTS, EMBED_MODEL

from .chunks import Passage, load_passages

BGE_QUERY_INSTRUCTION = "Represent this sentence for searching relevant passages: "


@lru_cache(maxsize=1)
def _embedder():
    from fastembed import TextEmbedding

    return TextEmbedding(EMBED_MODEL, cache_dir=str(ARTIFACTS / "fastembed"), threads=4)


def embed_documents(texts: list[str], batch_size: int = 8, block: int = 256, partial: Path | None = None) -> np.ndarray:
    """Embed in blocks, saving after each one so an interrupted build resumes where it stopped."""
    done = np.load(partial) if partial is not None and partial.exists() else None
    blocks = [done] if done is not None else []
    start = 0 if done is None else done.shape[0]
    for begin in range(start, len(texts), block):
        vectors = np.array(list(_embedder().embed(texts[begin : begin + block], batch_size=batch_size)), dtype=np.float32)
        blocks.append(vectors / np.linalg.norm(vectors, axis=1, keepdims=True))
        if partial is not None:
            np.save(partial, np.concatenate(blocks))
        print(f"  embedded {min(begin + block, len(texts))}/{len(texts)} passages", file=sys.stderr, flush=True)
    return np.concatenate(blocks)


def embed_query(text: str) -> np.ndarray:
    vector = np.array(next(iter(_embedder().embed([BGE_QUERY_INSTRUCTION + text]))), dtype=np.float32)
    return vector / np.linalg.norm(vector)


class VectorIndex:
    """All passages of one chunking, embedded once and cached on disk."""

    def __init__(self, max_tokens: int = 256, overlap_tokens: int = 25):
        self.passages: list[Passage] = load_passages(max_tokens, overlap_tokens)
        name = EMBED_MODEL.split("/")[-1]
        cache = ARTIFACTS / f"vectors-{name}-{max_tokens}-{overlap_tokens}.npy"
        if cache.exists():
            self.matrix = np.load(cache)
        else:
            partial = cache.with_name(cache.stem + ".partial.npy")
            self.matrix = embed_documents([p.render() for p in self.passages], partial=partial)
            np.save(cache, self.matrix)
            partial.unlink(missing_ok=True)
        assert self.matrix.shape[0] == len(self.passages)
        self._bm25: BM25 | None = None
        self._query_cache: dict[str, np.ndarray] = {}

    @property
    def bm25(self) -> BM25:
        if self._bm25 is None:
            self._bm25 = BM25([p.render() for p in self.passages])
        return self._bm25

    def query_vector(self, query: str) -> np.ndarray:
        if query not in self._query_cache:
            self._query_cache[query] = embed_query(query)
        return self._query_cache[query]

    def dense_scores(self, query: str) -> np.ndarray:
        return self.matrix @ self.query_vector(query)

    def search(self, query: str, k: int = 10) -> list[Passage]:
        scores = self.dense_scores(query)
        order = np.argsort(-scores, kind="stable")[:k]
        return [self.passages[int(i)] for i in order]

    def hybrid_search(self, query: str, k: int = 10, pool: int = 50, rrf_k: int = 60) -> list[Passage]:
        dense = np.argsort(-self.dense_scores(query), kind="stable")[:pool]
        sparse = [i for i, _ in self.bm25.top(query, pool)]
        fused: dict[int, float] = {}
        for ranking in (dense, sparse):
            for rank, i in enumerate(ranking):
                fused[int(i)] = fused.get(int(i), 0.0) + 1.0 / (rrf_k + rank + 1)
        order = sorted(fused, key=lambda i: (-fused[i], i))[:k]
        return [self.passages[i] for i in order]


@lru_cache(maxsize=2)
def get_index(max_tokens: int = 256, overlap_tokens: int = 25) -> VectorIndex:
    return VectorIndex(max_tokens, overlap_tokens)
