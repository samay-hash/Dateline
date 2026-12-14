"""The passages every system reads.

Chunks are cut with SelfGraph's own `chunk_text`, the same function `insert.text` uses to
store source passages in the graph. So the vector baseline and the graph read identical
text, split by identical code; only the way passages are chosen differs.
"""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from functools import lru_cache

from selfgraph.extraction import chunk_text

from dateline.config import ARTIFACTS
from dateline.data import articles_by_id, load_articles


@dataclass(frozen=True)
class Passage:
    id: str  # art-0001#3
    article_id: str
    index: int
    text: str

    def render(self) -> str:
        """Passage text with the article's metadata block, as the official baseline renders it."""
        return f"{articles_by_id()[self.article_id].header()}\n\n{self.text}"


@lru_cache(maxsize=4)
def load_passages(max_tokens: int = 256, overlap_tokens: int = 25) -> list[Passage]:
    """Chunk every article, cached on disk. 256/25 is the official MultiHop-RAG baseline setting."""
    cache = ARTIFACTS / f"passages-{max_tokens}-{overlap_tokens}.json"
    if cache.exists():
        return [Passage(**row) for row in json.loads(cache.read_text(encoding="utf-8"))]
    passages = []
    for article in load_articles():
        for chunk in chunk_text(article.body, max_tokens=max_tokens, overlap_tokens=overlap_tokens):
            passages.append(Passage(f"{article.id}#{chunk.index}", article.id, chunk.index, chunk.text))
    ARTIFACTS.mkdir(parents=True, exist_ok=True)
    cache.write_text(json.dumps([asdict(p) for p in passages]))
    return passages


@lru_cache(maxsize=4)
def passages_by_article(max_tokens: int = 256, overlap_tokens: int = 25) -> dict[str, list[Passage]]:
    grouped: dict[str, list[Passage]] = {}
    for passage in load_passages(max_tokens, overlap_tokens):
        grouped.setdefault(passage.article_id, []).append(passage)
    return grouped
