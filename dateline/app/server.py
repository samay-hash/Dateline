"""Dateline web app: ask a question, get the answer with its path through the graph and its sources.

    uvicorn dateline.app.server:app --port 8000

Every answer is produced by the same code the benchmark runs (`graph_retrieve` + `llm`), so
the live app and the reported numbers describe one system.
"""

from __future__ import annotations

import asyncio
import json
import os
import re
import time
from collections import defaultdict, deque
from contextlib import asynccontextmanager
from pathlib import Path

import numpy as np
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from .. import config, llm
from ..data import Question
from ..graph_retrieve import ENTITY_TYPES, VARIANTS, GraphRetriever
from ..systems import Retrieval

STATIC = Path(__file__).parent / "static"
MAX_QUESTION_CHARS = 600
RATE_LIMIT = int(os.environ.get("DATELINE_RATE_LIMIT", "20"))  # questions per IP per 10 minutes
RATE_WINDOW = 600.0
DAILY_CAP = int(os.environ.get("DATELINE_DAILY_CAP", "400"))  # at about $0.04 a question on the largest model
BASELINE_PASSAGES = 6  # 6 passages of up to 512 tokens, about the text the graph path reads

state: dict = {}
_hits: dict[str, deque] = defaultdict(deque)


@asynccontextmanager
async def lifespan(_: FastAPI):
    retriever = GraphRetriever(VARIANTS[os.environ.get("DATELINE_VARIANT", "graph-resolve")])
    await retriever.load()
    state["graph"] = retriever
    try:
        yield
    finally:
        await retriever.close()


app = FastAPI(title="Dateline", lifespan=lifespan)


class Ask(BaseModel):
    question: str = Field(min_length=8, max_length=MAX_QUESTION_CHARS)
    compare: bool = False  # also answer with the keyword baseline, to show the difference


def _limit(request: Request) -> None:
    ip = (request.headers.get("x-forwarded-for") or (request.client.host if request.client else "?")).split(",")[0].strip()
    now = time.time()
    hits = _hits[ip]
    while hits and now - hits[0] > RATE_WINDOW:
        hits.popleft()
    if len(hits) >= RATE_LIMIT:
        raise HTTPException(429, "Too many questions from this address. Try again in a few minutes.")
    hits.append(now)


async def _keyword_baseline(question: Question) -> Retrieval:
    """The comparison shown in the app: keyword search (BM25) over the very passages the graph stores."""
    graph: GraphRetriever = state["graph"]
    started = time.perf_counter()
    scores = graph.bm25.scores(question.query)
    top = [int(i) for i in np.argsort(-scores, kind="stable")[:BASELINE_PASSAGES] if scores[i] > 0]
    passages = []
    for i in top:
        meta = graph.articles[graph.chunk_article[i]]
        passages.append(f"title: {meta['title']}\nsource: {meta['publisher']}\npublished_at: {meta['published_at']}\n\n{graph.chunk_text[i]}")
    return Retrieval(passages=passages, seconds=time.perf_counter() - started)


def _spend_guard() -> None:
    """A cap on questions per day across all visitors, so a public demo cannot run up the LLM bill."""
    today = time.strftime("%Y-%m-%d")
    if state.get("day") != today:
        state["day"], state["asked"] = today, 0
    if state["asked"] >= DAILY_CAP:
        raise HTTPException(429, "The demo has answered its limit of questions for today. It resets at midnight UTC.")
    state["asked"] += 1


async def _answer(retrieve, text: str) -> dict:
    question = Question(id="live", query=text, answer="", type="live")
    retrieval = await retrieve(question)
    if retrieval.direct_answer is not None:
        answer, seconds, tokens_in, tokens_out = retrieval.direct_answer, 0.0, 0, 0
    else:
        result = await llm.complete(llm.build_answer_prompt(text, retrieval.passages))
        answer, seconds, tokens_in, tokens_out = result.text, result.seconds, result.input_tokens, result.output_tokens
    # The resolver's own model call, when the graph path made one, is part of the question's cost.
    tokens_in += retrieval.trace.get("llm_input_tokens", 0)
    tokens_out += retrieval.trace.get("llm_output_tokens", 0)
    return {
        "answer": answer,
        "passages": retrieval.passages,
        "trace": retrieval.trace,
        "retrieval_ms": round(retrieval.seconds * 1000),
        "llm_ms": round(seconds * 1000),
        "cost_usd": config.cost_usd(config.MODEL, tokens_in, tokens_out),
        "input_tokens": tokens_in,
    }


@app.post("/api/ask")
async def ask(body: Ask, request: Request) -> JSONResponse:
    _limit(request)
    _spend_guard()
    text = " ".join(body.question.split())
    tasks = [_answer(state["graph"].retrieve, text)]
    if body.compare:
        tasks.append(_answer(_keyword_baseline, text))
    results = await asyncio.gather(*tasks)
    payload = {"question": text, "graph": results[0], "model": config.MODEL}
    if body.compare:
        payload["baseline"] = results[1]
    return JSONResponse(payload)


