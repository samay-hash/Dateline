"""Graph retrieval: walk HydraDB from what the question names to the passages that answer it.

A question in news analysis nearly always says where to look: a publisher, a date, the
people and companies involved. A vector index can only compare the whole sentence to each
passage. The graph resolves each of those references as a hop:

    question names a publisher ──▶ (Publisher) ◀─PUBLISHED_BY─ (Article) ─PUBLISHED_ON─▶ (Day)
    question names an entity   ──▶ (entity)    ◀─ABOUT / MENTIONS─ (Article)
    (Article) ─ABOUT─▶ (entity) ◀─ABOUT─ (Article)        what two reports have in common

Each report the question refers to ("the TechCrunch report published on November 6") becomes
a slot. A slot is filled by intersecting the publisher's articles with the day's articles,
then ranking what is left by the entities and words the question uses near that reference.

Per question, live against HydraDB over Bolt:
  1. hop from every named publisher to its articles, and from every named day to its articles;
  2. hop from the entities the question names to the articles that mention them;
  3. fill each slot with its best articles;
  4. hop from the chosen articles to what they are about, to find what links them;
  5. quote the best passages of the chosen articles (the Chunk nodes SelfGraph stored).

Entity names, article headers and passage text are read from HydraDB once at start-up.
No embeddings are used anywhere in this path.
"""

from __future__ import annotations

import asyncio
import json
import math
import re
import time
from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import date, timedelta

import numpy as np
from neo4j import AsyncGraphDatabase
from selfgraph.stores.hydradb import _sk as vertex_key  # SelfGraph's HydraDB vertex id for (namespace, id)

from . import config, llm
from .bm25 import BM25, tokenize
from .data import Question
from .graph_store import open_graph
from .dates import find_dates
from .names import is_proper, occurrences
from .retrieval import Retrieval, Retriever

ENTITY_TYPES = ["Person", "Organization", "Team", "Product", "Event", "Place", "Work"]
MONTHS = {
    m: i + 1
    for i, m in enumerate(
        "january february march april may june july august september october november december".split()
    )
}
_TOKEN = re.compile(r"[A-Za-z0-9]+(?:[.'’&-][A-Za-z0-9]+)*")
# Words that start questions or name months: capitalised, but never an entity on their own.
_NOT_A_NAME = frozenset(
    """did does do is are was were has have had which who whom whose what when where why how between after before
    considering given based according both the a an in on at of and or but if while as this that these those
    there it its their his her """.split()
) | set(MONTHS)

_CLAUSE_BREAK = re.compile(r",|;|\s(?=(?:while|whereas|whilst)\s)|\s(?=and\s+(?:the|a|an|another)\s)|\s(?=compared\s+to\s)")
_BACKWARD = re.compile(r"(?:and\s+)?(?:as\s+)?(?:according to|reported by|stated by|mentioned by|covered by|discussed by|per)\b")

# A publisher typed in lower case whose name is also an ordinary word ("fortune", "wired", "the age")
# counts only next to words like these.
_CUE_BEFORE = re.compile(r"(?:according to|reported by|reported in|published by|published in|covered by|as per)\s+(?:the\s+)?$")
_CUE_AFTER = re.compile(r"^(?:'s|’s)?\s+(?:report|article|piece|story|coverage|review|interview|said|says|say|wrote|writes|reported|published|claim|covered)")

# A date written without a year ("on November 16th") is often when something happened, not when a
# report came out. Beside a publisher it dates the report only with one of these words close by.
_DATED_BEFORE = re.compile(r"\b(?:publish\w*|report\w*|article|piece|story|stories|coverage|dated|wrote|writes|said|says|covered|posted|edition|issue)\b")
_DATED_AFTER = re.compile(r"^\s*(?:report|article|piece|story|coverage|edition|issue)\b")

_NAME = r"((?:[A-Z][\w&.'’-]*)(?:\s+(?:[A-Z][\w&.'’-]*|of|and|&)){0,4})"
_PUBLICATION = [
    re.compile(
        r"(?:article|report|piece|story|review|coverage|analysis|interview|feature|post|study)s?\s+(?:published\s+)?"
        r"(?:from|by|in|at)\s+(?:the\s+)?['\"‘“]?" + _NAME
    ),
    re.compile(r"['\"‘“]?" + _NAME + r"['\"’”]?(?:'s|’s)?\s+(?:article|report|piece|story|review|coverage|interview|feature)\b"),
    re.compile(
        r"(?:according to|as reported by|reported by|published by|as stated by|as mentioned by|covered by)\s+"
        r"(?:an?\s+)?(?:the\s+)?['\"‘“]?" + _NAME
    ),
]


_SENTENCE_END = re.compile(r"(?<=[.!?])[\"”’)\]]*\s+(?=[\"“‘(\[]?[A-Z0-9])|\n+")


def split_sentences(text: str) -> list[str]:
    """Cut article text into sentences. Each is a slice of the original text, so quotes stay verbatim."""
    out: list[str] = []
    start = 0
    for match in _SENTENCE_END.finditer(text):
        piece = text[start : match.end()].strip()
        start = match.end()
        if not piece:
            continue
        if len(piece.split()) >= 3 or not out:
            out.append(piece)
        else:  # "Dr." or a stray fragment: keep it with the sentence before
            out[-1] = out[-1] + " " + piece
    tail = text[start:].strip()
    if tail:
        out.append(tail)
    return out


