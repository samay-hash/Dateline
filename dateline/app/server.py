"""Dateline web app: ask the news archive, screen a name, connect two names.

    uvicorn dateline.app.server:app --port 8000

Every answer is found by the retriever the benchmark measures (`graph_retrieve`). The app then
asks the model for an explained answer with numbered citations, and SelfGraph's
`check_citations` verifies each citation against the source it points at, without a model.
"""

from __future__ import annotations

import asyncio
import ipaddress
import json
import logging
import os
import re
import time
from collections import Counter, defaultdict, deque
from contextlib import asynccontextmanager
from datetime import date
from pathlib import Path

import anthropic
import numpy as np
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from .. import config, llm
from ..data import Question
from ..graph_retrieve import ENTITY_TYPES, VARIANTS, GraphRetriever
from ..retrieval import Retrieval

log = logging.getLogger("dateline")
STATIC = Path(__file__).parent / "static"
MAX_QUESTION_CHARS = 600
RATE_LIMIT = int(os.environ.get("DATELINE_RATE_LIMIT", "20"))  # questions per visitor per 10 minutes
RATE_WINDOW = 600.0
DAILY_CAP = int(os.environ.get("DATELINE_DAILY_CAP", "1500"))  # model calls a day, about $1 on the default model
BASELINE_PASSAGES = 6  # 6 passages of up to 512 tokens, about the text the graph path reads
NOT_ENOUGH = "Not enough in the archive"

ANSWER_RULES = (
    "You are Dateline, a research desk that answers questions from a news archive. Answer the question "
    "from the numbered sources below and from nothing else.\n\n"
    "Write the answer like this:\n"
    "- Line 1, on a line of its own: the answer in at most twelve words, with no source numbers. For a "
    "yes or no question start with Yes or No. For a who or which question give the name.\n"
    "- Then one to three plain sentences that explain it. End every sentence with the numbers of the "
    "sources it rests on, like [1] or [1, 3]. When the question is about who reported something or when, "
    "name the publishers and give the dates. Leave out sources that do not bear on the answer.\n"
    "- Say only what the sources say. If they hold part of the answer, give that part and say what is "
    f"missing. If they hold none of it, line 1 is exactly \"{NOT_ENOUGH}\" and one sentence says what is "
    "missing.\n"
    "- No headings, no bullet points, no bold."
)

state: dict = {}
_hits: dict[str, deque] = defaultdict(deque)


@asynccontextmanager
async def lifespan(_: FastAPI):
    retriever = GraphRetriever(VARIANTS[os.environ.get("DATELINE_VARIANT", "graph-resolve")])
    await retriever.load()
    state["graph"] = retriever
    state["by_id"] = {meta["id"]: {**meta, "node": node} for node, meta in retriever.articles.items()}
    try:
        yield
    finally:
        await retriever.close()


app = FastAPI(title="Dateline", lifespan=lifespan)


@app.exception_handler(Exception)
async def unexpected(_: Request, exc: Exception) -> JSONResponse:
    log.exception("unhandled error", exc_info=exc)
    return JSONResponse({"detail": "Something went wrong on our side. Please try again."}, status_code=500)


class Ask(BaseModel):
    question: str = Field(min_length=8, max_length=MAX_QUESTION_CHARS)
    compare: bool = False  # also answer with the keyword baseline, to show the difference


def _visitor(request: Request) -> str:
    """The visitor's address. Behind a proxy, the last public address in X-Forwarded-For: the one
    the proxy itself saw, which a client cannot forge by sending its own header."""
    chain = [part.strip() for part in (request.headers.get("x-forwarded-for") or "").split(",") if part.strip()]
    for address in reversed(chain):
        try:
            if ipaddress.ip_address(address).is_global:
                return address
        except ValueError:
            continue
    return request.client.host if request.client else "?"


def _limit(request: Request) -> None:
    now = time.time()
    hits = _hits[_visitor(request)]
    while hits and now - hits[0] > RATE_WINDOW:
        hits.popleft()
    if len(hits) >= RATE_LIMIT:
        raise HTTPException(429, "Too many questions from this address. Try again in a few minutes.")
    hits.append(now)


