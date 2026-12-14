"""One Claude call path shared by every system, with token, cost and latency accounting."""

from __future__ import annotations

import time
from dataclasses import dataclass

import anthropic

from . import config

# The official MultiHop-RAG answer prompt (qa_llama.py), the same for every system. We add
# one sentence, the last: the official scorer splits on whitespace, so it counts "Yes." or
# "**Yes**" as wrong against "Yes". Asking for a bare answer removes that noise for all systems.
ANSWER_PREFIX = (
    "Below is a question followed by some context from different sources. "
    "Please answer the question based on the context. The answer to the "
    "question is a word or entity. If the provided information is "
    "insufficient to answer the question, respond 'Insufficient Information'. "
    "Answer directly without explanation. "
    "Write only the answer, with no punctuation and no formatting."
)
CONTEXT_SEPARATOR = "\n\n--------------\n\n"


def build_answer_prompt(query: str, passages: list[str]) -> str:
    return f"{ANSWER_PREFIX}\n\nQuestion: {query}\n\nContext:\n\n{CONTEXT_SEPARATOR.join(passages)}"


@dataclass
class LLMResult:
    text: str
    input_tokens: int
    output_tokens: int
    seconds: float
    stop_reason: str | None

    @property
    def cost_usd(self) -> float:
        return config.cost_usd(config.MODEL, self.input_tokens, self.output_tokens)


_client: anthropic.AsyncAnthropic | None = None


def client() -> anthropic.AsyncAnthropic:
    global _client
    if _client is None:
        _client = anthropic.AsyncAnthropic(max_retries=6, timeout=120.0)
    return _client


async def complete(prompt: str, *, system: str | None = None, max_tokens: int | None = None) -> LLMResult:
    """Send one user message and return the text with its usage.

    Thinking is left adaptive (the model default) and depth is set with `effort`. No
    sampling parameters are sent: current Claude models reject non-default values.
    """
    kwargs = {
        "model": config.MODEL,
        "max_tokens": max_tokens or config.MAX_TOKENS,
        "output_config": {"effort": config.EFFORT},
        "messages": [{"role": "user", "content": prompt}],
    }
    if system:
        kwargs["system"] = system
    started = time.perf_counter()
    message = await client().messages.create(**kwargs)
    seconds = time.perf_counter() - started
    # A response can start with thinking blocks, so read text blocks by type.
    text = "".join(block.text for block in message.content if block.type == "text").strip()
    return LLMResult(
        text=text,
        input_tokens=message.usage.input_tokens,
        output_tokens=message.usage.output_tokens,
        seconds=seconds,
        stop_reason=message.stop_reason,
    )
