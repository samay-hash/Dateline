"""MultiHop-RAG loading, stable article ids, and the dev/test split.

MultiHop-RAG ships as one evaluation set with no train or dev portion. To keep tuning
honest we carve out a fixed dev fifth by hashing the question text, tune only on it, and
report the untouched remainder ("test") as the headline, with the full set alongside for
comparison with published numbers.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from functools import lru_cache

from .config import CORPUS_PATH, QUERIES_PATH

QUESTION_TYPES = ("inference_query", "comparison_query", "temporal_query", "null_query")


@dataclass(frozen=True)
class Article:
    id: str  # art-0001 ... in corpus order
    title: str
    author: str
    source: str
    published_at: str  # ISO 8601 with offset
    category: str
    url: str
    body: str

    @property
    def date(self) -> str:
        return self.published_at[:10]

    def header(self) -> str:
        """The metadata block the official baseline gives the LLM with every chunk."""
        return f"title: {self.title}\nsource: {self.source}\npublished_at: {self.published_at}"


@dataclass(frozen=True)
class Evidence:
    article_id: str
    fact: str


@dataclass(frozen=True)
class Question:
    id: str  # q-<first 10 hex of sha256(query)>
    query: str
    answer: str
    type: str
    evidence: tuple[Evidence, ...] = field(default_factory=tuple)

    @property
    def split(self) -> str:
        return "dev" if int(hashlib.sha256(self.query.encode()).hexdigest(), 16) % 5 == 0 else "test"


@lru_cache(maxsize=1)
def load_articles() -> list[Article]:
    rows = json.loads(CORPUS_PATH.read_text(encoding="utf-8"))
    return [
        Article(
            id=f"art-{i + 1:04d}",
            title=row["title"],
            author=row.get("author") or "",
            source=row["source"],
            published_at=row["published_at"],
            category=row.get("category") or "",
            url=row["url"],
            body=row["body"],
        )
        for i, row in enumerate(rows)
    ]


@lru_cache(maxsize=1)
def articles_by_id() -> dict[str, Article]:
    return {a.id: a for a in load_articles()}


@lru_cache(maxsize=1)
def load_questions() -> list[Question]:
    by_url = {a.url: a.id for a in load_articles()}
    out = []
    for row in json.loads(QUERIES_PATH.read_text(encoding="utf-8")):
        qid = "q-" + hashlib.sha256(row["query"].encode()).hexdigest()[:10]
        evidence = tuple(Evidence(by_url[e["url"]], e["fact"]) for e in row["evidence_list"])
        out.append(Question(qid, row["query"], row["answer"], row["question_type"], evidence))
    ids = [q.id for q in out]
    assert len(ids) == len(set(ids)), "question ids collide"
    return out


def select(split: str = "test", limit: int | None = None) -> list[Question]:
    """Questions of a split ('dev', 'test' or 'all'), optionally the first `limit` in file order."""
    qs = load_questions()
    if split != "all":
        qs = [q for q in qs if q.split == split]
    return qs[:limit] if limit else qs