def _spend_guard(calls: int) -> None:
    """A cap on model calls per day across all visitors, so a public demo cannot run up the bill."""
    today = time.strftime("%Y-%m-%d")
    if state.get("day") != today:
        state["day"], state["calls"] = today, 0
    if state["calls"] + calls > DAILY_CAP:
        raise HTTPException(429, "The demo has answered its limit of questions for today. It resets at midnight UTC.")
    state["calls"] += calls


async def _keyword_baseline(question: Question) -> Retrieval:
    """The comparison shown in the app: keyword search (BM25) over the very passages the graph stores."""
    graph: GraphRetriever = state["graph"]
    started = time.perf_counter()
    scores = graph.bm25.scores(question.query)
    top = [int(i) for i in np.argsort(-scores, kind="stable")[:BASELINE_PASSAGES] if scores[i] > 0]
    passages, articles = [], []
    for i in top:
        meta = graph.articles[graph.chunk_article[i]]
        passages.append(f"title: {meta['title']}\nsource: {meta['publisher']}\npublished_at: {meta['published_at']}\n\n{graph.chunk_text[i]}")
        articles.append(meta["id"])
    return Retrieval(passages=passages, article_ids=articles, seconds=time.perf_counter() - started)


def _long_date(iso: str) -> str:
    try:
        return date.fromisoformat(iso[:10]).strftime("%A %-d %B %Y")
    except ValueError:
        return iso


def _sources(retrieval: Retrieval) -> list[dict]:
    """The passages the model reads, numbered. The answer cites them by these numbers."""
    bodies = [p for p in retrieval.passages if not p.startswith("Knowledge graph records")]
    trace = retrieval.trace
    rank = {a["id"]: a["rank"] for a in trace.get("articles", [])}
    graph_passages = len(bodies) - len(trace.get("also_read", [])) if trace else 0
    sources = []
    for n, (passage, article) in enumerate(zip(bodies, retrieval.article_ids), 1):
        meta = state["by_id"].get(article, {})
        kind = "keyword" if n > graph_passages else "second" if rank.get(article) else "report"
        sources.append(
            {
                "n": n,
                "id": article,
                "node": meta.get("node", ""),
                "title": meta.get("title", ""),
                "publisher": meta.get("publisher", ""),
                "date": meta.get("date", ""),
                "url": meta.get("url", ""),
                "kind": kind,
                "text": passage.split("\n\n", 1)[-1],
            }
        )
    return sources


def _records(trace: dict, sources: list[dict]) -> str:
    """What the graph knows about the reports found, in the sources' own numbers."""
    number = {}
    for source in sources:
        if source["kind"] != "keyword":
            number.setdefault(source["node"], source["n"])
    lines = []
    found = sorted((a for a in trace.get("articles", []) if a["node"] in number), key=lambda a: a["published_at"])
    if found:
        lines.append("Reports found, oldest first: " + "; ".join(f"[{number[a['node']]}] {a['publisher']}, {_long_date(a['date'])}" for a in found))
    for shared in trace.get("shared", [])[:6]:
        where = sorted(number[a] for a in shared["articles"] if a in number)
        if len(where) >= 2:
            lines.append(f"{shared['name']} is a subject of " + " and ".join(f"[{n}]" for n in where))
    for name in trace.get("missing_publications", []):
        lines.append(f"The question cites {name}. The archive holds no report from {name}.")
    return "\n".join(lines)


def _prompt(question: str, records: str, sources: list[dict]) -> str:
    blocks = [
        f"[{s['n']}] {s['publisher']}, published {_long_date(s['date'])} ({s['date']}). \"{s['title']}\"\n{s['text']}"
        for s in sources
    ]
    parts = [ANSWER_RULES, f"Question: {question}"]
    if records:
        parts.append("Records from the graph:\n" + records)
    parts.append("Sources:\n\n" + "\n\n".join(blocks) if blocks else "Sources: none were found.")
    return "\n\n".join(parts)


