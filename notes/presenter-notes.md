# Dateline: presenter notes

For you, to read from while recording and answering judges. Every number here matches the
README, `benchmark/README.md` and the app's Benchmark tab. The words to say in each video
are in [docs/video-scripts.md](../docs/video-scripts.md).

## 1. What Dateline is, in one breath

A research desk for the news, built on HydraDB with SelfGraph. Three tools on one graph:
**Ask** a question and get a short answer in which every sentence cites its source;
**Screen a name** to see every report on a person or company, with the facts reported;
**Connect two names** to see the reports that link them.

## 2. What the organisers asked for, and where it is

| They want | We have |
|---|---|
| A deployed site that is a product, not a benchmark script | The app: Ask, Screen a name, Connect, plus a Benchmark tab |
| A folder with the benchmark harness | `benchmark/`, with its own README, baselines, scorers and every stored answer |
| A technical walkthrough with challenges, face and screen, own voice | Script in `docs/video-scripts.md` |
| A launch video | Shot list in `docs/video-scripts.md` |
| An open-source repo | github.com/samay-hash/Dateline (make it public before submitting) |
| No gaming, no overtuning | Split fixed by hash before retrieval code; tuning on dev only; every test round reported; limits written down |

## 3. The data

| Item | Number |
|---|---|
| News reports | 609 |
| Publishers | 49 |
| Dates | 26 September to 25 December 2023 |
| Names in the graph (people, companies, teams, products, events, places, works) | 19,210 |
| Passages SelfGraph stored | 3,320 |
| Facts SelfGraph extracted | about 33,000 |
| Benchmark questions | 2,556 (511 to tune on, 2,045 held out) |

## 4. How it works

**Build (once).** SelfGraph reads each article, stores its text as passages and extracts
entities and the facts between them. We add a node for each report, linked to its publisher,
its day and the entities it mentions or is mainly about. Everything is in HydraDB. The
extraction is saved, so the graph rebuilds in about 20 minutes with no model cost.

**Ask (five steps, shown in the app).**
1. Read the question: each report it refers to becomes a slot (a publisher, a date or a range).
2. Walk the graph in HydraDB: publisher to its reports, day to its reports.
3. The model picks the right report for each slot from the six best candidates.
4. One more hop finds the people and companies the chosen reports share.
5. The model answers from those reports with a source number on every sentence, and
   SelfGraph's `check_citations` verifies each citation without a model.

Three or four Cypher queries a question, 2 to 60 ms each. Two model calls. No embeddings.

**SelfGraph features in use:** `insert.text` with a schema and instructions, `insert.facts`,
`relations.evidence` (each fact traced to its report), `check_citations`,
`relations.delete_many`.

## 5. The problems, and what we did (say these in the walkthrough)

1. **Wrong merges.** SelfGraph merges entities that share an alias; a model lists "the
   company" as an alias for every company. Uber, Boeing, Tesla and thirty others were one
   node with Alameda Research; Andre Swift was Taylor Swift. Reported as
   hydra-db/selfgraph#1467. Fixed in our pipeline: `dateline/repair.py` reads the article
   text to decide which name each mention was. 968 entities got their own node back, 1,670
   mentions moved, no model call. Alameda Research went from 58 reports to 13.
2. **Benchmark first.** The first app answered "Yes" and nothing else, and its parser only
   understood the benchmark's phrasing. We rebuilt the answer (explained, cited, checked) and
   the parser (lower case, "Nov 6", ranges, months), and added Screen a name.
3. **HydraDB's 30-second query limit.** SelfGraph's writes scan the whole graph, so the build
   stalled near article 450. We raised `GRAPH_MAX_QUERY_RUNTIME_MS` for the build and use
   only key seeks at question time.
4. **An 8 GB laptop.** HydraDB's cache defaults to 8 GiB; we set it.
5. **Entities did not raise accuracy.** Publisher and date hops did. The entities and facts
   became Screen a name and Connect.

