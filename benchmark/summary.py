"""Write results/summary.json, the benchmark figures the web app and the README show.

    python -m benchmark.summary

Reads the stored per-question answers of the test-split runs, one per answer model, and
re-scores them. Calls nothing.
"""

from __future__ import annotations

import argparse
import json

from dateline import config
from dateline.data import QUESTION_TYPES

from . import metrics
from .eval import summarize

LABELS = {
    "graph-resolve": "Dateline (graph on HydraDB)",
    "graph": "Dateline, no model call in retrieval",
    "graph-nonet": "Dateline, graph path only",
    "vector": "Vector RAG (bge-base, top 10)",
    "vector-k18": "Vector RAG given as much text as Dateline (top 18)",
    "hybrid": "Hybrid RAG (vector + keyword)",
    "bm25": "Keyword RAG (BM25, top 10)",
    "oracle": "Gold evidence sentences (ceiling)",
}
TYPE_LABELS = {
    "inference_query": "Who or what links reports",
    "comparison_query": "Two reports compared",
    "temporal_query": "Order and change over time",
    "null_query": "Not in the archive",
}
TIERS = [("claude-opus-5-5", "Most accurate model"), ("claude-haiku-5-5", "Cheapest model")]
# The stored runs predate the entity repair and the wider question parser. This is what was checked since.
NOTE = (
    "These runs were made before the last product changes (repaired entities, a wider question parser). "
    "Retrieval, which needs no model, is unchanged on 1,761 of the 2,045 questions with the same share of gold "
    "sentences found (69.9%). The 1,649 questions re-answered with the final code on the cheapest model score "
    "81.5%, against 81.3% before."
)
OURS = "graph-resolve"


def tier(model: str, title: str, metric: str, baseline: str) -> dict | None:
    run_dir = config.RESULTS / f"test-{model}"
    rows = {}
    for path in sorted(run_dir.glob("*.jsonl")):
        loaded = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
        if loaded and "prediction" in loaded[0]:
            rows[path.stem] = loaded
    if OURS not in rows or baseline not in rows:
        return None
    order = [name for name in LABELS if name in rows]
    summaries = {name: summarize(rows[name]) for name in order}
    base = {r["id"]: r for r in rows[baseline]}
    # A run can be shorter than ours (the largest model's baseline was stopped early for cost).
    # Per-type figures and every comparison then use only the questions both systems answered.
    common = [r["id"] for r in rows[OURS] if r["id"] in base]
    ours_common = summarize([r for r in rows[OURS] if r["id"] in base])
    systems = []
    for name in order:
        s = summaries[name]
        entry = {
            "name": name,
            "label": LABELS[name],
            "ours": name == OURS,
            "accuracy": s[metric],
            "ci": list(s[f"{metric}_ci"]),
            "official": s["official"],
            "strict": s["strict"],
            "cost": s["cost_per_q"],
            "latency": s["latency_mean"],
            "latency_p95": s["latency_p95"],
            "questions": s["answered"],
            "input_tokens": s["input_tokens_per_q"],
            "by_type": s[f"{metric}_by_type"],
        }
        if name != baseline:
            mine = {r["id"]: r for r in rows[name]}
            shared = [i for i in mine if i in base]
            entry["vs_baseline"] = metrics.paired_diff(
                [float(mine[i][metric]) for i in shared], [float(base[i][metric]) for i in shared]
            )
        systems.append(entry)
    return {
        "model": model,
        "title": title,
        "run": run_dir.name,
        "questions": summaries[OURS]["answered"],
        "compared_on": len(common),
        "ours_on_compared": ours_common[metric],
        "systems": systems,
        "by_type": [
            {
                "label": TYPE_LABELS[t],
                "type": t,
                "ours": ours_common[f"{metric}_by_type"].get(t, 0.0),
                "baseline": summaries[baseline][f"{metric}_by_type"].get(t, 0.0),
            }
            for t in QUESTION_TYPES
        ],
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--metric", default="strict", choices=["strict", "official"])
    parser.add_argument("--baseline", default="vector")
    args = parser.parse_args()
    tiers = [t for t in (tier(model, title, args.metric, args.baseline) for model, title in TIERS) if t]
    out = {
        "metric": args.metric,
        "baseline": args.baseline,
        "note": NOTE,
        "ours_label": LABELS[OURS],
        "baseline_label": LABELS[args.baseline],
        "tiers": tiers,
    }
    path = config.RESULTS / "summary.json"
    path.write_text(json.dumps(out, indent=2) + "\n")
    print(f"wrote {path}")
    for t in tiers:
        print(f"\n{t['title']}: {t['model']}, {t['questions']} questions")
        for s in t["systems"]:
            gain = f"  {s['vs_baseline']['diff']:+.3f} vs {args.baseline}" if "vs_baseline" in s else ""
            print(f"  {s['label']:<40} {s['accuracy']:.3f}  [{s['ci'][0]:.3f}, {s['ci'][1]:.3f}]  n={s['questions']}  ${s['cost']:.5f}  {s['latency']:.2f}s{gain}")


if __name__ == "__main__":
    main()