def _split(text: str) -> tuple[str, str]:
    """The model's reply as (the answer in a few words, the explanation with its citations)."""
    lines = [line.strip() for line in text.strip().splitlines() if line.strip()]
    if not lines:
        return NOT_ENOUGH, ""
    head = re.sub(r"\s*\[[0-9,\s]+\]", "", lines[0]).strip(" *#")
    rest = " ".join(lines[1:])
    if not rest and len(head) > 90:  # everything came on one line: the first sentence is the answer
        # A full stop after a word of three letters or more, so "Epic v. Google" is not cut in two.
        parts = re.split(r"(?<=[^\s.]{3})[.!?](?:\s*\[[0-9,\s]+\])*\s+(?=[A-Z\"“])", lines[0], maxsplit=1)
        if len(parts) == 2:
            head, rest = re.sub(r"\s*\[[0-9,\s]+\]", "", parts[0]).strip(" *#"), parts[1]
    return head.rstrip("."), rest


async def _answer(retrieve, text: str) -> dict:
    graph: GraphRetriever = state["graph"]
    question = Question(id="live", query=text, answer="", type="live")
    retrieval = await retrieve(question)
    sources = _sources(retrieval)
    result = await llm.complete(_prompt(text, _records(retrieval.trace, sources), sources), max_tokens=1500)
    answer, explanation = _split(result.text)
    checked = None
    if explanation and not answer.lower().startswith(NOT_ENOUGH.lower()):
        evidence = [
            {"n": s["n"], "text": f"{s['publisher']} {s['title']} {_long_date(s['date'])} {s['date']}\n{s['text']}"} for s in sources
        ]
        report = await graph.graph.check_citations(explanation, evidence)
        # SelfGraph treats every capitalised word as a name. A word the archive itself writes in
        # lower case ("Another", "Testimony") is not one, so it is not held against the answer.
        unsupported = []
        for item in report.unsupported:
            missing = [term for term in item.missing if term.lower() not in graph.common_lower]
            if missing:
                unsupported.append({"sentence": item.sentence, "missing": missing})
        checked = {
            "ok": not (report.unknown or report.uncited or unsupported),
            "unknown": list(report.unknown),
            "uncited": list(report.uncited),
            "unsupported": unsupported,
        }
    # The resolver's own model call, when the graph path made one, is part of the question's cost.
    tokens_in = result.input_tokens + retrieval.trace.get("llm_input_tokens", 0)
    tokens_out = result.output_tokens + retrieval.trace.get("llm_output_tokens", 0)
    return {
        "answer": answer,
        "explanation": explanation,
        "citations": checked,
        "sources": sources,
        "trace": retrieval.trace,
        "retrieval_ms": round(retrieval.seconds * 1000),
        "llm_ms": round(result.seconds * 1000),
        "cost_usd": config.cost_usd(config.MODEL, tokens_in, tokens_out),
        "input_tokens": tokens_in,
    }


@app.post("/api/ask")
async def ask(body: Ask, request: Request) -> JSONResponse:
    _limit(request)
    _spend_guard(3 if body.compare else 2)
    text = " ".join(body.question.split())
    tasks = [_answer(state["graph"].retrieve, text)]
    if body.compare:
        tasks.append(_answer(_keyword_baseline, text))
    try:
        results = await asyncio.gather(*tasks)
    except anthropic.RateLimitError:
        raise HTTPException(503, "The language model is busy right now. Please ask again in a minute.") from None
    except anthropic.APIError as exc:
        log.warning("model call failed: %s", exc)
        raise HTTPException(503, "The language model did not answer. Please ask again in a moment.") from None
    payload = {"question": text, "graph": results[0], "model": config.MODEL}
    if body.compare:
        payload["baseline"] = {k: results[1][k] for k in ("answer", "explanation")}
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
        "first_day": graph.first_day.isoformat(),
        "last_day": graph.last_day.isoformat(),
    }


@app.get("/api/entities")
async def entities(q: str) -> list[dict]:
    """Entity lookup by name: exact names first, then names that start with or hold the text, the most reported first."""
    text = re.sub(r"[^a-z0-9]+", " ", q.lower()).strip()
    if len(text) < 2:
        return []
    graph: GraphRetriever = state["graph"]
    ranked: dict[str, tuple] = {}
    for form, ids in graph.name_index.items():
        if text not in form:
            continue
        tier = 0 if form == text else 1 if form.startswith(text) else 2
        for entity in ids:
            name = graph.entity_names[entity]
            own = re.sub(r"[^a-z0-9]+", " ", name.lower()).strip() == form  # matched on its name, not an alias
            key = (tier * 2 + (0 if own else 1), -graph.entity_reports.get(entity, 0), len(name))
            if entity not in ranked or key < ranked[entity]:
                ranked[entity] = key
    best = sorted(ranked, key=lambda e: (ranked[e], e))[:8]
    return [{**_node(graph, e), "reports": graph.entity_reports.get(e, 0)} for e in best]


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


