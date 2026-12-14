"""What a retriever hands back: the passages the model will read, and how they were found."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field

from .data import Question


@dataclass
class Retrieval:
    passages: list[str]  # rendered text, in the order the LLM reads it
    passage_ids: list[str] = field(default_factory=list)
    article_ids: list[str] = field(default_factory=list)  # one per passage, the graph records aside
    seconds: float = 0.0
    trace: dict = field(default_factory=dict)  # the path through the graph, shown in the app


Retriever = Callable[[Question], Awaitable[Retrieval]]
