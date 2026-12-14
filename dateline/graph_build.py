"""Build the news graph in HydraDB with SelfGraph.

    python -m dateline.graph_build                 # every article, resumable
    python -m dateline.graph_build --limit 20      # the first 20, oldest first
    python -m dateline.graph_build --from-cache    # rebuild from saved extractions, no LLM calls

With --from-cache the saved extractions first go through `dateline.repair`, which gives every
entity back the identity the article text shows, so SelfGraph's alias merges are not replayed.

For each article, oldest first:
  1. `insert.text` stores the body as quotable passages and extracts its entities and the
     facts between them (SelfGraph's LLM extraction, or the saved extraction with --from-cache).
  2. `insert.facts` adds the Article node, its Publisher and Day, and a MENTIONS edge to
     every extracted entity, plus ABOUT edges to the ones the article is mainly about.

The extraction of each article is saved under graph_cache/extraction/, so the graph can be
rebuilt without paying for the LLM again.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import logging
import re
import sys
import time

from . import config
from .data import Article, load_articles
from .graph_store import open_graph
from .names import occurrences
from .repair import load_repaired

EXTRACTION_DIR = config.EXTRACTION_DIR  # committed, so the graph rebuilds without LLM cost
PROGRESS = config.ARTIFACTS / f"graph-progress-{config.NAMESPACE}.jsonl"  # which articles this namespace already holds
STRUCTURAL_TYPES = {"article", "day", "thing"}
ABOUT_LIMIT = 8


def article_node_id(article_id: str) -> str:
    return f"article:{article_id}"


def structure_facts(article: Article, entities: list[dict]) -> dict:
    """The Article, Publisher and Day nodes and the edges from the article to what it mentions."""
    body, title = article.body, article.title
    node = article_node_id(article.id)
    mentioned = [e for e in entities if e["type"].lower() not in STRUCTURAL_TYPES]
    forms = {e["id"]: [e["name"], *e.get("forms", e.get("aliases", []))] for e in mentioned}
    counts = {e["id"]: occurrences(body, forms[e["id"]]) for e in mentioned}
    in_title = {e["id"] for e in mentioned if occurrences(title, forms[e["id"]])}
    ranked = sorted(mentioned, key=lambda e: (e["id"] not in in_title, -counts[e["id"]], e["id"]))
    about = {e["id"] for e in ranked[:ABOUT_LIMIT] if e["id"] in in_title or counts[e["id"]] >= 3}
    relations = [
        {"from_entity": node, "type": "PUBLISHED_BY", "to_entity": "PUBLISHER", "event_time": article.published_at},
        {"from_entity": node, "type": "PUBLISHED_ON", "to_entity": f"day:{article.date}", "event_time": article.published_at},
    ]
    for e in mentioned:
        relations.append(
            {
                "from_entity": node,
                "type": "MENTIONS",
                "to_entity": e["id"],
                "event_time": article.published_at,
                "properties": {"count": counts[e["id"]]},
            }
        )
        if e["id"] in about:
            relations.append({"from_entity": node, "type": "ABOUT", "to_entity": e["id"], "event_time": article.published_at})
    return {
        "entities": [
            {
                "id": node,
                "type": "Article",
                "name": article.title,
                "properties": {
                    "article_id": article.id,
                    "publisher": article.source,
                    "published_at": article.published_at,
                    "date": article.date,
                    "category": article.category,
                    "author": article.author,
                    "url": article.url,
                },
            },
            {"type": "Publisher", "name": article.source},
            {"type": "Day", "name": article.date},
        ],
        "relations": relations,
    }


async def ingest(graph, article: Article, from_cache: bool, repaired: dict[str, dict] | None = None) -> dict:
    started = time.perf_counter()
    cache = EXTRACTION_DIR / f"{article.id}.json"
    metadata = {
        "title": article.title,
        "publisher": article.source,
        "published_at": article.published_at,
        "category": article.category,
        "url": article.url,
    }
    if from_cache:
        saved = repaired[article.id] if repaired is not None else json.loads(cache.read_text(encoding="utf-8"))
        facts = {
            "entities": [{k: e[k] for k in ("id", "type", "name", "aliases") if e.get(k)} for e in saved["entities"]],
            "relations": saved["relations"],
        }
        result = await graph.insert.text(
            article.body, source_id=article.id, event_time=article.published_at, metadata=metadata, facts=facts
        )
        entities = saved["entities"]
    else:
        result = await graph.insert.text(article.body, source_id=article.id, event_time=article.published_at, metadata=metadata)
        entities = [{"id": e.id, "type": e.type, "name": e.name, "aliases": list(e.aliases or [])} for e in result.entities]
        relations = [
            {
                "from_entity": r.from_entity,
                "type": r.type,
                "to_entity": r.to_entity,
                **({"properties": r.properties} if r.properties else {}),
            }
            for r in result.relations
        ]
        cache.write_text(json.dumps({"article_id": article.id, "entities": entities, "relations": relations}))
    facts = structure_facts(article, entities)
    publisher = await graph.insert.facts({"entities": [facts["entities"][1]]})
    publisher_id = publisher.entities[0].id
    for relation in facts["relations"]:
        if relation["to_entity"] == "PUBLISHER":
            relation["to_entity"] = publisher_id
    await graph.insert.facts(facts)
    return {
        "article_id": article.id,
        "entities": len(entities),
        "relations": len(result.relations),
        "edges_from_article": len(facts["relations"]),
        "warnings": len(result.warnings),
        "partial_failures": sum(w.code == "extraction_partial_failure" for w in result.warnings),
        "seconds": round(time.perf_counter() - started, 2),
    }


async def build(limit: int | None, from_cache: bool, workers: int) -> None:
    EXTRACTION_DIR.mkdir(parents=True, exist_ok=True)
    done = set()
    if PROGRESS.exists():
        done = {json.loads(line)["article_id"] for line in PROGRESS.read_text(encoding="utf-8").splitlines() if line.strip()}
    articles = sorted(load_articles(), key=lambda a: (a.published_at, a.id))
    if limit:
        articles = articles[:limit]
    todo = [a for a in articles if a.id not in done]
    print(f"{len(done)} articles already in the graph, {len(todo)} to go", file=sys.stderr)
    if not todo:
        return
    started = time.perf_counter()
    finished = 0
    queue: asyncio.Queue[Article] = asyncio.Queue()
    for article in todo:
        queue.put_nowait(article)

    repaired = load_repaired() if from_cache else None
    async with open_graph(llm=not from_cache) as graph:
        with PROGRESS.open("a", encoding="utf-8") as sink:

            async def worker() -> None:
                nonlocal finished
                while True:
                    try:
                        article = queue.get_nowait()
                    except asyncio.QueueEmpty:
                        return
                    for attempt in range(3):
                        try:
                            row = await ingest(graph, article, from_cache, repaired)
                            break
                        except Exception as exc:  # noqa: BLE001 - keep the build going, report at the end
                            print(f"  ! {article.id} attempt {attempt + 1}: {type(exc).__name__}: {str(exc)[:200]}", file=sys.stderr)
                            await asyncio.sleep(2 + 3 * attempt)
                    else:
                        continue
                    sink.write(json.dumps(row) + "\n")
                    sink.flush()
                    finished += 1
                    if finished % 10 == 0 or finished == len(todo):
                        elapsed = time.perf_counter() - started
                        print(
                            f"  {finished}/{len(todo)} articles, {elapsed:.0f}s elapsed, "
                            f"about {elapsed / finished * (len(todo) - finished):.0f}s left",
                            file=sys.stderr,
                        )

            await asyncio.gather(*(worker() for _ in range(workers)))
    print(f"built {finished} articles in {time.perf_counter() - started:.0f}s", file=sys.stderr)


async def restructure() -> None:
    """Bring every article's ABOUT edges in line with the current rule, without re-extracting.

    Reads which ABOUT edges each article has in HydraDB, retires the ones the rule no longer
    gives and adds the ones it now does. Safe to run again: a second run changes nothing.
    """
    from neo4j import AsyncGraphDatabase
    from selfgraph.stores.hydradb import _sk as vertex_key

    driver = AsyncGraphDatabase.driver(config.HYDRADB_URI, auth=("neo4j", config.hydradb_token()))
    articles = {a.id: a for a in load_articles()}
    retired = added = 0
    async with open_graph() as graph:
        for n, path in enumerate(sorted(EXTRACTION_DIR.glob("*.json")), 1):
            saved = json.loads(path.read_text(encoding="utf-8"))
            article = articles[saved["article_id"]]
            node = article_node_id(article.id)
            wanted = {r["to_entity"] for r in structure_facts(article, saved["entities"])["relations"] if r["type"] == "ABOUT"}
            async with driver.session(database="default") as session:
                result = await session.run(
                    "MATCH (a:Article {id: $id})-[r:RELATES]->(e:Entity) WHERE r.etype = 'ABOUT' AND r.is_current = true "
                    "RETURN r.sid AS relation, e.sid AS entity",
                    {"id": vertex_key(config.NAMESPACE, node)},
                )
                have = {row["entity"]: row["relation"] async for row in result}
            stale = [relation for entity, relation in have.items() if entity not in wanted]
            missing = sorted(wanted - set(have))
            if stale:
                await graph.relations.delete_many(stale)
                retired += len(stale)
            if missing:
                await graph.insert.facts(
                    {
                        "entities": [],
                        "relations": [
                            {"from_entity": node, "type": "ABOUT", "to_entity": e, "event_time": article.published_at}
                            for e in missing
                        ],
                    }
                )
                added += len(missing)
            if n % 50 == 0:
                print(f"  {n} articles checked, {retired} edges retired, {added} added", file=sys.stderr)
    await driver.close()
    print(f"restructure done: {retired} ABOUT edges retired, {added} added", file=sys.stderr)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--limit", type=int, default=None)
    parser.add_argument("--from-cache", action="store_true", help="use saved extractions, no LLM calls")
    parser.add_argument("--workers", type=int, default=4, help="articles processed at once")
    parser.add_argument("--restructure", action="store_true", help="re-derive ABOUT edges from saved extractions")
    args = parser.parse_args()
    logging.getLogger("LiteLLM").setLevel(logging.ERROR)
    logging.getLogger("selfgraph").setLevel(logging.ERROR)
    if args.restructure:
        asyncio.run(restructure())
    else:
        asyncio.run(build(args.limit, args.from_cache, args.workers))


if __name__ == "__main__":
    main()
