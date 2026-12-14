"""Run systems on MultiHop-RAG and report accuracy, cost and latency per question.

    python -m benchmark.eval --systems vector,hybrid,graph --split test
    python -m benchmark.eval --systems vector,graph --split dev --limit 100
    python -m benchmark.eval --report-only --split test        # re-score stored answers, no LLM calls
    python -m benchmark.eval --retrieve-only --systems graph   # retrieval metrics only, no LLM calls

Each answered question is appended to benchmark/results/<run>/<system>.jsonl as it finishes, so
an interrupted run resumes where it stopped. `--fresh` discards that run's stored answers first.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
import time
from collections import defaultdict
from pathlib import Path

from dateline import config, llm
from dateline.data import QUESTION_TYPES, Question, select

from . import metrics, systems
from .prompt import build_answer_prompt

INSUFFICIENT = "Insufficient information."


def evidence_stats(question: Question, passages: list[str]) -> tuple[float | None, bool | None]:
    """Share of gold evidence sentences present in the retrieved text, and whether all are."""
    if not question.evidence:
        return None, None
    found = [any(e.fact in p for p in passages) for e in question.evidence]
    return sum(found) / len(found), all(found)


async def answer_one(name: str, retriever: systems.Retriever, question: Question, retrieve_only: bool) -> dict:
    retrieval = await retriever(question)
    recall, complete = evidence_stats(question, retrieval.passages)
    record = {
        "id": question.id,
        "type": question.type,
        "split": question.split,
        "system": name,
        "gold": question.answer,
        "passage_ids": retrieval.passage_ids,
        "article_ids": sorted(set(retrieval.article_ids)),
        "evidence_recall": recall,
        "evidence_complete": complete,
        "gold_articles": sorted({e.article_id for e in question.evidence}),
        "retrieval_s": round(retrieval.seconds, 4),
        "trace": retrieval.trace,
    }
    if retrieve_only:
        return record
    result = await llm.complete(build_answer_prompt(question.query, retrieval.passages))
    prediction, in_tok, out_tok, llm_s, stop = (
        result.text,
        result.input_tokens,
        result.output_tokens,
        result.seconds,
        result.stop_reason,
    )
    extra_in = retrieval.trace.get("llm_input_tokens", 0)
    extra_out = retrieval.trace.get("llm_output_tokens", 0)
    record.update(
        prediction=prediction,
        official=metrics.official_correct(prediction, question.answer),
        strict=metrics.strict_correct(prediction, question.answer),
        input_tokens=in_tok + extra_in,
        output_tokens=out_tok + extra_out,
        cost_usd=config.cost_usd(config.MODEL, in_tok + extra_in, out_tok + extra_out),
        llm_s=round(llm_s, 4),
        total_s=round(retrieval.seconds + llm_s, 4),
        stop_reason=stop,
        model=config.MODEL,
        effort=config.EFFORT,
    )
    return record


async def run_system(name: str, questions: list[Question], out: Path, retrieve_only: bool) -> list[dict]:
    done: dict[str, dict] = {}
    if out.exists():
        for line in out.read_text(encoding="utf-8").splitlines():
            row = json.loads(line)
            done[row["id"]] = row
    todo = [q for q in questions if q.id not in done]
    if todo:
        retriever = systems.build(name)
        gate = asyncio.Semaphore(config.CONCURRENCY)
        started = time.perf_counter()
        finished = 0
        with out.open("a", encoding="utf-8") as sink:

            async def work(question: Question) -> None:
                nonlocal finished
                async with gate:
                    try:
                        record = await answer_one(name, retriever, question, retrieve_only)
                    except Exception as exc:  # noqa: BLE001 - one bad question must not end a long run
                        print(f"  ! {name} {question.id}: {type(exc).__name__}: {exc}", file=sys.stderr)
                        return
                sink.write(json.dumps(record) + "\n")
                sink.flush()
                done[question.id] = record
                finished += 1
                if finished % 50 == 0 or finished == len(todo):
                    print(f"  {name}: {finished}/{len(todo)} in {time.perf_counter() - started:.0f}s", file=sys.stderr)

            await asyncio.gather(*(work(q) for q in todo))
        if finished < len(todo):
            print(
                f"  WARNING {name}: {len(todo) - finished} of {len(todo)} questions failed and are not in the "
                "report. Run the same command again to retry only those.",
                file=sys.stderr,
            )
    return [done[q.id] for q in questions if q.id in done]


def summarize(rows: list[dict]) -> dict:
    answered = [r for r in rows if "prediction" in r]
    for r in answered:  # always re-score from the stored answer, so a report never trusts an old verdict
        r["official"] = metrics.official_correct(r["prediction"], r["gold"])
        r["strict"] = metrics.strict_correct(r["prediction"], r["gold"])
    out: dict = {"n": len(rows)}
    with_evidence = [r for r in rows if r["evidence_recall"] is not None]
    if with_evidence:
        out["evidence_recall"] = sum(r["evidence_recall"] for r in with_evidence) / len(with_evidence)
        out["evidence_complete"] = sum(r["evidence_complete"] for r in with_evidence) / len(with_evidence)
        # Share of the gold articles that the system quoted at least one passage from.
        out["article_recall"] = sum(
            len(set(r["gold_articles"]) & set(r["article_ids"])) / len(r["gold_articles"]) for r in with_evidence
        ) / len(with_evidence)
        out["articles_complete"] = sum(set(r["gold_articles"]) <= set(r["article_ids"]) for r in with_evidence) / len(
            with_evidence
        )
    out["retrieval_s"] = sum(r["retrieval_s"] for r in rows) / len(rows) if rows else 0.0
    if not answered:
        return out
    for metric in ("official", "strict"):
        values = [float(r[metric]) for r in answered]
        out[metric] = sum(values) / len(values)
        out[f"{metric}_ci"] = metrics.bootstrap_ci(values)
        out[f"{metric}_by_type"] = {}
        for qtype in QUESTION_TYPES:
            typed = [float(r[metric]) for r in answered if r["type"] == qtype]
            if typed:
                out[f"{metric}_by_type"][qtype] = sum(typed) / len(typed)
    totals = [r["total_s"] for r in answered]
    out.update(
        answered=len(answered),
        cost_per_q=sum(r["cost_usd"] for r in answered) / len(answered),
        input_tokens_per_q=sum(r["input_tokens"] for r in answered) / len(answered),
        output_tokens_per_q=sum(r["output_tokens"] for r in answered) / len(answered),
        latency_mean=sum(totals) / len(totals),
        latency_p50=metrics.percentile(totals, 0.5),
        latency_p95=metrics.percentile(totals, 0.95),
    )
    return out


def render_report(results: dict[str, list[dict]], baseline: str | None) -> str:
    summaries = {name: summarize(rows) for name, rows in results.items()}
    lines = []
    answered = {n: s for n, s in summaries.items() if "official" in s}
    if answered:
        lines += [
            "| System | N | Accuracy (official) | 95% CI | Accuracy (strict) | 95% CI | Cost / question | Latency mean | p50 | p95 |",
            "|---|---|---|---|---|---|---|---|---|---|",
        ]
        for name, s in answered.items():
            lines.append(
                f"| `{name}` | {s['answered']} | **{s['official']:.3f}** | [{s['official_ci'][0]:.3f}, {s['official_ci'][1]:.3f}] "
                f"| {s['strict']:.3f} | [{s['strict_ci'][0]:.3f}, {s['strict_ci'][1]:.3f}] "
                f"| ${s['cost_per_q']:.5f} | {s['latency_mean']:.2f}s | {s['latency_p50']:.2f}s | {s['latency_p95']:.2f}s |"
            )
        lines += ["", "| Question type | " + " | ".join(f"`{n}`" for n in answered) + " |", "|---|" + "---|" * len(answered)]
        for qtype in QUESTION_TYPES:
            cells = [f"{s['official_by_type'].get(qtype, float('nan')):.3f}" for s in answered.values()]
            lines.append(f"| {qtype.replace('_query', '')} (official) | " + " | ".join(cells) + " |")
        for qtype in QUESTION_TYPES:
            cells = [f"{s['strict_by_type'].get(qtype, float('nan')):.3f}" for s in answered.values()]
            lines.append(f"| {qtype.replace('_query', '')} (strict) | " + " | ".join(cells) + " |")
    lines += [
        "",
        "| System | Gold articles found | All gold articles found | Gold sentences found | All gold sentences found "
        "| Retrieval time | Input tokens / q | Output tokens / q |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for name, s in summaries.items():
        lines.append(
            f"| `{name}` | {s.get('article_recall', float('nan')):.3f} | {s.get('articles_complete', float('nan')):.3f} "
            f"| {s.get('evidence_recall', float('nan')):.3f} | {s.get('evidence_complete', float('nan')):.3f} "
            f"| {s['retrieval_s'] * 1000:.0f} ms | {s.get('input_tokens_per_q', 0):.0f} | {s.get('output_tokens_per_q', 0):.0f} |"
        )
    if baseline and baseline in answered:
        lines += [
            "",
            f"| Versus `{baseline}` | Metric | Questions | Better | Worse | Tied | Accuracy difference | 95% CI |",
            "|---|---|---|---|---|---|---|---|",
        ]
        base = {r["id"]: r for r in results[baseline] if "prediction" in r}
        for name in answered:
            if name == baseline:
                continue
            mine = {r["id"]: r for r in results[name] if "prediction" in r}
            shared = [i for i in mine if i in base]
            for metric in ("official", "strict"):
                d = metrics.paired_diff([float(mine[i][metric]) for i in shared], [float(base[i][metric]) for i in shared])
                lines.append(
                    f"| `{name}` | {metric} | {d['questions']} | {d['better']} | {d['worse']} | {d['tied']} "
                    f"| {d['diff']:+.3f} | [{d['ci'][0]:+.3f}, {d['ci'][1]:+.3f}] |"
                )
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--systems", default="vector,hybrid,graph")
    parser.add_argument("--split", default="test", choices=["dev", "test", "all"])
    parser.add_argument("--limit", type=int, default=None, help="first N questions of the split")
    parser.add_argument("--run", default=None, help="results subfolder; default <split>-<model>")
    parser.add_argument("--baseline", default="vector")
    parser.add_argument("--fresh", action="store_true", help="discard stored answers for these systems first")
    parser.add_argument("--retrieve-only", action="store_true", help="retrieval metrics only, no LLM calls")
    parser.add_argument("--report-only", action="store_true", help="re-score stored answers, no retrieval or LLM calls")
    args = parser.parse_args()

    names = [n.strip() for n in args.systems.split(",") if n.strip()]
    questions = select(args.split, args.limit)
    suffix = "-retrieval" if args.retrieve_only else ""
    run_dir = config.RESULTS / (args.run or f"{args.split}-{config.MODEL}{suffix}")
    run_dir.mkdir(parents=True, exist_ok=True)

    async def go() -> dict[str, list[dict]]:
        results = {}
        for name in names:
            out = run_dir / f"{name}.jsonl"
            if args.fresh and out.exists() and not args.report_only:
                out.unlink()
            if args.report_only:
                rows = [json.loads(line) for line in out.read_text(encoding="utf-8").splitlines()] if out.exists() else []
                wanted = {q.id for q in questions}
                results[name] = [r for r in rows if r["id"] in wanted]
            else:
                print(f"== {name}: {len(questions)} questions ({args.split})", file=sys.stderr)
                results[name] = await run_system(name, questions, out, args.retrieve_only)
        return results

    results = asyncio.run(go())
    by_type = defaultdict(int)
    for q in questions:
        by_type[q.type] += 1
    header = (
        f"Split `{args.split}`: {len(questions)} questions "
        f"({', '.join(f'{k.replace('_query', '')} {v}' for k, v in by_type.items())}). "
        f"Model `{config.MODEL}`, effort `{config.EFFORT}`."
    )
    report = header + "\n\n" + render_report(results, args.baseline)
    print(report)
    (run_dir / "report.md").write_text(report + "\n")


if __name__ == "__main__":
    main()