@app.get("/api/stats")
async def stats() -> dict:
    """What the graph holds, as read from HydraDB when the app started."""
    graph: GraphRetriever = state["graph"]
    return {
        "articles": len(graph.articles),
        "publishers": len(graph.publisher_names),
        "entities": len(graph.entity_names),
        "passages": len(graph.chunk_ids),
    }


@app.get("/api/entities")
async def entities(q: str) -> list[dict]:
    """Entity lookup by name for the connection finder: exact names first, then names that start with or hold the text."""
    text = re.sub(r"[^a-z0-9]+", " ", q.lower()).strip()
    if len(text) < 2:
        return []
    graph: GraphRetriever = state["graph"]
    ranked: dict[str, tuple[int, int]] = {}
    for form, ids in graph.name_index.items():
        if text not in form:
            continue
        tier = 0 if form == text else 1 if form.startswith(text) else 2
        for entity in ids:
            name = graph.entity_names[entity]
            own = re.sub(r"[^a-z0-9]+", " ", name.lower()).strip() == form  # matched on its name, not an alias
            key = (tier * 2 + (0 if own else 1), len(name))
            if entity not in ranked or key < ranked[entity]:
                ranked[entity] = key
    best = sorted(ranked, key=lambda e: (ranked[e], e))[:8]
    return [{"id": e, "name": graph.entity_names[e], "type": e.split(":", 1)[0].title()} for e in best]


STRUCTURE = {"MENTIONS", "ABOUT", "PUBLISHED_BY", "PUBLISHED_ON"}
PREFERRED_BRIDGES = {"person", "organization", "team", "product", "event", "work"}


def _node(graph: GraphRetriever, entity: str) -> dict:
    return {"id": entity, "name": graph.entity_names[entity], "type": entity.split(":", 1)[0].title()}


def _quote(graph: GraphRetriever, entity: str, article: str) -> str:
    """The first full sentence of the article that names the entity (a heading or a subject line is skipped)."""
    forms = graph.names(entity, article)
    found = [graph.sentences[i] for i in graph.sentences_of.get(article, []) if any(f in graph.sentences[i] for f in forms)]
    full = [x for x in found if len(x.split()) >= 8]
    return (full or found or [""])[0][:420]


async def _reports_naming(graph: GraphRetriever, entity: str) -> dict[str, bool]:
    """Articles whose text names the entity, each with whether the article is mainly about it (an ABOUT edge)."""
    rows = await graph.cypher(
        "MATCH (e:Entity {id: $id})<-[r:RELATES]-(a:Article) WHERE (r.etype = 'MENTIONS' OR r.etype = 'ABOUT') "
        "AND r.is_current = true RETURN a.sid AS article, r.etype AS kind",
        id=graph.key(entity),
    )
    out: dict[str, bool] = {}
    for row in rows:
        article = row["article"]
        if article in graph.articles and graph.names(entity, article):
            out[article] = out.get(article, False) or row["kind"] == "ABOUT"
    return out


def _link(graph: GraphRetriever, a: str, b: str, article: str, about_a: bool, about_b: bool) -> dict:
    name_a, name_b = graph.entity_names[a], graph.entity_names[b]
    if about_a and about_b:
        strength, why = "strong", "The report is about both"
    elif about_a or about_b:
        strength, why = "medium", f"The report is about {name_a if about_a else name_b} and mentions {name_b if about_a else name_a}"
    else:
        strength, why = "weak", "Both are only mentioned in passing"
    quotes = list(dict.fromkeys(q for q in (_quote(graph, a, article), _quote(graph, b, article)) if q))
    return {"a": _node(graph, a), "b": _node(graph, b), "article": graph.articles[article], "quotes": quotes, "strength": strength, "why": why}


RANK = {"strong": 2, "medium": 1, "weak": 0}


