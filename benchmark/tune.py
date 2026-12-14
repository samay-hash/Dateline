"""Dev-only tuning of the graph retriever's article selection. No LLM calls.

    python -m benchmark.tune w_title 0.3,0.5 w_entity 0.5,0.8

Reports, on the dev split, how often the article ranked first for a slot is a gold article
("lead is gold") and how many gold articles and sentences end up quoted.
"""
import asyncio
import dataclasses
import itertools
import sys

from dateline.data import select
from dateline.graph_retrieve import GraphRetriever, Options


async def evaluate(retriever: GraphRetriever, options: Options, questions) -> dict:
    retriever.options = options
    out = {"lead_gold": 0, "leads": 0, "art": 0.0, "all_art": 0, "sent": 0.0, "all_sent": 0, "n": 0, "tokens": 0}
    by_type = {}
    for q in questions:
        if not q.evidence:
            continue
        r = await retriever.retrieve(q)
        gold = {e.article_id for e in q.evidence}
        leads = [a["id"] for a in r.trace["articles"] if a.get("rank", 0) == 0]
        text = "\n".join(r.passages)
        found = [e.fact in text for e in q.evidence]
        row = by_type.setdefault(q.type, {"n": 0, "all_art": 0, "all_sent": 0, "lead_gold": 0, "leads": 0})
        for d in (out, row):
            d["n"] += 1
            d["lead_gold"] += sum(a in gold for a in leads)
            d["leads"] += len(leads)
            d["all_art"] += gold <= set(r.article_ids)
            d["all_sent"] += all(found)
        out["art"] += len(gold & set(r.article_ids)) / len(gold)
        out["sent"] += sum(found) / len(found)
        out["tokens"] += len(text) // 4
    n = out["n"]
    line = (
        f"lead-is-gold {out['lead_gold'] / max(1, out['leads']):.3f} | gold articles {out['art'] / n:.3f} all {out['all_art'] / n:.3f} "
        f"| gold sentences {out['sent'] / n:.3f} all {out['all_sent'] / n:.3f} | ~tokens {out['tokens'] / n:.0f}"
    )
    types = " | ".join(
        f"{t.split('_')[0]}: lead {v['lead_gold'] / max(1, v['leads']):.2f} art {v['all_art'] / v['n']:.2f} sent {v['all_sent'] / v['n']:.2f}"
        for t, v in sorted(by_type.items())
    )
    return {"line": line, "types": types}


async def main() -> None:
    questions = select("dev")
    retriever = GraphRetriever(Options())
    await retriever.load()
    grid = [dict(zip(sys.argv[1::2], combo)) for combo in itertools.product(*[v.split(",") for v in sys.argv[2::2]])] or [{}]
    for overrides in grid:
        typed = {}
        for key, value in overrides.items():
            field = {f.name: f for f in dataclasses.fields(Options)}[key]
            kind = str(field.type)
            typed[key] = value == "True" if kind == "bool" else int(value) if kind == "int" else float(value) if kind == "float" else value
        result = await evaluate(retriever, Options(**typed), questions)
        print(f"{typed or 'defaults'}\n   {result['line']}\n   {result['types']}", flush=True)
    await retriever.close()


asyncio.run(main())
