# Dateline

Ask a question across a news archive and get the answer with the path it took: which
publishers, which reports, published when, and the people and companies that link them.

Dateline is built on [HydraDB](https://github.com/hydra-db/hydradb) as the graph database, with
[SelfGraph](https://github.com/hydra-db/selfgraph) turning the article text into the graph. It is
our entry for Prove It, the HydraDB hackathon, in the news and intelligence category.

- Live app: LIVE_APP_URL
- Walkthrough video: LOOM_URL

## The result

MultiHop-RAG, 2,045 held-out questions over 609 news articles. Within each table every
system reads the same text and answers with the same model and the same prompt. Only the
way passages are found differs.

**With the most accurate model (`claude-opus-5-5`)**

| System | Accuracy | 95% interval | Questions | Cost per question | Time per question |
|---|---|---|---|---|---|
| **Dateline: graph on HydraDB** | **89.9%** | 88.6 to 91.3 | 2,045 | $0.035 | 2.79 s |
| Vector RAG (bge-base, 256-token chunks, top 10) | 72.2% | 70.2 to 74.2 | 2,045 | $0.020 | 1.29 s |

Dateline is 17.8 points ahead (95% interval 16.0 to 19.6, paired bootstrap over questions).
It answers 393 questions that vector RAG gets wrong and loses 30.

**With the cheapest model (`claude-haiku-5-5`)**

| System | Accuracy | 95% interval | Cost per question | Time per question |
|---|---|---|---|---|
| **Dateline: graph on HydraDB** | **81.8%** | 80.1 to 83.4 | $0.00102 | 2.99 s |
| Dateline, no model call in retrieval | 80.0% | 78.2 to 81.6 | $0.00071 | 1.37 s |
| Dateline, graph path only (no keyword safety net) | 77.9% | 76.1 to 79.8 | $0.00045 | 1.25 s |
| Vector RAG (bge-base, 256-token chunks, top 10) | 65.3% | 63.3 to 67.3 | $0.00054 | 1.31 s |
| Vector RAG given as much text as Dateline (top 18) | 69.2% | 67.2 to 71.2 | $0.00090 | 1.30 s |
| Hybrid RAG (vector + BM25, rank fusion) | 71.3% | 69.3 to 73.3 | $0.00055 | 1.61 s |
| Keyword RAG (BM25, top 10) | 72.1% | 70.2 to 74.1 | $0.00055 | 1.19 s |
| Gold evidence sentences (ceiling for this model) | 82.2% | 80.5 to 83.8 | $0.00009 | 0.96 s |

All 2,045 questions for every row. Dateline is 16.5 points ahead of vector RAG and 9.7 ahead
of the strongest baseline we could build.

**More text does not close the gap.** Dateline reads about 8,100 tokens a question and vector
RAG with its top 10 passages about 4,700. Given its top 18 passages, about 8,300 tokens (a
little more than Dateline), vector RAG gains 3.9 points and stays 12.6 behind (95% interval
10.7 to 14.4). The graph path on its own reads 3,800 tokens, less than half that, and is still
8.8 points ahead of it.

**The graph is worth more than the bigger model.** Dateline with the cheapest model scores
81.8% where vector RAG with the most accurate model scores 72.2%: 9.6 points more (95%
interval 7.5 to 11.5) at about one nineteenth of the cost per question.

Where the gain comes from, per question type (Dateline against vector RAG):

| Question type | Share | Opus: Dateline | Opus: vector RAG | Haiku: Dateline | Haiku: vector RAG |
|---|---|---|---|---|---|
| Two reports compared ("does the TechCrunch report say X while the Fortune report says Y?") | 33% | 84.5% | 50.1% | 69.1% | 41.9% |
| Order and change over time ("did A report it before B?") | 23% | 82.1% | 56.0% | 69.9% | 42.3% |
| Who or what links several reports | 32% | 98.3% | 97.5% | 97.2% | 94.5% |
| Not in the archive (the right answer is "insufficient information") | 12% | 97.9% | 97.9% | 99.2% | 97.5% |

Accuracy is our strict metric (below); the official MultiHop-RAG scorer gives the same
picture (89.9% for Dateline on Opus, 82.1% on Haiku). `make eval` reruns the Haiku numbers,
and `make eval MODEL=claude-opus-5-5 SYSTEMS=vector,graph-resolve` the Opus ones.

## What the graph does that a vector index cannot

An analyst's question says where to look: "the TechCrunch report published on November 6",
"the Fortune article about Sam Bankman-Fried". A vector index sees one long sentence and
compares it with every chunk. It cannot tell that half of the sentence describes one report
and half describes another, and nothing in an embedding says a chunk came from TechCrunch on
a given day. On the test set vector RAG retrieves every gold sentence for 13% of questions.

Dateline resolves each reference by walking the graph:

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

1. **One slot per report the question refers to.** A publisher mention opens a slot. A date
   next to it joins the slot. The question is cut into clauses so each slot knows which words
   describe it.
2. **Hops in HydraDB.** `Publisher ← PUBLISHED_BY ← Article` and `Day ← PUBLISHED_ON ← Article`
   give the slot's candidate articles; their intersection is often a handful. The entities the
   question names are linked to nodes and followed along `ABOUT` and `MENTIONS`.
3. **Fill each slot.** The graph ranks the slot's candidates by how well their passages match
   that slot's clause. The model then reads the six best (title, date, two sentences each)
   and says which one the question means. The graph has cut 609 articles to six; the model
   only has to choose.
4. **One more hop** from the chosen articles to what they are `ABOUT`, to find the entities
   they share. That, and the reports' order in time, goes to the model as graph records.
5. **Quote the sources.** The best sentences of each chosen article, read from the `Chunk`
   nodes SelfGraph stored, plus three passages found by plain keyword match as a safety net.

No embeddings are used anywhere in this path. A question costs three or four Cypher queries
(about 0.13 s) and one short model call to choose among the candidates. Without that call
Dateline answers in 1.4 s and still scores 80.0% on the cheapest model.

What each part contributes, measured on the first 600 test questions with the cheapest model
and no model call in retrieval (each row paired with the first):

| Variant | Accuracy | Change | 95% interval of the change |
|---|---|---|---|
| Dateline, no model call in retrieval | 79.0% | | |
| without the publisher and day hops | 66.0% | −13.0 | −16.3 to −9.8 |
| without any graph (same quoting, keyword ranking only) | 65.2% | −13.8 | −17.3 to −10.5 |
| without the keyword safety net (graph path only) | 75.8% | −3.2 | −5.8 to −0.8 |
| without the day hops | 78.5% | −0.5 | −2.8 to +1.7 |
| without the entity hops | 78.5% | −0.5 | −2.5 to +1.5 |
| without the clause split | 78.0% | −1.0 | −2.8 to +1.0 |
| without the graph records in the prompt | 81.2% | +2.2 | −0.2 to +4.5 |

Resolving each report reference by hops is what carries the result: take the publisher and
day hops away and accuracy falls to the level of vector RAG. The day hops matter where a
date is given (time-order questions drop from 63.2% to 56.4% without them). The entity hops,
the clause split and the graph records in the prompt are within noise on accuracy; they are
what the path display and the connection finder are built from.

## The app

`make app` serves the tool an analyst would use:

- **Ask.** The answer, the path through the graph (publishers, the reports found in time
  order, the entities that link them), and every passage the answer was written from, with a
  link to the original. A checkbox answers the same question without the graph, side by side.
- **Connect two names.** The reports that name both people or companies, or the one name
  that links them, with a quote from each report. Each link is a hop in HydraDB that is then
  checked against the article text.
- **Benchmark.** The table above, read from `results/summary.json`.

When the archive does not hold the answer, Dateline says so. The graph records tell the model
which publications the question cites that have no article in the archive.

## Who needs it

Analysts who have to answer from the news and show where the answer came from:

- **Adverse-media and due-diligence teams** at banks and fintechs. Screening a client means
  reading what was reported, by whom and when, and keeping that trail for the auditor. A
  chatbot that cannot show its sources, or that answers when the archive is silent, is not
  usable here. This is the first customer.
- **Communications and competitive-intelligence teams** who track how coverage of a company
  changed between two dates and which outlets said what.
- **Research desks** in newsrooms and funds checking a claim across outlets.

They pay per seat today for search tools that return documents, not answers. Dateline
answers for about $0.0007 a question, so a seat priced like those tools carries a margin
above 95% on usage. The archive is the customer's own feed: the same pipeline ingests any
set of dated, attributed documents.

## The benchmark, and how we kept it fair

**Dataset.** [MultiHop-RAG](https://github.com/yixuantt/MultiHop-RAG) (Tang and Yang, COLM
2024): 609 English news articles from 49 publishers, September to December 2023, and 2,556
questions with gold answers and gold evidence sentences from 2 to 4 articles each.

**Split.** MultiHop-RAG ships as one evaluation set with no dev portion. We fixed one before
writing any retrieval code: a question is `dev` when the SHA-256 of its text is divisible by
five (511 questions), `test` otherwise (2,045). Every design choice was made on dev.

**Two rounds, both reported.** Round one froze a design with no model call in retrieval and
the cheapest model, then ran test once: 80.0% against 65.3% for vector RAG. Having seen those
totals, we went back to dev only and made two changes. First, the answer model: with the
gold evidence in hand, Haiku scores 81 to 83% on dev, Sonnet 5.5 scores 77.7% and Opus 5.5
scores 92.6%, so the model was the ceiling. Second, the step where the model picks each
slot's report from the graph's shortlist, which raised the share of slots filled with a gold
article from 75% to 86% on dev. Round two then ran test once: 89.9%. The test set has
therefore been scored twice for Dateline, and round one's numbers stay in the tables above.

On dev with Opus, where every baseline ran in full (511 questions): Dateline 89.4%, Dateline
without the model call 87.7%, keyword RAG 81.4%, vector RAG 68.1%.

**Same text, same model, same prompt.** All systems read the 609 article bodies. Within a
table all answer with one model at effort `low` through the official MultiHop-RAG answer prompt, plus
one sentence asking for a bare answer (the official scorer splits on whitespace, so it marks
"Yes." wrong against "Yes"; the sentence removes that noise for every system alike).

**Baselines.** Vector RAG follows the benchmark's own baseline: 256-token chunks with 25
overlap, the article's title, source and publication time embedded with each chunk,
`BAAI/bge-base-en-v1.5`, top 10. Because keyword search turned out stronger than embeddings
on this corpus, we also report BM25 and a vector plus BM25 fusion, and compare against the
best of them. The gold-evidence row hands the model the gold sentences and shows the ceiling.

**Metrics.** *Strict*: lowercase, strip punctuation and articles; every gold word must be in
the answer, and a yes/no answer must not also contain the opposite. *Official*: the
benchmark's `qa_evaluate.py`, reproduced word for word; it counts any shared word, so "Sam
Altman" passes for "Sam Bankman-Fried". We report both and lead with strict. Intervals are a
bootstrap over questions (2,000 resamples, fixed seed); comparisons are paired.

**Cost and latency** are per question, end to end: retrieval, Dateline's own model call and
the answer call, at $0.10 and $0.50 per million input and output tokens for Haiku and $4 and
$20 for Opus.

**What this result does not show.**

- The questions name their publishers, so the publisher and day hops do most of the work.
  The entity hops add no measurable accuracy on this benchmark; see the ablation. A corpus
  whose questions name people and companies but not outlets would lean on them instead, and
  we have not measured that.
- Putting the graph records (the reports in time order, the entities they share) in the
  prompt did not help accuracy and may cost a little. We chose the system on dev and report
  it unchanged.
- Dateline costs more per question than the top-10 baselines: it reads about 8,100 tokens
  over two model calls against 4,700 in one, and takes about 3 s against 1.3 s. Its own model
  call, which picks the report each part of the question refers to, is most of the extra
  time; without it Dateline scores 80.0% in 1.37 s. The graph-path-only row reads fewer
  tokens than any baseline.
- On Opus we ran the keyword, hybrid and gold-evidence rows only on dev, to limit cost.
- The baselines are not starved of metadata: every chunk they index carries the article's
  title, source and publication time, as in the benchmark's own baseline.
- Gold answers were generated with GPT-4 and are noisy: with the gold sentences in hand
  Haiku scores 82.2% on test and Opus 92.6% on dev.
- One model, one run per system. Answers are not deterministic; a rerun moves a system by
  about a point.

## Reproduce

Needs Docker, [uv](https://docs.astral.sh/uv/), and an Anthropic API key in `.env`
(`cp .env.example .env`).

```bash
make setup      # Python 3.12 venv and dependencies
make data       # download MultiHop-RAG, verify checksums
make hydradb    # start a HydraDB node in Docker (about 3 GB of memory for this graph)
make graph      # build the graph from the saved SelfGraph extractions: no LLM cost
make index      # embed the passages for the vector baseline
make eval       # answer the 2,045 test questions with each system and print the report
```

`make eval` answers with the cheapest model: about $10 in model calls and under an hour.
`make eval MODEL=claude-opus-5-5 SYSTEMS=vector,graph-resolve` reruns the most accurate tier
for about $112. `make eval-quick` runs the first 100
test questions. `make report` re-scores the stored answers in `results/` without calling the
model. `make graph-extract` rebuilds the graph from the raw text with SelfGraph's LLM
extraction: a few dollars of model calls, and about an hour on our 8 GB laptop, most of it
HydraDB writes.

Every answer of every system is in `results/test-claude-haiku-5-5/*.jsonl` and
`results/test-claude-opus-5-5/*.jsonl`, with the passages
it read and, for Dateline, the hops it took.

## What we learned about SelfGraph and HydraDB

Notes for the maintainers, from building a 609-article graph (18,589 typed entities, 3,320
passages) on a laptop:

- **Alias merges.** The default resolver merges entities that share a generic alias: Uber,
  Boeing and Tesla became one node with Alameda Research because each was called "the
  company". Reported as [hydra-db/selfgraph#1467](https://github.com/hydra-db/selfgraph/issues/1467),
  with a reproduction that needs no model and a proposed fix. We work around
  it on the read side in [dateline/names.py](dateline/names.py).
- **`search` and `retrieve` per query.** Entity seeding took 2.6 s a query at this size and
  passage search reads every chunk each time, so we link entities and rank passages in
  memory and keep HydraDB for the hops, which take 2 to 60 ms each.
- **Seek by `id`.** Filtering on `sid` scans; SelfGraph's vertex key (`_sk(ns, sid)`) seeks.
- **Memory.** `GRAPH_DATA_CACHE_BYTES` defaults to 8 GiB; on a 4 GiB Docker VM the node grew
  until we set it. `make hydradb` sets 512 MiB.
- **`Source` is a reserved entity type**, which a news graph runs into at once. We use
  `Publisher`.

## Layout

```text
dateline/graph_store.py     the ontology and the SelfGraph handle on HydraDB
dateline/graph_build.py     text to graph: SelfGraph extraction, then Article / Publisher / Day structure
dateline/graph_retrieve.py  the graph retriever: slots, hops, evidence
dateline/names.py           which names are specific enough to trust
dateline/vector.py          vector and hybrid baselines
dateline/bm25.py            BM25
dateline/systems.py         the systems under test
dateline/eval.py            the benchmark runner and report
dateline/metrics.py         official and strict scoring, bootstrap intervals
dateline/app/               the web app (FastAPI and one HTML file)
graph_cache/extraction/     SelfGraph's extraction of every article, so the graph rebuilds for free
results/                    every stored answer and the reports
```
