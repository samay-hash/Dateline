"""The systems under test. Each turns a question into the passages the LLM will read.

Every system feeds the same LLM through the same prompt (`llm.build_answer_prompt`), so a
difference in accuracy comes from retrieval alone.
"""

from __future__ import annotations

import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field

from .data import Question, articles_by_id


@dataclass
class Retrieval:
    passages: list[str]  # rendered text, in the order the LLM reads it
    passage_ids: list[str] = field(default_factory=list)
    article_ids: list[str] = field(default_factory=list)
    seconds: float = 0.0
    # Set when the system can answer without the LLM (the graph proves the question
    # names something the corpus does not hold).
    direct_answer: str | None = None
    trace: dict = field(default_factory=dict)  # path and graph records, shown in the app


Retriever = Callable[[Question], Awaitable[Retrieval]]


def _timed(fn: Callable[[Question], Retrieval]) -> Retriever:
    async def run(question: Question) -> Retrieval:
        started = time.perf_counter()
        result = fn(question)
        result.seconds = time.perf_counter() - started
        return result

    return run


def vector_system(k: int = 10, max_tokens: int = 256, overlap_tokens: int = 25) -> Retriever:
    """Official MultiHop-RAG baseline: dense top-k over 256-token chunks with metadata."""
    from .vector import get_index

    index = get_index(max_tokens, overlap_tokens)

    def retrieve(question: Question) -> Retrieval:
        hits = index.search(question.query, k)
        return Retrieval([p.render() for p in hits], [p.id for p in hits], [p.article_id for p in hits])

    return _timed(retrieve)


def hybrid_system(k: int = 10, max_tokens: int = 256, overlap_tokens: int = 25) -> Retriever:
    """Stronger baseline: dense + BM25 fused with reciprocal rank fusion."""
    from .vector import get_index

    index = get_index(max_tokens, overlap_tokens)

    def retrieve(question: Question) -> Retrieval:
        hits = index.hybrid_search(question.query, k)
        return Retrieval([p.render() for p in hits], [p.id for p in hits], [p.article_id for p in hits])

    return _timed(retrieve)


def bm25_system(k: int = 10, max_tokens: int = 256, overlap_tokens: int = 25) -> Retriever:
    """Keyword baseline: BM25 top-k over the same chunks, no embeddings."""
    from .bm25 import BM25
    from .chunks import load_passages

    passages = load_passages(max_tokens, overlap_tokens)
    index = BM25([p.render() for p in passages])

    def retrieve(question: Question) -> Retrieval:
        hits = [passages[i] for i, _ in index.top(question.query, k)]
        return Retrieval([p.render() for p in hits], [p.id for p in hits], [p.article_id for p in hits])

    return _timed(retrieve)


def oracle_system() -> Retriever:
    """Upper bound: the gold evidence sentences, with their article metadata."""

    def retrieve(question: Question) -> Retrieval:
        articles = articles_by_id()
        passages = [f"{articles[e.article_id].header()}\n\n{e.fact}" for e in question.evidence]
        return Retrieval(passages, [], [e.article_id for e in question.evidence])

    return _timed(retrieve)


def build(name: str) -> Retriever:
    if name == "vector":
        return vector_system()
    if name.startswith("vector-k"):
        # Same baseline with more passages, e.g. vector-k18 reads about as many tokens as Dateline.
        return vector_system(k=int(name.removeprefix("vector-k")))
    if name == "hybrid":
        return hybrid_system()
    if name == "bm25":
        return bm25_system()
    if name == "oracle":
        return oracle_system()
    if name.startswith("graph"):
        from .graph_retrieve import graph_system

        return graph_system(name)
    raise ValueError(f"unknown system: {name}")