@dataclass
class Options:
    max_articles: int = 5  # articles quoted per question
    per_slot: int = 3  # most articles kept for one reference
    lead_chars: int = 8000  # characters quoted from the slots' best articles, shared equally between them
    other_sentences: int = 2  # sentences quoted from a slot's other articles
    window: int = 1  # neighbouring sentences kept on each side of a quoted sentence
    global_chunks: int = 3  # passages added by plain keyword match on the whole question, as a safety net
    w_text: float = 1.0  # weight of the article's best passage
    w_title: float = 0.2  # weight of its title
    w_entity: float = 0.2  # weight of the entity hops
    floor: float = 0.3  # weight, for a slot, of question words outside that slot's clause
    text_mode: str = "chunk"  # article text score: its best "chunk", or the sum of its best 3 sentences ("sent3")
    keep_ratio: float = 0.7  # a slot's further articles must score this share of its best one
    use_publishers: bool = True
    use_days: bool = True
    use_entities: bool = True
    proximity: bool = True
    graph_notes: bool = True  # add the timeline and shared-entity lines to the context
    llm_resolve: bool = False  # let the model pick each slot's report among the graph's candidates
    resolve_k: int = 6  # candidates shown to the model per slot


VARIANTS = {
    "graph": Options(),
    "graph-12k": Options(lead_chars=12000),
    "graph-16k": Options(lead_chars=16000),
    "graph-nonet": Options(global_chunks=0),
    "graph-noentities": Options(use_entities=False),
    "graph-nodays": Options(use_days=False),
    "graph-nopublishers": Options(use_publishers=False, use_days=False),
    "graph-nonotes": Options(graph_notes=False),
    "graph-resolve": Options(llm_resolve=True),
    "graph-resolve-24k": Options(llm_resolve=True, lead_chars=24000),
    "graph-resolve-nonotes": Options(llm_resolve=True, graph_notes=False),
    "graph-noproximity": Options(proximity=False),
    "graph-textonly": Options(use_publishers=False, use_days=False, use_entities=False, graph_notes=False),
}


@dataclass
class Slot:
    """One report the question refers to: where it was published and, if stated, when."""

    publishers: frozenset[str] | None
    day: str | None
    position: float  # where in the question, in words
    span: tuple[int, int] = (0, 0)  # the words naming the publisher, so they are not linked as entities
    days: tuple[str, ...] = ()  # a range of days ("between Nov 15 and Nov 22", "in November") instead of one

    @property
    def when(self) -> str:
        return self.day or (f"{self.days[0]} to {self.days[-1]}" if self.days else "")