@app.get("/api/connect")
async def connect(a: str, b: str) -> dict:
    """How two names are connected, in reports.

    First the reports that name both. Failing that, one name that links them: a report names
    the first with it and another report names it with the second. Every link is a hop in
    HydraDB that is then checked against the article text, so a merge on a generic alias
    cannot invent a connection. Each link says how strong it is: whether the report is about
    the names (an ABOUT edge) or only mentions them in passing.
    """
    graph: GraphRetriever = state["graph"]
    if a not in graph.entity_names or b not in graph.entity_names or a == b:
        raise HTTPException(404, "Pick two different names from the suggestions.")
    reports_a, reports_b = await asyncio.gather(_reports_naming(graph, a), _reports_naming(graph, b))
    out = {"start": _node(graph, a), "end": _node(graph, b), "found": False, "kind": "none", "links": [], "fact": None}
    by_date = lambda article: graph.articles[article]["published_at"]  # noqa: E731

    both = set(reports_a) & set(reports_b)
    if both:
        ranked = sorted(both, key=lambda art: (-(reports_a[art] + reports_b[art]), by_date(art)))
        for x, y in ((a, b), (b, a)):  # a fact SelfGraph extracted between the two, if any
            rows = await graph.cypher(
                "MATCH (x:Entity {id: $x})-[r:RELATES]->(y:Entity {id: $y}) WHERE r.is_current = true RETURN r.etype AS type",
                x=graph.key(x),
                y=graph.key(y),
            )
            types = sorted({row["type"] for row in rows} - STRUCTURE)
            if types:
                out["fact"] = {"from": graph.entity_names[x], "relation": types[0], "to": graph.entity_names[y]}
                break
        links = [_link(graph, a, b, art, reports_a[art], reports_b[art]) for art in ranked[:3]]
        out.update(found=True, kind="same_report", reports=len(both), links=links, strength=links[0]["strength"])
        return out

    if not reports_a or not reports_b:
        return out
    near_a: dict[str, dict[str, bool]] = defaultdict(dict)
    near_b: dict[str, dict[str, bool]] = defaultdict(dict)
    pool = sorted(reports_a, key=by_date)[-120:] + sorted(reports_b, key=by_date)[-120:]
    rows = await graph.cypher(
        "MATCH (a:Article)-[r:RELATES]->(e:Entity) WHERE a.id IN $ids AND (r.etype = 'MENTIONS' OR r.etype = 'ABOUT') "
        "AND r.is_current = true RETURN a.sid AS article, e.sid AS entity, r.etype AS kind",
        ids=[graph.key(article) for article in pool],
    )
    for row in rows:
        entity, article, about = row["entity"], row["article"], row["kind"] == "ABOUT"
        if entity in (a, b) or entity not in graph.entity_names:
            continue
        if re.sub(r"[^a-z0-9]+", " ", graph.entity_names[entity].lower()).strip() in graph.known_publications:
            continue
        for reports, near in ((reports_a, near_a), (reports_b, near_b)):
            if article in reports:
                near[entity][article] = near[entity].get(article, False) or about
    # A bridge is a person, company, team, product, event or work. A place such as "United States"
    # links almost any two reports, so it explains nothing.
    candidates = [e for e in near_a if e in near_b and e.split(":", 1)[0] in PREFERRED_BRIDGES]
    if not candidates:
        return out
    counts = await graph.cypher(
        "MATCH (e:Entity)<-[r:RELATES]-(a:Article) WHERE e.id IN $ids AND r.etype = 'MENTIONS' AND r.is_current = true "
        "RETURN e.sid AS entity, count(*) AS n",
        ids=[graph.key(e) for e in candidates[:400]],
    )
    spread = {row["entity"]: row["n"] for row in counts}

    def best_report(near: dict[str, bool], reports: dict[str, bool], bridge: str) -> str | None:
        usable = [art for art in near if graph.names(bridge, art)]
        return min(usable, key=lambda art: (-(near[art] + reports[art]), by_date(art)), default=None)

    options = []
    for bridge in candidates:
        first, second = best_report(near_a[bridge], reports_a, bridge), best_report(near_b[bridge], reports_b, bridge)
        if first and second:
            links = [
                _link(graph, a, bridge, first, reports_a[first], near_a[bridge][first]),
                _link(graph, bridge, b, second, near_b[bridge][second], reports_b[second]),
            ]
            weakest = min(RANK[link["strength"]] for link in links)
            total = sum(RANK[link["strength"]] for link in links)
            preferred = bridge.split(":", 1)[0] in PREFERRED_BRIDGES
            # The strongest chain first; among equals, a specific name (in few reports) over a broad one.
            options.append(((-weakest, -total, not preferred, spread.get(bridge, 10**6), bridge), bridge, links))
    if not options:
        return out
    _, bridge, links = min(options)
    strength = min((link["strength"] for link in links), key=RANK.get)
    out.update(found=True, kind="bridge", bridge=_node(graph, bridge), links=links, strength=strength)
    return out


@app.get("/api/timeline")
async def timeline(entity: str) -> list[dict]:
    """Every report that mentions an entity, oldest first: one hop in HydraDB."""
    graph: GraphRetriever = state["graph"]
    rows = await graph.cypher(
        "MATCH (e:Entity {id: $id})<-[r:RELATES]-(a:Article) WHERE r.etype = 'MENTIONS' RETURN a.sid AS article",
        id=graph.key(entity),
    )
    items = [graph.articles[row["article"]] for row in rows if row["article"] in graph.articles]
    return sorted(items, key=lambda item: item["published_at"])[:200]


@app.get("/api/benchmark")
async def benchmark() -> dict:
    path = config.RESULTS / "summary.json"
    return json.loads(path.read_text()) if path.exists() else {}


@app.get("/healthz")
async def healthz() -> dict:
    return {"ok": True}


@app.get("/")
async def index() -> FileResponse:
    return FileResponse(STATIC / "index.html")


app.mount("/static", StaticFiles(directory=STATIC), name="static")
