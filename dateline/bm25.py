"""A small Okapi BM25 over passages, used by the hybrid baseline and for ranking inside articles."""

from __future__ import annotations

import math
import re
from collections import Counter

import numpy as np

_WORD = re.compile(r"[a-z0-9]+(?:'[a-z]+)?")
STOPWORDS = frozenset(
    """a an and are as at be been but by for from had has have he her his i if in into is it its of on or
    that the their them they this to was were which who will with would you your not no do does did than then
    there these those what when where whom why how about after before between both during each other some such
    also can could may might should over under again further once here all any more most very s t just""".split()
)


def tokenize(text: str) -> list[str]:
    return [w for w in _WORD.findall(text.lower()) if w not in STOPWORDS]


class BM25:
    def __init__(self, texts: list[str], k1: float = 1.5, b: float = 0.75):
        self.k1, self.b = k1, b
        docs = [Counter(tokenize(t)) for t in texts]
        self.n = len(docs)
        self.lengths = np.array([sum(d.values()) for d in docs], dtype=np.float32)
        self.avg_len = float(self.lengths.mean()) if self.n else 0.0
        postings: dict[str, tuple[list[int], list[int]]] = {}
        for i, doc in enumerate(docs):
            for term, tf in doc.items():
                ids, tfs = postings.setdefault(term, ([], []))
                ids.append(i)
                tfs.append(tf)
        self.postings = {
            term: (np.array(ids, dtype=np.int32), np.array(tfs, dtype=np.float32)) for term, (ids, tfs) in postings.items()
        }
        self.idf = {
            term: math.log(1 + (self.n - len(ids) + 0.5) / (len(ids) + 0.5)) for term, (ids, _) in self.postings.items()
        }

    def scores(self, query: str) -> np.ndarray:
        out = np.zeros(self.n, dtype=np.float32)
        for term in set(tokenize(query)):
            hit = self.postings.get(term)
            if hit is None:
                continue
            ids, tfs = hit
            norm = tfs + self.k1 * (1 - self.b + self.b * self.lengths[ids] / self.avg_len)
            out[ids] += self.idf[term] * tfs * (self.k1 + 1) / norm
        return out

    def weighted_scores(self, weights: dict[str, float]) -> np.ndarray:
        """BM25 where each query term carries its own weight (terms are already tokenized)."""
        out = np.zeros(self.n, dtype=np.float32)
        for term, weight in weights.items():
            hit = self.postings.get(term)
            if hit is None or weight <= 0:
                continue
            ids, tfs = hit
            norm = tfs + self.k1 * (1 - self.b + self.b * self.lengths[ids] / self.avg_len)
            out[ids] += weight * self.idf[term] * tfs * (self.k1 + 1) / norm
        return out

    def top(self, query: str, k: int, allowed: np.ndarray | None = None) -> list[tuple[int, float]]:
        scores = self.scores(query)
        if allowed is not None:
            mask = np.full(self.n, -np.inf, dtype=np.float32)
            mask[allowed] = 0.0
            scores = scores + mask
        k = min(k, self.n)
        order = np.argpartition(-scores, k - 1)[:k]
        order = order[np.argsort(-scores[order], kind="stable")]
        return [(int(i), float(scores[i])) for i in order if np.isfinite(scores[i]) and scores[i] > 0]
