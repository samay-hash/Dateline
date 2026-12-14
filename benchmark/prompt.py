"""The answer prompt every benchmarked system uses.

It is the official MultiHop-RAG answer prompt (qa_llama.py). We add one sentence, the last:
the official scorer splits on whitespace, so it counts "Yes." or "**Yes**" as wrong against
"Yes". Asking for a bare answer removes that noise for all systems alike.

The app does not use this prompt: it asks for an explained answer with citations. The
passages it reads come from the same retriever.
"""

from __future__ import annotations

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
