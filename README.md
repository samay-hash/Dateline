# Dateline

A research desk for the news. Ask a question, screen a name or connect two names across an
archive of news reports, and get an answer that cites the reports it came from, says when
each was published, and shows how they connect.

Dateline is built on [HydraDB](https://github.com/hydra-db/hydradb) as the graph database, with
[SelfGraph](https://github.com/hydra-db/selfgraph) turning the article text into the graph. It is
our entry for Prove It, the HydraDB hackathon, in the news and intelligence category.

- Live app: LIVE_APP_URL
- Technical walkthrough: LOOM_URL
- Launch video: LAUNCH_VIDEO_URL

![Ask: a cited answer, the path through the graph, and the same question without the graph](docs/img/ask.png)

## What it does

**Ask.** Type a question the way you would say it: "Did TechCrunch report on Sam Altman's
firing before Fortune did?", "what did the verge report about the epic v. google trial",
"How did coverage of OpenAI change between November 17 and November 22?". Dateline finds the
reports the question refers to by walking the graph, and answers in a line plus one to three
sentences. Every sentence carries the numbers of the sources it rests on, and each citation is
checked against its source without a model. You also see the path through the graph, every
passage that was read with a link to the original, and, side by side, what plain keyword
search over the same passages would have answered. When the archive does not hold the
answer, Dateline says so and says what is missing.

**Screen a name.** Pick a person, a company or a team and get everything the archive holds on
it: every report that names it in time order, coverage by week, who published it, the names
that appear with it, and the facts reported about it. A fact is shown only with the sentence
of the report that states it.

![Screen a name: reports, coverage by week, publishers, and facts with their sentences](docs/img/screen.png)

**Connect two names.** The reports that name both, or the one name that links them, with a
quote from each report. Each link says how strong it is: the report is about both names, about
one, or only mentions them in passing.

## Who needs it

Analysts who have to answer from the news and show where the answer came from:

- **Adverse-media and due-diligence teams** at banks and fintechs. Screening a client means
  reading what was reported, by whom and when, and keeping that trail for the auditor. A
  chatbot that cannot show its sources, or that answers when the archive is silent, is not
  usable here. This is the first customer, and Screen a name is built for them.
- **Communications and competitive-intelligence teams** who track how coverage of a company
  changed between two dates and which outlets said what.
- **Research desks** in newsrooms and funds checking a claim across outlets.

They pay per seat today for search tools that return documents, not answers. Dateline
answers for about a tenth of a cent a question on the cheapest model. The archive is the
customer's own feed: `DATELINE_CORPUS=feed.json DATELINE_NAMESPACE=desk make graph-extract`
builds the graph from any JSON list of dated, attributed reports.

## How it works

```mermaid
flowchart LR
    Q["Question"] -->|names| P["Publisher"]
    Q -->|names| D["Day"]
    Q -->|names| E["Person, Organization, Team, Product, Event, Place, Work"]
    A["Article"] -->|PUBLISHED_BY| P
    A -->|PUBLISHED_ON| D
    A -->|ABOUT / MENTIONS| E
    E -->|"extracted facts, e.g. CEO_OF, SUED"| E
    S["Source"] -->|HAS_VERSION| V["SourceVersion"] -->|HAS_CHUNK| C["Chunk: the quotable passage"]
    A -.same id.- S
```

**Building the graph.** SelfGraph reads each article, stores its text as passages and
extracts the entities and the facts between them. We add an Article node for each report,
linked to its Publisher, its Day, and the entities it mentions or is mainly about. All of it
lives in HydraDB. The extraction of every article is saved in `graph_cache/`, so the graph
rebuilds in about 20 minutes with no model cost.

**Answering a question.**

1. **Read the question.** Each report it refers to becomes a slot: a publisher, a date or a
   range of dates. The parser accepts what people type: lower case, "Nov 6", "6 November
   2023", "between Nov 15 and Nov 22", "in November".
2. **Walk the graph in HydraDB.** `Publisher ← PUBLISHED_BY ← Article` and
   `Day ← PUBLISHED_ON ← Article` give each slot its candidate reports. The names in the
   question are followed along `ABOUT` and `MENTIONS`.
3. **Pick the report for each slot.** The graph ranks a slot's candidates by how well their
   passages match the words that describe it. The model reads the best six (title, date, two
   sentences each) and says which one is meant. The graph cut 609 reports to six; the model
   only has to choose.
4. **Find what links them.** One more hop from the chosen reports to what they are `ABOUT`.
5. **Answer with citations.** The model reads the best sentences of each chosen report and
   writes a short answer in which every sentence cites its sources by number. SelfGraph's
   `check_citations` then verifies, without a model, that the names and numbers in each
   sentence appear in the source it cites.

A question costs three or four Cypher queries (2 to 60 ms each) and two model calls. No
embeddings are used anywhere in this path.

**What SelfGraph and HydraDB do here.**

| Piece | Where Dateline uses it |
|---|---|
| SelfGraph `insert.text` with a schema and extraction instructions | Passages, entities and facts from every article |
| SelfGraph `insert.facts` | Article, Publisher and Day nodes and their edges |
| SelfGraph `relations.evidence` | Screen a name and Connect: each fact is traced to the report and sentence it came from |
| SelfGraph `check_citations` | Every answer's citations, verified without a model |
| SelfGraph `relations.delete_many` | Re-deriving `ABOUT` edges when the rule changes |
| HydraDB Cypher over Bolt | Every hop at question time, by vertex key (2 to 60 ms) |

## What went wrong on the way, and what we did

1. **The graph merged unrelated entities.** SelfGraph's default resolver merges two entities
   that share any alias, and an LLM lists "the company", "Smith" or "Giants" as aliases. By
   the end of the first build, Uber, Boeing, Tesla and more than thirty other organisations were
   one node with Alameda Research, Andre Swift was Taylor Swift, and the New York Giants were a
   Sydney football club. We reported it upstream
   ([hydra-db/selfgraph#1467](https://github.com/hydra-db/selfgraph/issues/1467)) and fixed
   it in our pipeline: `dateline/repair.py` reads the article text to decide which name each
   mention really was. It gives 968 entities back their own node and moves 1,670 mentions
   off the 679 entities they were wrongly merged into, with no model call. "Alameda
   Research" went from 58 reports to the 13 that name it.
2. **We built for the benchmark first.** The first app answered "Yes" or a name, because it
   used the benchmark's own prompt, and its question parser understood the benchmark's
   phrasing and little else: a question in lower case lost its publishers, and "Nov 6" was
   not a date. We rebuilt the answer (explained, cited, checked) and the parser (how people
   write), added Screen a name, and only then measured again.
3. **HydraDB ends a query after 30 seconds.** SelfGraph's own `search` took 2.6 s a query at
   this size and its writes scan the whole graph, so the build stalled near article 450. We
   keep HydraDB for the hops (which seek by vertex key), link names in memory, and raise
   `GRAPH_MAX_QUERY_RUNTIME_MS` for the build.
4. **An 8 GB laptop.** HydraDB's data cache defaults to 8 GiB. `make hydradb` sets it to what
   the graph needs.
5. **The entity hops did not raise accuracy.** We expected the extracted entities to carry
   the benchmark result. They do not: resolving each report by publisher and date does. The
   entities and facts are what Screen a name and Connect are made of. The ablation is in
   [benchmark/README.md](benchmark/README.md).

## Measured

The retriever is measured on [MultiHop-RAG](https://github.com/yixuantt/MultiHop-RAG), 2,045
held-out questions over the same 609 reports, against vector, keyword and hybrid RAG with
the same text, the same model and the same prompt.

| Answer model | Dateline | Vector RAG | Best other baseline |
|---|---|---|---|
| Most accurate (`claude-opus-5-5`) | **89.9%** | 72.2% | not run on this model |
| Cheapest (`claude-haiku-5-5`) | **81.8%** | 65.3% | 72.1% (keyword search) |

Dateline is 17.8 points ahead of vector RAG on the first row and 16.5 on the second. Given as
much text as Dateline reads, vector RAG reaches 69.2%. Handed the gold sentences, the cheapest
model scores 82.2%, so there is little left for retrieval to find. Dateline with the cheapest
model beats vector RAG with the most accurate one by 9.6 points at a nineteenth of the cost.

Two things to know. The gain is on questions about two or more reports (79.8% against 66.4%
for keyword search); on questions that name one publisher, keyword search is ahead (81.6%
against 76.5%). And these numbers were measured before the entity repair and the wider
parser. We did not pay to rerun the whole test set: retrieval, which needs no model, is
unchanged on 1,761 of the 2,045 questions with the same recall, and the 1,649 questions we
did re-answer with the final code score 81.5% against 81.3% before.

The harness, every stored answer, the protocol, the ablation and what the result does not
show are in [benchmark/](benchmark/README.md). `make eval` reruns every number.

## Run it

Needs Docker, [uv](https://docs.astral.sh/uv/), and an Anthropic API key in `.env`
(`cp .env.example .env`).

```bash
make setup      # Python 3.12 venv and dependencies
make data       # download the archive, verify checksums
make hydradb    # start a HydraDB node in Docker
make graph      # build the graph from the saved SelfGraph extractions: no LLM cost, about 20 minutes
make app        # the web app on http://127.0.0.1:8000
```

`make graph-extract` rebuilds the graph from the raw text with SelfGraph's LLM extraction (a
few dollars of model calls). `make repair-report` prints what the entity repair changes.

## Limits

- The archive is the benchmark's: 609 reports from 49 publishers, 26 September to 25
  December 2023. We use it so answers can be checked. The pipeline takes any dated,
  attributed feed, and we have not measured it on another.
- The repair is a set of rules over the article text. It splits wrong merges; it does not
  join an entity written two unrelated ways ("X" and "Twitter" are two nodes).
- A fact is shown when one sentence names both ends and uses a word of the relation. That
  keeps what is shown honest and hides facts stated across sentences.
- The citation check proves that the names and numbers of a sentence are in its source. It
  does not prove the sentence is a fair reading of it.
- The demo answers with the cheapest model. Anything the archive does not hold, it should
  say it does not hold.

## Layout

```text
dateline/                 the product
  app/                    the web app (FastAPI and one HTML file)
  graph_store.py          the ontology and the SelfGraph handle on HydraDB
  graph_build.py          text to graph: SelfGraph extraction, then Article / Publisher / Day structure
  repair.py               undoes wrong entity merges, with the article text as evidence
  graph_retrieve.py       the retriever: slots, hops, the model's pick, the passages to quote
  dates.py                the dates a question names, in the ways people write them
  names.py                which names are specific enough to trust
benchmark/                the benchmark harness, baselines, scoring and every stored answer
graph_cache/extraction/   SelfGraph's extraction of every article, so the graph rebuilds for free
deploy/                   the container start script and the Hugging Face Space card
docs/                     the launch kit, the video scripts and the upstream issue
```