_RELATION_FILLER = frozenset("of to from for by in with at on the a an as is was be been has have had and or".split())


def _states(sentence: str, relation: str) -> bool:
    """True when the sentence uses a word of the relation: "CEO" for CEO_OF, "founded" for CO_FOUNDED."""
    words = [w for w in relation.lower().split("_") if w not in _RELATION_FILLER and len(w) >= 3]
    lowered = sentence.lower()
    return any(re.search(r"\b" + re.escape(w[:5]), lowered) for w in words)


async def _grounded_facts(graph: GraphRetriever, wanted: list[tuple[str, str, str, str]], limit: int) -> list[dict]:
    """Facts SelfGraph extracted, kept only when one sentence of the source report states them:
    it names both ends and uses a word of the relation.

    @param wanted: (subject, relation type, object, relation id) for each stored relation.
    @return: each surviving fact with the sentence and the report it came from, oldest first.
    """
    evidence = await asyncio.gather(*(graph.graph.relations.evidence(w[3], limit=3) for w in wanted), return_exceptions=True)
    facts, seen, quoted = [], set(), set()
    for (subject, kind, target, _), page in zip(wanted, evidence):
        if isinstance(page, Exception) or (subject, kind, target) in seen:
            continue
        for item in page.items:
            article = "article:" + item.source_id
            if article not in graph.articles:
                continue
            first, second = graph.names(subject, article), graph.names(target, article)
            sentence = next(
                (
                    graph.sentences[i]
                    for i in graph.sentences_of.get(article, [])
                    if len(graph.sentences[i].split()) >= 6
                    and any(f in graph.sentences[i] for f in first)
                    and any(f in graph.sentences[i] for f in second)
                    and _states(graph.sentences[i], kind)
                ),
                None,
            )
            if sentence is None or (subject, target, sentence) in quoted:
                continue
            seen.add((subject, kind, target))
            quoted.add((subject, target, sentence))
            facts.append({"from": _node(graph, subject), "relation": kind, "to": _node(graph, target), "quote": sentence[:420], "article": graph.articles[article]})
            break
        if len(facts) >= limit:
            break
    return sorted(facts, key=lambda f: f["article"]["published_at"])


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
    out = {"start": _node(graph, a), "end": _node(graph, b), "found": False, "kind": "none", "links": [], "facts": []}
    by_date = lambda article: graph.articles[article]["published_at"]  # noqa: E731

    both = set(reports_a) & set(reports_b)
    if both:
        ranked = sorted(both, key=lambda art: (-(reports_a[art] + reports_b[art]), by_date(art)))
        wanted = []
        for x, y in ((a, b), (b, a)):  # the facts SelfGraph extracted between the two, if any
            rows = await graph.cypher(
                "MATCH (x:Entity {id: $x})-[r:RELATES]->(y:Entity {id: $y}) WHERE r.is_current = true RETURN r.etype AS type, r.sid AS relation",
                x=graph.key(x),
                y=graph.key(y),
            )
            wanted += [(x, row["type"], y, row["relation"]) for row in rows if row["type"] not in STRUCTURE]
        out["facts"] = await _grounded_facts(graph, wanted[:12], limit=3)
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