## 6. The benchmark numbers

2,045 held-out questions, same text, same model, same prompt for every system.

| | Dateline | Vector RAG | Gap |
|---|---|---|---|
| Most accurate model (Opus) | **89.9%** (88.6 to 91.3) | 72.2% (70.2 to 74.2) | +17.8 |
| Cheapest model (Haiku) | **81.8%** (80.1 to 83.4) | 65.3% (63.3 to 67.3) | +16.5 |

Other Haiku rows: Dateline without its model call 80.0%; graph path only 77.9%; vector RAG
given as much text as Dateline 69.2%; hybrid 71.3%; keyword search 72.1%; gold sentences
(the ceiling) 82.2%.

- On Opus, Dateline is right on 393 questions vector RAG gets wrong, and wrong on 30.
- By type on Opus: two reports compared 84.5% vs 50.1%; order over time 82.1% vs 56.0%;
  who links reports 98.3% vs 97.5%; not in the archive 97.9% vs 97.9%.
- Dateline on Haiku beats vector RAG on Opus by 9.6 points at a nineteenth of the cost.
- Cost per question: $0.035 on Opus, $0.001 on Haiku. Time: about 3 s, against 1.3 s for
  vector RAG; without its own model call, 80.0% in 1.37 s.

**Honest points to say before a judge asks.**
- These numbers are from round 2, before the entity repair and the wider parser. We did not
  pay to rerun everything. Retrieval is unchanged on 1,761 of 2,045 questions with the same
  recall (69.9%), and the 1,649 questions re-answered with the final code score 81.5%,
  against 81.3% before.
- The gain is on questions about two or more reports (79.8% vs 66.4% for keyword search). On
  questions that name one publisher, keyword search is ahead (81.6% vs 76.5%).
- Take the publisher and day hops away and accuracy falls 13 points, to vector RAG's level.
  The entity hops are within noise on this benchmark.

## 7. Who pays

Adverse-media and due-diligence teams at banks and fintechs first: they must answer from the
news and keep the trail for an auditor. Then communications and competitive-intelligence
teams, and research desks. They pay per seat for search tools that return documents; Dateline
returns the answer, the sources and the trail for about a tenth of a cent a question.

## 8. Questions a judge may ask

| Question | Answer |
|---|---|
| Is this just a benchmark script? | No. The app has three tools an analyst uses; the benchmark is one tab and one folder |
| Did you overtune? | The split was fixed by hash before retrieval code, tuning used the 511 dev questions, and every test round is listed. The product parser was widened afterwards and the score did not move |
| Isn't the graph just a publisher and date filter? | On this benchmark those hops carry the score, and we say so. The entities and facts are what Screen a name and Connect are made of |
| Which SelfGraph features do you use? | `insert.text`, `insert.facts`, a schema with instructions, `relations.evidence`, `check_citations` |
| How do you know the citations are right? | `check_citations` checks that the names and numbers in each sentence are in the cited source. It does not judge the reading |
| Is the deployed app what you measured? | The retriever is the same code. The numbers are round 2's; the final code was checked on retrieval for all questions and on answers for 1,649 |
| Why news from 2023? | The benchmark's gold answers belong to that archive. `DATELINE_CORPUS=feed.json make graph-extract` builds the graph from another feed |
| Which model does the app use? | Haiku, about $0.001 a question, with a per-visitor and a daily limit |
| Can I rerun the numbers? | `make report` and `make retrieval-check` are free; `make eval` is about $10 on Haiku |

## 9. Before submitting

- [ ] Permanent live link (Hugging Face Space), then put it in the README and launch kit
- [ ] Make the GitHub repo public
- [ ] Record the technical walkthrough and the launch video
- [ ] Post on X and LinkedIn tagging HydraDB
- [ ] Fill the submission form from `docs/launch-kit.md`
- [ ] After the hackathon: rotate the Anthropic API key and stop the app
