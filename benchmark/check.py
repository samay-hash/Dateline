"""Rerun retrieval without the LLM and compare it with the committed answers.

    python -m benchmark.check --systems graph,graph-nonet,bm25 --split test

For each system it prints how many questions get exactly the passages stored in
benchmark/results/<split>-<model>/<system>.jsonl. A system whose retrieval makes no model
call must match on every question; if it does not, the stored accuracy is not this code's.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys

from dateline import config
from dateline.data import select

from . import systems
from .eval import run_system


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--systems", default="graph,graph-nonet,bm25")
    parser.add_argument("--split", default="test", choices=["dev", "test"])
    parser.add_argument("--limit", type=int, default=None)
    parser.add_argument("--run", default=None, help="the committed run to compare with; default <split>-<model>")
    args = parser.parse_args()
    stored_dir = config.RESULTS / (args.run or f"{args.split}-{config.MODEL}")
    fresh_dir = config.RESULTS / "check"
    fresh_dir.mkdir(parents=True, exist_ok=True)
    questions = select(args.split, args.limit)
    failed = False
    for name in args.systems.split(","):
        stored_path = stored_dir / f"{name}.jsonl"
        if not stored_path.exists():
            print(f"{name}: no stored answers at {stored_path}", file=sys.stderr)
            continue
        stored = {row["id"]: row for row in map(json.loads, stored_path.read_text(encoding="utf-8").splitlines())}
        out = fresh_dir / f"{name}.jsonl"
        out.unlink(missing_ok=True)
        fresh = asyncio.run(run_system(name, questions, out, retrieve_only=True))
        both = [row for row in fresh if row["id"] in stored]
        same = sum(row["passage_ids"] == stored[row["id"]]["passage_ids"] for row in both)
        print(f"{name}: {same} of {len(both)} questions retrieve exactly the stored passages")
        failed = failed or same != len(both)
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
