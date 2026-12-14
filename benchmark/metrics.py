"""Scoring. The official MultiHop-RAG metric, a stricter one, and bootstrap intervals.

`official_correct` reproduces qa_evaluate.py from the MultiHop-RAG repository word for
word, so our numbers line up with published ones. It is lenient: any shared word counts,
so "Sam Altman" scores as correct against "Sam Bankman-Fried". `strict_correct` closes that
hole, and we report both.
"""

from __future__ import annotations

import random
import re
import string
from collections.abc import Sequence

_ANSWER_RE = re.compile(r'The answer to the question is "(.*?)"')


def extract_answer(text: str) -> str:
    match = _ANSWER_RE.search(text)
    return match.group(1) if match else text


def official_correct(prediction: str, gold: str) -> bool:
    """qa_evaluate.py: lowercase, split on whitespace, correct when any word is shared."""
    prediction = extract_answer(prediction)
    return bool(set(prediction.lower().split()).intersection(gold.lower().split()))


_PUNCT = str.maketrans({c: " " for c in string.punctuation})
_YES = {"yes", "true", "agree", "agreement", "consistent", "similar", "same", "aligned", "align"}
_NO = {"no", "false", "disagree", "disagreement", "inconsistent", "different", "differ", "contradictory"}


_ARTICLES = {"a", "an", "the"}


def _tokens(text: str) -> list[str]:
    """Lowercase, punctuation and articles removed, as in the usual SQuAD-style normalisation."""
    return [w for w in text.lower().translate(_PUNCT).split() if w not in _ARTICLES]


def strict_correct(prediction: str, gold: str) -> bool:
    """Every gold word must appear, and a yes/no answer must not also carry the opposite.

    Gold answers in this benchmark are one of: a yes/no style word, "Insufficient
    information.", or a short entity name. Requiring all gold words removes the partial
    name matches the official metric lets through.
    """
    pred = _tokens(extract_answer(prediction))
    want = _tokens(gold)
    if not pred or not want:
        return False
    if not set(want) <= set(pred):
        return False
    gold_set = set(want)
    if gold_set & _YES and set(pred) & _NO:
        return False
    if gold_set & _NO and set(pred) & _YES:
        return False
    return True


def bootstrap_ci(values: Sequence[float], *, n: int = 2000, seed: int = 7) -> tuple[float, float]:
    """95% percentile interval of the mean, resampling questions with replacement."""
    if not values:
        return (0.0, 0.0)
    rng = random.Random(seed)
    size = len(values)
    means = sorted(sum(values[rng.randrange(size)] for _ in range(size)) / size for _ in range(n))
    return (means[int(0.025 * n)], means[int(0.975 * n) - 1])


def paired_diff(a: Sequence[float], b: Sequence[float], *, n: int = 2000, seed: int = 7) -> dict:
    """Paired comparison of system `a` against baseline `b` on the same questions."""
    assert len(a) == len(b)
    diffs = [x - y for x, y in zip(a, b)]
    low, high = bootstrap_ci(diffs, n=n, seed=seed)
    return {
        "questions": len(diffs),
        "better": sum(d > 0 for d in diffs),
        "worse": sum(d < 0 for d in diffs),
        "tied": sum(d == 0 for d in diffs),
        "diff": sum(diffs) / len(diffs) if diffs else 0.0,
        "ci": (low, high),
    }


def percentile(values: Sequence[float], p: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    return ordered[min(len(ordered) - 1, int(round(p * (len(ordered) - 1))))]