@app.get("/api/profile")
async def profile(entity: str) -> dict:
    """Everything the archive holds on one name: its reports in time order, who published them,
    the names that appear with it, and the facts SelfGraph extracted about it, each with the
    sentence it came from. Read from HydraDB with a few hops from the entity's node."""
    graph: GraphRetriever = state["graph"]
    if entity not in graph.entity_names:
        raise HTTPException(404, "Pick a name from the suggestions.")
    started = time.perf_counter()
    reports = await _reports_naming(graph, entity)
    by_date = sorted(reports, key=lambda a: graph.articles[a]["published_at"])
    timeline = [{**graph.articles[a], "about": reports[a], "quote": _quote(graph, entity, a)} for a in by_date]

    # Who and what appears in the same reports: one hop out from those reports.
    together: dict[str, dict[str, bool]] = defaultdict(dict)
    pool = sorted(reports, key=lambda a: (not reports[a], graph.articles[a]["published_at"]))[:150]
    if pool:
        rows = await graph.cypher(
            "MATCH (a:Article)-[r:RELATES]->(e:Entity) WHERE a.id IN $ids AND (r.etype = 'MENTIONS' OR r.etype = 'ABOUT') "
            "AND r.is_current = true RETURN a.sid AS article, e.sid AS entity, r.etype AS kind",
            ids=[graph.key(a) for a in pool],
        )
        for row in rows:
            other, article = row["entity"], row["article"]
            if other == entity or other not in graph.entity_names:
                continue
            if re.sub(r"[^a-z0-9]+", " ", graph.entity_names[other].lower()).strip() in graph.known_publications:
                continue
            together[other][article] = together[other].get(article, False) or row["kind"] == "ABOUT"
    ranked = sorted(
        together,
        key=lambda e: (-sum(about and reports[a] for a, about in together[e].items()), -len(together[e]), e),
    )
    company = []
    words = lambda name: set(re.findall(r"[a-z0-9]+", name.lower()))  # noqa: E731
    for other in ranked:
        named = [a for a in together[other] if graph.names(other, a)]
        if any(words(graph.entity_names[other]) <= words(c["name"]) for c in company):
            continue  # "Singh" beside "Nishad Singh", or a second node with a name already listed
        if len(named) >= 2 or (named and len(reports) < 4):
            strong = sum(together[other][a] and reports[a] for a in named)
            company.append({**_node(graph, other), "reports": len(named), "strong": strong})
        if len(company) == 14:
            break

    # The facts SelfGraph extracted with this entity at one end, each traced to its source report.
    key = graph.key(entity)
    outward, inward = await asyncio.gather(
        graph.cypher("MATCH (x:Entity {id: $id})-[r:RELATES]->(y:Entity) WHERE r.is_current = true RETURN r.etype AS type, y.sid AS other, r.sid AS relation", id=key),
        graph.cypher("MATCH (y:Entity)-[r:RELATES]->(x:Entity {id: $id}) WHERE r.is_current = true RETURN r.etype AS type, y.sid AS other, r.sid AS relation", id=key),
    )
    wanted = []
    for rows, forward in ((outward, True), (inward, False)):
        for row in rows:
            other = row["other"]
            if row["type"] not in STRUCTURE and other in graph.entity_names and other != entity:
                wanted.append((entity, row["type"], other, row["relation"]) if forward else (other, row["type"], entity, row["relation"]))
    wanted.sort(key=lambda w: (-graph.entity_reports.get(w[2] if w[0] == entity else w[0], 0), w[1]))
    facts = await _grounded_facts(graph, wanted[:60], limit=24)

    publishers = Counter(graph.articles[a]["publisher"] for a in reports).most_common()
    return {
        "entity": {**_node(graph, entity), "also": [f for f in graph.entity_forms.get(entity, []) if f != graph.entity_names[entity]][:8]},
        "reports": len(reports),
        "about": sum(reports.values()),
        "publishers": [{"name": name, "reports": n} for name, n in publishers],
        "first": graph.articles[by_date[0]]["date"] if by_date else "",
        "last": graph.articles[by_date[-1]]["date"] if by_date else "",
        "timeline": timeline[:150],
        "company": company,
        "facts": facts,
        "ms": round((time.perf_counter() - started) * 1000),
    }


@app.get("/api/benchmark")
async def benchmark() -> dict:
    path = config.RESULTS / "summary.json"
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}


@app.get("/healthz")
async def healthz() -> dict:
    return {"ok": True}


@app.get("/")
async def index() -> FileResponse:
    # Always fetch the page fresh, so a visitor never sees an old version after an update.
    return FileResponse(STATIC / "index.html", headers={"Cache-Control": "no-cache"})


app.mount("/static", StaticFiles(directory=STATIC), name="static")