def _fold(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", text.lower()).strip()


def _near(day: str) -> list[str]:
    d = date.fromisoformat(day)
    return [(d + timedelta(days=k)).isoformat() for k in (-1, 0, 1)]


class GraphRetriever:
    def __init__(self, options: Options):
        self.options = options
        self.ns = config.NAMESPACE
        self.driver = AsyncGraphDatabase.driver(config.HYDRADB_URI, auth=("neo4j", config.hydradb_token()))
        self.graph = open_graph()
        self._ready: asyncio.Lock | None = None
        self.loaded = False
        self._names: dict[tuple[str, str], list[str]] = {}
        self.last_ms = 0.0

    def key(self, sid: str) -> int:
        return vertex_key(self.ns, sid)

    async def cypher(self, query: str, **params) -> list[dict]:
        started = time.perf_counter()
        async with self.driver.session(database="default") as session:
            result = await session.run(query, params)
            rows = [record.data() async for record in result]
        self.last_ms = round((time.perf_counter() - started) * 1000, 1)
        return rows

    async def close(self) -> None:
        await self.driver.close()
        await self.graph.close()

    # ---- start-up: read names, headers and passage text from HydraDB once ------------

    async def load(self) -> None:
        if self._ready is None:
            self._ready = asyncio.Lock()
        async with self._ready:
            if self.loaded:
                return
            await self.graph.initialize()
            rows = await self.cypher(
                "MATCH (a:Article)-[r:RELATES]->(p:Publisher) WHERE r.etype = 'PUBLISHED_BY' AND NOT a.ns <> $ns "
                "RETURN a.sid AS article, a.doc AS doc, p.sid AS publisher, p.name AS name",
                ns=self.ns,
            )
            self.articles: dict[str, dict] = {}
            self.publisher_names: dict[str, str] = {}
            for row in rows:
                doc = json.loads(row["doc"])
                props = json.loads(doc.get("properties_json") or "{}")
                self.articles[row["article"]] = {
                    "id": props.get("article_id", row["article"].split(":", 1)[1]),
                    "title": doc["name"],
                    "publisher": row["name"],
                    "publisher_id": row["publisher"],
                    "published_at": props.get("published_at", ""),
                    "date": props.get("date", ""),
                    "url": props.get("url", ""),
                }
                self.publisher_names[row["publisher"]] = row["name"]
            self.article_ids = sorted(self.articles)
            self.article_row = {a: i for i, a in enumerate(self.article_ids)}
            self.title_bm25 = BM25([self.articles[a]["title"] for a in self.article_ids])

            # A question may use the short form of a publisher ("The Independent", "BBC News").
            self.publisher_aliases: dict[str, set[str]] = defaultdict(set)
            for sid, name in self.publisher_names.items():
                self.publisher_aliases[name.lower()].add(sid)
                head = re.split(r"\s+[-|:]\s+", name)[0].strip()
                if len(head) >= 4:
                    self.publisher_aliases[head.lower()].add(sid)
                if head.lower().endswith(".com"):
                    self.publisher_aliases[head.lower()[:-4]].add(sid)
            self.alias_order = sorted(self.publisher_aliases, key=len, reverse=True)
            self.known_publications = {_fold(a) for a in self.publisher_aliases}

            # Every entity name and alias SelfGraph extracted, for linking question words to nodes.
            entities = await self.cypher(
                "MATCH (n:Entity) WHERE NOT n.ns <> $ns RETURN n.sid AS sid, n.type AS type, n.doc AS doc", ns=self.ns
            )
            self.entity_names: dict[str, str] = {}
            self.entity_forms: dict[str, list[str]] = {}
            self.name_index: dict[str, set[str]] = defaultdict(set)
            for row in entities:
                if row["type"] not in ENTITY_TYPES:
                    continue
                doc = json.loads(row["doc"])
                forms = [n for n in dict.fromkeys([doc["name"], *(doc.get("aliases") or [])]) if is_proper(n)]
                self.entity_names[row["sid"]] = doc["name"]
                self.entity_forms[row["sid"]] = forms
                for name in forms:
                    self.name_index[_fold(name)].add(row["sid"])

            versions = await self.cypher(
                "MATCH (s:Source)-[r:RELATES]->(v:SourceVersion) WHERE r.etype = 'HAS_VERSION' AND NOT s.ns <> $ns "
                "RETURN s.sid AS source, v.sid AS version",
                ns=self.ns,
            )
            article_of_version = {row["version"]: "article:" + row["source"].split(":", 1)[1] for row in versions}
            chunks = await self.cypher("MATCH (c:Chunk) WHERE NOT c.ns <> $ns RETURN c.sid AS sid, c.doc AS doc", ns=self.ns)
            self.chunk_ids: list[str] = []
            self.chunk_text: list[str] = []
            self.chunk_article: list[str] = []
            self.chunk_index: list[int] = []
            chunk_start: list[int] = []
            for row in sorted(chunks, key=lambda r: r["sid"]):
                article = article_of_version.get(row["sid"].rsplit(":chunk:", 1)[0])
                if article not in self.articles:
                    continue
                doc = json.loads(row["doc"])
                self.chunk_ids.append(row["sid"])
                self.chunk_text.append(doc["text"])
                self.chunk_article.append(article)
                self.chunk_index.append(int(doc.get("index", 0)))
                chunk_start.append(int(doc.get("start_offset", 0)))
            self.bm25 = BM25(self.chunk_text)
            self.chunks_of: dict[str, list[int]] = defaultdict(list)
            for i, article in enumerate(self.chunk_article):
                self.chunks_of[article].append(i)
            # Sentences, cut from each article's text as rebuilt from its chunks' offsets.
            self.sentences: list[str] = []
            self.sentences_of: dict[str, list[int]] = {}
            self.article_text: dict[str, str] = {}
            for article, indexes in self.chunks_of.items():
                body = ""
                for i in sorted(indexes, key=lambda i: chunk_start[i]):
                    body = body[: chunk_start[i]] + self.chunk_text[i] if chunk_start[i] <= len(body) else body + " " + self.chunk_text[i]
                self.article_text[article] = self.articles[article]["title"] + "\n" + body
                first = len(self.sentences)
                self.sentences.extend(split_sentences(body))
                self.sentences_of[article] = list(range(first, len(self.sentences)))
            self.sentence_bm25 = BM25(self.sentences)

            # How many reports name each entity, from the MENTIONS edges, a batch of articles at a time
            # (HydraDB ends a query after 30 seconds, so the whole graph is not read in one).
            self.entity_reports: Counter = Counter()
            for i in range(0, len(self.article_ids), 60):
                rows = await self.cypher(
                    "MATCH (a:Article)-[r:RELATES]->(e:Entity) WHERE a.id IN $ids AND r.etype = 'MENTIONS' "
                    "AND r.is_current = true RETURN e.sid AS entity",
                    ids=[self.key(a) for a in self.article_ids[i : i + 60]],
                )
                self.entity_reports.update(row["entity"] for row in rows)

            # What the archive covers, and which lower-case words are ordinary in it: a question typed
            # without capitals can then still name a publisher ("techcrunch") or an entity ("openai").
            days = sorted(meta["date"] for meta in self.articles.values() if meta["date"])
            self.first_day = date.fromisoformat(days[0]) if days else date.today()
            self.last_day = date.fromisoformat(days[-1]) if days else date.today()
            lower = Counter()
            for text in self.article_text.values():
                lower.update(re.findall(r"(?<![A-Za-z0-9])[a-z][a-z0-9'’-]+", text))
            self.common_lower = {word for word, n in lower.items() if n >= 5}
            everything = "\n".join(self.article_text.values())
            self.ordinary_aliases = {
                alias
                for alias in self.publisher_aliases
                if len(re.findall(r"(?<![A-Za-z0-9])" + re.escape(alias) + r"(?![A-Za-z0-9])", everything)) >= 3
            }
            self.loaded = True

    # ---- reading the question --------------------------------------------------------

    def publisher_mentions(self, query: str, spans: list[tuple[int, int]]) -> list[tuple[int, int, frozenset[str]]]:
        """Each place the question names a publisher: (first word, word after the last, Publisher nodes it can mean)."""
        text = lowered = query.lower()
        found = []
        maybe = []  # lower-case mentions of a publisher whose name is also an ordinary word
        for alias in self.alias_order:
            pattern = re.compile(r"(?<![a-z0-9])" + re.escape(alias) + r"(?![a-z0-9])")
            for match in pattern.finditer(text):
                original = query[match.start() : match.end()]
                first = next((c for c in original if c.isalnum()), "")
                start = int(self._word_at(spans, match.start()))
                end = max(start + 1, int(self._word_at(spans, match.end())))
                mention = (start, end, frozenset(self.publisher_aliases[alias]))
                if first.islower() and alias in self.ordinary_aliases:
                    # "fortune" the noun, not Fortune the magazine, unless the words around say so.
                    if not (_CUE_BEFORE.search(lowered[: match.start()]) or _CUE_AFTER.match(lowered[match.end() :])):
                        maybe.append(mention)
                        continue
                text = text[: match.start()] + " " * (match.end() - match.start()) + text[match.end() :]
                found.append(mention)
        # A question typed with no capitals that already names one publisher: the other is one too.
        if found and not any(c.isupper() for c in query):
            found += [m for m in maybe if not any(m[0] < f[1] and f[0] < m[1] for f in found)]
        return sorted(found, key=lambda m: m[0])

    @staticmethod
    def _word_at(spans: list[tuple[int, int]], offset: int) -> float:
        for i, (start, end) in enumerate(spans):
            if end > offset:
                return float(i)
        return float(len(spans))

    async def resolve(
        self, query: str, slots: list[Slot], shortlist: list[list[str]], scores_of: dict[int, np.ndarray]
    ) -> tuple[dict[int, str], tuple[int, int]]:
        """Ask the model which shortlisted report each reference in the question means.

        The graph has already narrowed 609 articles to a few per reference. The model sees each
        candidate's title, date and two best-matching sentences, and answers with one number per
        reference. A reference it cannot place keeps the graph's own ranking.
        """
        letters = "ABCDE"
        blocks = []
        for index, slot in enumerate(slots):
            where = " or ".join(sorted(self.publisher_names[p] for p in slot.publishers)) if slot.publishers else "any publisher"
            when = f", published on {slot.day}" if slot.day else f", published from {slot.when}" if slot.days else ""
            lines = [f"Reference {letters[index]}: a report from {where}{when}", f"Candidates for {letters[index]}:"]
            for n, article in enumerate(shortlist[index], 1):
                meta = self.articles[article]
                scores = scores_of[index]
                best = sorted(self.sentences_of.get(article, []), key=lambda i: (-float(scores[i]), i))[:2]
                excerpt = " ... ".join(self.sentences[i][:240] for i in sorted(best))
                lines.append(f"{n}. \"{meta['title']}\" ({meta['publisher']}, {meta['date']}): {excerpt}")
            blocks.append("\n".join(lines))
        prompt = (
            "A question about news reports refers to specific reports. For each reference below, choose the "
            "candidate that is the report the question means, judging by what the question says about it.\n\n"
            f"Question: {query}\n\n" + "\n\n".join(blocks) + "\n\n"
            "Reply with one line per reference and nothing else, in the form `A: 2`. "
            "Use 0 when none of the candidates fits."
        )
        result = await llm.complete(prompt, max_tokens=2000)
        picks: dict[int, str] = {}
        for letter, number in re.findall(r"\b([A-E])\s*[:=]\s*(\d)", result.text):
            index, n = letters.index(letter), int(number)
            if index < len(shortlist) and 1 <= n <= len(shortlist[index]) and index not in picks:
                picks[index] = shortlist[index][n - 1]
        return picks, (result.input_tokens, result.output_tokens)

    def names(self, entity: str, article: str) -> list[str]:
        """The proper names of the entity that the article's text actually uses."""
        key = (entity, article)
        if key not in self._names:
            text = self.article_text.get(article, "")
            # A plain substring test rules most forms out before the whole-word check.
            self._names[key] = [f for f in self.entity_forms.get(entity, []) if f in text and occurrences(text, [f])]
        return self._names[key]

    def link_entities(self, tokens: list[str], relaxed: bool = False) -> list[tuple[str, float]]:
        """Entities the question names, longest name first, as (entity id, word position).

        A one-word name must be capitalised. In a question typed entirely in lower case
        (`relaxed`) it may instead be any word the archive does not use as an ordinary word.
        """
        folded = [_fold(re.sub(r"['’]s$", "", t)) for t in tokens]
        linked: list[tuple[str, float]] = []
        i = 0
        while i < len(tokens):
            match = None
            for size in range(min(6, len(tokens) - i), 0, -1):
                if size == 1:
                    plain = relaxed and len(folded[i]) >= 4 and tokens[i].lower() not in self.common_lower
                    if not (tokens[i][0].isupper() or plain) or folded[i] in _NOT_A_NAME or len(folded[i]) < 3:
                        continue
                ids = self.name_index.get(" ".join(f for f in folded[i : i + size] if f))
                if ids:
                    match = (size, ids)
                    break
            if match:
                for entity in match[1]:
                    linked.append((entity, i + (match[0] - 1) / 2))
                i += match[0]
            else:
                i += 1
        return linked

    def unknown_publications(self, query: str) -> list[str]:
        """Publications the question cites that have no article in the graph."""
        out = []
        for pattern in _PUBLICATION:
            for match in pattern.finditer(query):
                name = re.sub(r"\s+(?:and|of|&)$", "", match.group(1).strip(" '\"’”.,")).strip(" '\"’”.,")
                name = re.sub(r"(?:'s|’s)$", "", re.sub(r"^The\s+", "", name))
                folded = _fold(name)
                if not folded or folded in _NOT_A_NAME or folded.split()[0] in MONTHS:
                    continue
                if any(folded == k or folded in k or k in folded for k in self.known_publications):
                    continue
                if name not in out:
                    out.append(name)
        return out

    def slots(self, query: str, spans: list[tuple[int, int]]) -> list[Slot]:
        """One slot per report the question refers to: a publisher mention, with its date when one is given."""
        opt = self.options
        mentions = self.publisher_mentions(query, spans) if opt.use_publishers else []
        dates: list[tuple[float, tuple[str, ...]]] = []
        if opt.use_days:
            for m in find_dates(query, self.first_day, self.last_day):
                written_year = re.search(r"\d{4}", query[m.start : m.end]) is not None
                before = " ".join(query[: m.start].lower().split()[-6:])
                cued = _DATED_BEFORE.search(before) is not None or _DATED_AFTER.match(query[m.end :].lower()) is not None
                if mentions and not (written_year or cued):
                    continue  # an event's date, not a report's: left to the text match
                dates.append((self._word_at(spans, m.start), m.days))
        attached: dict[int, list[tuple[float, tuple[str, ...]]]] = defaultdict(list)
        loose: list[tuple[float, tuple[str, ...]]] = []
        for position, day in dates:
            before = [i for i, m in enumerate(mentions) if m[0] <= position]
            if before and position - mentions[before[-1]][0] <= 30:
                attached[before[-1]].append((position, day))
            elif mentions:
                nearest = min(range(len(mentions)), key=lambda i: abs(mentions[i][0] - position))
                attached[nearest].append((position, day))
            else:
                loose.append((position, day))
        slots: list[Slot] = []
        for i, (start, end, publishers) in enumerate(mentions):
            if attached[i]:
                many = len(attached[i]) > 1
                for date_position, days in attached[i]:
                    slots.append(self._slot(publishers, days, date_position if many else float(start), (start, end)))
            else:
                slots.append(Slot(publishers, None, float(start), (start, end)))
        slots += [self._slot(None, days, position, (0, 0)) for position, days in loose]
        return slots[:5]

    @staticmethod
    def _slot(publishers: frozenset[str] | None, days: tuple[str, ...], position: float, span: tuple[int, int]) -> Slot:
        if len(days) == 1:
            return Slot(publishers, days[0], position, span)
        return Slot(publishers, None, position, span, days)

    def clause_owners(self, query: str, spans: list[tuple[int, int]], slots: list[Slot]) -> list[set[int]]:
        """For every word of the question, the slots it describes.

        The question is cut into clauses at commas and at words such as "while" or "and the".
        A clause that names a publisher describes that slot. A clause that names none joins the
        clause after it when that one opens with "according to" or "as reported by" (the
        description came first), and otherwise the clause before it.
        """
        protected = [(m.start, m.end) for m in find_dates(query, self.first_day, self.last_day)]
        cuts = [0]
        for match in _CLAUSE_BREAK.finditer(query):
            if not any(a <= match.start() < b for a, b in protected):
                cuts.append(match.start() + 1)
        cuts.append(len(query) + 1)
        clause_of = []
        for start, _ in spans:
            clause_of.append(max(i for i, c in enumerate(cuts[:-1]) if c <= start))
        count = len(cuts) - 1
        owners: list[set[int]] = [set() for _ in range(count)]
        for index, slot in enumerate(slots):
            word = min(int(slot.position), len(spans) - 1)
            owners[clause_of[word]].add(index)
            if slot.span != (0, 0):
                owners[clause_of[min(slot.span[0], len(spans) - 1)]].add(index)
        named = [bool(o) for o in owners]
        text_of = [query[cuts[i] : cuts[i + 1] - 1].strip(" ,;").lower() for i in range(count)]
        for i in range(count):
            if named[i]:
                continue
            after = next((j for j in range(i + 1, count) if named[j]), None)
            before = next((j for j in range(i - 1, -1, -1) if owners[j]), None)
            if after is not None and (before is None or (after == i + 1 and _BACKWARD.match(text_of[after]))):
                owners[i] = set(owners[after])
            elif before is not None:
                owners[i] = set(owners[before])
        return [owners[c] for c in clause_of]

    # ---- retrieval -------------------------------------------------------------------

    async def retrieve(self, question: Question) -> Retrieval:
        await self.load()
        started = time.perf_counter()
        opt = self.options
        query = question.query
        trace: dict = {"hops": []}

        spans = [(m.start(), m.end()) for m in _TOKEN.finditer(query)]
        tokens = [query[s:e] for s, e in spans]
        slots = self.slots(query, spans)
        owners = self.clause_owners(query, spans, slots) if slots else []
        named = {i for slot in slots for i in range(*slot.span)}  # words that name a publisher
        relaxed = not any(c.isupper() for c in query)  # typed without capitals
        linked = [(e, p) for e, p in self.link_entities(tokens, relaxed) if int(p) not in named] if opt.use_entities else []

        # Hop 1: Publisher <-PUBLISHED_BY- Article and Day <-PUBLISHED_ON- Article.
        publisher_articles: dict[str, set[str]] = defaultdict(set)
        publisher_ids = sorted({p for slot in slots if slot.publishers for p in slot.publishers})
        if publisher_ids:
            rows = await self.cypher(
                "MATCH (p:Publisher)<-[r:RELATES]-(a:Article) WHERE p.id IN $ids AND r.etype = 'PUBLISHED_BY' "
                "RETURN p.sid AS publisher, a.sid AS article",
                ids=[self.key(p) for p in publisher_ids],
            )
            for row in rows:
                publisher_articles[row["publisher"]].add(row["article"])
            trace["hops"].append({"hop": "Publisher ← PUBLISHED_BY ← Article", "what": "reports by the publishers named", "from": len(publisher_ids), "reached": len(rows), "ms": self.last_ms})
        day_articles: dict[str, set[str]] = defaultdict(set)
        days = sorted({d for slot in slots if slot.day for d in _near(slot.day)} | {d for slot in slots for d in slot.days})
        if days:
            rows = await self.cypher(
                "MATCH (d:Day)<-[r:RELATES]-(a:Article) WHERE d.id IN $ids AND r.etype = 'PUBLISHED_ON' "
                "RETURN d.name AS day, a.sid AS article",
                ids=[self.key(f"day:{d}") for d in days],
            )
            for row in rows:
                day_articles[row["day"]].add(row["article"])
            trace["hops"].append({"hop": "Day ← PUBLISHED_ON ← Article", "what": "reports published on the dates named", "from": len(days), "reached": len(rows), "ms": self.last_ms})

        # Hop 2: entity <-ABOUT|MENTIONS- Article for every entity the question names.
        mentions: dict[str, dict[str, bool]] = defaultdict(dict)
        entity_ids = sorted({e for e, _ in linked})
        if entity_ids:
            rows = await self.cypher(
                "MATCH (e:Entity)<-[r:RELATES]-(a:Article) WHERE e.id IN $ids AND (r.etype = 'MENTIONS' OR r.etype = 'ABOUT') "
                "AND r.is_current = true RETURN e.sid AS entity, a.sid AS article, r.etype AS kind",
                ids=[self.key(e) for e in entity_ids],
            )
            for row in rows:
                if not self.names(row["entity"], row["article"]):
                    continue  # an edge left by a merge on a generic alias: the article never names this entity
                seen = mentions[row["entity"]]
                seen[row["article"]] = seen.get(row["article"], False) or row["kind"] == "ABOUT"
            trace["hops"].append({"hop": "entity ← ABOUT | MENTIONS ← Article", "what": "reports that mention the names in the question", "from": len(entity_ids), "reached": len(rows), "ms": self.last_ms})
        total = max(len(self.articles), 1)
        idf = {e: math.log(1 + total / len(where)) for e, where in mentions.items() if where}

        # Words of the question with their positions. A word counts fully for the slots its
        # clause describes and only a little for the others.
        term_positions: dict[str, list[int]] = defaultdict(list)
        for i, token in enumerate(tokens):
            if i in named:
                continue
            for term in tokenize(token):
                term_positions[term].append(i)

        def weight(positions: list[float], index: int | None) -> float:
            if index is None or not opt.proximity or len(slots) < 2:
                return 1.0
            return 1.0 if any(index in owners[min(int(p), len(owners) - 1)] for p in positions) else opt.floor

        pool_sizes: dict[int, int] = {}

        def rank(index: int | None) -> tuple[list[str], dict[str, float], np.ndarray]:
            slot = slots[index] if index is not None else None
            pool = set(self.articles)
            if slot is not None and slot.publishers:
                pool = set().union(*(publisher_articles[p] for p in slot.publishers)) & pool
            if slot is not None and slot.day:
                exact = pool & day_articles[slot.day]
                near = pool & set().union(*(day_articles[d] for d in _near(slot.day)))
                pool = exact or near or pool
            if slot is not None and slot.days:
                within = pool & set().union(*(day_articles[d] for d in slot.days))
                pool = within or pool
            if index is not None:
                pool_sizes[index] = len(pool)
            weights = {term: weight(positions, index) for term, positions in term_positions.items()}
            sentence_scores = self.sentence_bm25.weighted_scores(weights)
            title_scores = self.title_bm25.weighted_scores(weights)
            if opt.text_mode == "sent3":
                text = {a: float(np.sort(sentence_scores[self.sentences_of[a]])[-3:].sum()) if self.sentences_of.get(a) else 0.0 for a in pool}
            else:
                passage_scores = self.bm25.weighted_scores(weights)
                text = {a: float(passage_scores[self.chunks_of[a]].max()) if self.chunks_of[a] else 0.0 for a in pool}
            title = {a: float(title_scores[self.article_row[a]]) for a in pool}
            entity: dict[str, float] = defaultdict(float)
            for e, position in linked:
                for article, about in mentions.get(e, {}).items():
                    if article in pool:
                        entity[article] += weight([position], index) * idf[e] * (1.6 if about else 1.0)
            top_text, top_title, top_entity = (max(d.values(), default=0.0) or 1.0 for d in (text, title, entity))
            score = {
                a: opt.w_text * text[a] / top_text + opt.w_title * title[a] / top_title + opt.w_entity * entity.get(a, 0.0) / top_entity
                for a in pool
            }
            return sorted(pool, key=lambda a: (-score[a], a)), score, sentence_scores

        # Fill each slot, best article of every slot first.
        chosen: list[str] = []
        owner: dict[str, tuple[int, int]] = {}  # article -> (slot index, rank inside the slot)
        scores_of: dict[int, np.ndarray] = {}
        article_score: dict[str, float] = {}
        groups: list[int | None] = list(range(len(slots))) or [None]
        ranked: list[list[str]] = []
        shortlist: list[list[str]] = []
        slot_scores: list[dict[str, float]] = []
        for index, group in enumerate(groups):
            order, score, passage_scores = rank(group)
            shortlist.append(order[: opt.resolve_k])
            slot_scores.append(score)
            scores_of[index] = passage_scores
        # Optionally the model reads each slot's shortlist and says which report the question means.
        picks: dict[int, str] = {}
        if opt.llm_resolve and slots:
            resolve_started = time.perf_counter()
            picks, usage = await self.resolve(query, slots, shortlist, scores_of)
            trace["llm_input_tokens"], trace["llm_output_tokens"] = usage
            trace["resolve"] = {
                "ms": round((time.perf_counter() - resolve_started) * 1000),
                "shown": [len(candidates) for candidates in shortlist],
                "picked": {str(index): self.articles[article]["id"] for index, article in picks.items()},
            }
        for index, order in enumerate(shortlist):
            score = slot_scores[index]
            if index in picks:
                order = [picks[index]] + [a for a in order if a != picks[index]]
                order = order[:2]  # the model's choice, and the graph's own first choice when they differ
            else:
                # Beyond its best article, a slot keeps only articles that score close to it.
                best = score[order[0]] if order else 0.0
                order = [a for n, a in enumerate(order[: opt.per_slot]) if n == 0 or score[a] >= opt.keep_ratio * best]
            ranked.append(order)
            for a in order:
                article_score.setdefault(a, score[a])
        for depth in range(opt.per_slot):
            for index, order in enumerate(ranked):
                if depth < len(order) and order[depth] not in owner and len(chosen) < opt.max_articles:
                    chosen.append(order[depth])
                    owner[order[depth]] = (index, depth)

        # Hop 3: what the chosen articles are about, and which of it they share.
        shared: list[dict] = []
        if opt.graph_notes and len(chosen) >= 2:
            rows = await self.cypher(
                "MATCH (a:Article)-[r:RELATES]->(e:Entity) WHERE a.id IN $ids AND r.etype = 'ABOUT' AND r.is_current = true "
                "RETURN a.sid AS article, e.sid AS entity, e.name AS name, e.type AS type",
                ids=[self.key(a) for a in chosen],
            )
            holders: dict[str, set[str]] = defaultdict(set)
            info: dict[str, tuple[str, str]] = {}
            for row in rows:
                holders[row["entity"]].add(row["article"])
                info[row["entity"]] = (row["name"], row["type"])
            for entity, where in sorted(holders.items(), key=lambda kv: (-len(kv[1]), kv[0])):
                if len(where) < 2 or info[entity][1] not in ENTITY_TYPES:
                    continue
                common = set.intersection(*(set(self.names(entity, a)) for a in where))
                common = {form for form in common if _fold(form) not in self.known_publications}
                if not common:
                    continue  # no one name is used by all of them: not the same thing
                name = info[entity][0] if info[entity][0] in common else max(common, key=len)
                shared.append({"entity": entity, "name": name, "type": info[entity][1], "articles": sorted(where)})
            trace["hops"].append({"hop": "Article → ABOUT → entity ← ABOUT ← Article", "what": "what the chosen reports are about", "from": len(chosen), "reached": len(rows), "ms": self.last_ms})

        # Quote each chosen article: its sentences that best match the slot's clause, with neighbours.
        passages: list[str] = []
        quoted_ids: list[str] = []
        quoted_articles: list[str] = []
        quoted_whole: set[str] = set()
        leads = sum(1 for a in chosen if owner[a][1] == 0)
        for article in chosen:
            scores = scores_of[owner[article][0]]
            mine = self.sentences_of.get(article, [])
            if not mine:
                continue
            by_score = sorted(mine, key=lambda i: (-float(scores[i]), i))
            if owner[article][1] == 0:
                # A slot's best article gets an equal share of the budget: the whole text when it
                # fits, otherwise its best sentences with their neighbours until the share is used.
                share = opt.lead_chars // max(1, leads)
                if sum(len(self.sentences[k]) for k in mine) <= share:
                    kept = set(mine)
                    quoted_whole.add(article)
                else:
                    kept, used = set(), 0
                    for i in by_score:
                        if used >= share:
                            break
                        for j in range(i - opt.window, i + opt.window + 1):
                            if mine[0] <= j <= mine[-1] and j not in kept:
                                kept.add(j)
                                used += len(self.sentences[j])
                keep = sorted(kept)
            else:
                keep = sorted(
                    {j for i in by_score[: opt.other_sentences] for j in range(i - opt.window, i + opt.window + 1) if mine[0] <= j <= mine[-1]}
                )
            parts, run = [], [keep[0]]
            for j in keep[1:]:
                if j == run[-1] + 1:
                    run.append(j)
                else:
                    parts.append(" ".join(self.sentences[k] for k in run))
                    run = [j]
            parts.append(" ".join(self.sentences[k] for k in run))
            meta = self.articles[article]
            header = f"title: {meta['title']}\nsource: {meta['publisher']}\npublished_at: {meta['published_at']}"
            passages.append(header + "\n\n" + "\n[...]\n".join(parts))
            quoted_ids.extend(f"{meta['id']}:s{k - mine[0]}" for k in keep)
            quoted_articles.append(meta["id"])

        # Safety net: the passages that best match the whole question by keyword, wherever they are.
        also_read: list[dict] = []
        if opt.global_chunks:
            plain = self.bm25.scores(query)
            for i in np.argsort(-plain, kind="stable"):
                if len(also_read) >= opt.global_chunks or plain[i] <= 0:
                    break
                article = self.chunk_article[int(i)]
                if article in quoted_whole:
                    continue
                meta = self.articles[article]
                header = f"title: {meta['title']}\nsource: {meta['publisher']}\npublished_at: {meta['published_at']}"
                passages.append(header + "\n\n" + self.chunk_text[int(i)])
                quoted_ids.append(self.chunk_ids[int(i)])
                quoted_articles.append(meta["id"])
                also_read.append({"id": meta["id"], "title": meta["title"], "publisher": meta["publisher"], "date": meta["date"]})

        missing = self.unknown_publications(query) if opt.graph_notes else []
        if opt.graph_notes and (chosen or missing):
            passages.insert(0, self.notes(chosen, shared, missing))

        names = {e: self.entity_names.get(e, e) for e, _ in linked}
        trace.update(
            slots=[
                {
                    "publishers": sorted(self.publisher_names[p] for p in slot.publishers) if slot.publishers else [],
                    "day": slot.day,
                    "days": [slot.days[0], slot.days[-1]] if slot.days else [],
                    "candidates": pool_sizes.get(i, 0),
                    "articles": [self.articles[a]["id"] for a in chosen if owner[a][0] == i],
                }
                for i, slot in enumerate(slots)
            ],
            entities=[{"id": e, "name": names[e], "articles": len(mentions.get(e, {}))} for e in entity_ids][:16],
            articles=[
                {
                    **self.articles[a],
                    "node": a,
                    "slot": owner[a][0],
                    "rank": owner[a][1],
                    "score": round(article_score.get(a, 0.0), 3),
                    "matched": sorted({names[e] for e, _ in linked if a in mentions.get(e, {})})[:8],
                }
                for a in chosen
            ],
            shared=shared[:10],
            also_read=also_read,
            quoted={"reports": len(chosen), "sentences": len(quoted_ids) - len(also_read), "keyword_passages": len(also_read)},
            archive={"reports": len(self.articles), "publishers": len(self.publisher_names), "entities": len(self.entity_names), "passages": len(self.chunk_ids)},
            missing_publications=missing,
        )
        return Retrieval(
            passages=passages,
            passage_ids=quoted_ids,
            article_ids=quoted_articles,
            seconds=time.perf_counter() - started,
            trace=trace,
        )

    def notes(self, chosen: list[str], shared: list[dict], missing: list[str]) -> str:
        """Graph records placed before the passages: the reports in time order and what links them."""
        timeline = sorted(chosen, key=lambda a: self.articles[a]["published_at"])
        label = {a: f"[{n + 1}]" for n, a in enumerate(timeline)}
        lines = ["Knowledge graph records for this question"]
        if timeline:
            lines.append("Reports found, oldest first:")
            for a in timeline:
                meta = self.articles[a]
                lines.append(f"{label[a]} {meta['publisher']}, published {meta['date']}: \"{meta['title']}\"")
        if shared:
            lines.append("Entities that more than one of these reports is about:")
            for item in shared[:8]:
                where = " and ".join(label[a] for a in sorted(item["articles"], key=lambda a: label.get(a, "")) if a in label)
                lines.append(f"- {item['name']} ({item['type']}): {where}")
        if missing:
            lines.append("The archive holds no reports from: " + ", ".join(missing) + ".")
        return "\n".join(lines)


def graph_system(name: str = "graph") -> Retriever:
    retriever = GraphRetriever(VARIANTS[name])
    return retriever.retrieve
