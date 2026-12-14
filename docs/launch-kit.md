# Launch kit

Everything to paste at submission time. Replace `LIVE_APP_URL`, `LOOM_URL`,
`LAUNCH_VIDEO_URL` and `POST_URL`. The video scripts are in [video-scripts.md](video-scripts.md).

## Submission form

**Project name:** Dateline

**One-line pitch:** A research desk for the news on HydraDB: ask a question, screen a name or
connect two names, and every answer cites the reports it came from and when they were
published.

**What it is**

Dateline turns a news archive into a graph in HydraDB with SelfGraph, and gives an analyst
three tools on it. Ask: a question in plain words gets a short answer in which every sentence
cites its source, and SelfGraph's `check_citations` verifies each citation without a model.
Screen a name: every report on a person or company in time order, who published it, who
appears with it, and the facts reported, each with the sentence that states it. Connect two
names: the reports that name both, with how strong the link is.

- Live app: LIVE_APP_URL
- Code: https://github.com/samay-hash/Dateline (the benchmark harness is in `benchmark/`)
- Technical walkthrough: LOOM_URL
- Launch video: LAUNCH_VIDEO_URL

**Technical: metric, baseline, improvement**

Benchmark: MultiHop-RAG, 609 news articles, 2,556 questions with gold answers. The dataset
has no dev portion, so we held out 2,045 questions by hash before writing retrieval code and
tuned only on the other 511.

Metric: answer accuracy with a strict scorer (every gold word, no partial names), plus the
official scorer, cost and latency per question, with bootstrap intervals and paired
comparisons.

Baseline: vector RAG in the benchmark's own configuration (bge-base, 256-token chunks with
metadata, top 10), same text, same model, same prompt. We also built BM25, hybrid and a
vector run that reads as much text as Dateline.

Result on the 2,045 held-out questions. With claude-opus-5-5: Dateline 89.9%, vector RAG
72.2%, 17.8 points ahead (95% interval 16.0 to 19.6). With claude-haiku-5-5, every system on
all questions: Dateline 81.8%, vector RAG 65.3%, hybrid 71.3%, BM25 72.1%, vector RAG given as
much text as Dateline 69.2%, gold evidence 82.2%. Dateline on the cheapest model beats vector
RAG on the most accurate one by 9.6 points at a nineteenth of the cost. Cost $0.001 a
question on Haiku and 3 s, against $0.0005 and 1.3 s for vector RAG.

We report every round we ran on the test set, the ablation, and what the result does not
show: on questions that name one publisher, keyword search is ahead of Dateline; the gain
is on questions about two reports. `make eval` reruns every number and `make
retrieval-check` proves, without a model call, that the stored answers belong to this code.

Where HydraDB and SelfGraph do the work: each report a question refers to becomes a slot that
is filled by hops in HydraDB, Publisher ← PUBLISHED_BY ← Article and Day ← PUBLISHED_ON ←
Article. The entities and facts SelfGraph extracted power Screen a name and Connect, where
`relations.evidence` traces each fact to its sentence. We found that SelfGraph's default
resolver merges unrelated entities that share an alias (Uber, Boeing and Tesla became one
node with Alameda Research), reported it as hydra-db/selfgraph#1467, and repaired our graph
from the article text: 968 entities got their own node back.

**Go-to-market: who wants it**

Analysts who must answer from the news and show the trail: adverse-media and due-diligence
teams at banks and fintechs first, then communications, competitive-intelligence and
newsroom research desks. They pay per seat for search tools that return documents. Dateline
returns the answer, the sources and the trail, says so when the archive is silent, and costs
about a tenth of a cent a question to run on the cheapest model. Social post: POST_URL

## X post

Attach the launch video to this post. 255 of 280 characters (X counts any link as 23).

> Ask the news a question. Get the answer, the reports it came from, and when each was
> published.
>
> Dateline, built for the @hydra_db Prove It hackathon on HydraDB + SelfGraph. Every
> sentence cites a source; each citation is checked.
>
> LIVE_APP_URL

Follow-up replies, each under 280:

> Code, benchmark harness and every stored answer: https://github.com/samay-hash/Dateline
>
> It does three things. Ask a question. Screen a name: every report on a person or company,
> in time order, with the facts reported and the sentence each came from. Connect two names.

> Why a graph: "Did TechCrunch report X before Fortune did?" is about two reports. A vector
> index sees one sentence. The graph resolves each report as hops: Publisher ← Article → Day.

> On MultiHop-RAG, 2,045 held-out questions, same text and same model: 90% against 72% for vector RAG. With the
> cheapest model, 82% against 65%, at a tenth of a cent a question.

> The best bug of the week: SelfGraph merged Uber, Boeing and Tesla into "Alameda Research"
> because each was called "the company". Reported upstream, and repaired from the article
> text: 968 entities got their own node back.

> What did not work: I expected the extracted entities to carry the benchmark score. They
> do not. Publisher and date hops do. The entities are what Screen a name is made of.

## LinkedIn post

> RAG finds the passage that looks right. It cannot tell you which report said it, or which
> one said it first.
>
> For the HydraDB Prove It hackathon I built Dateline, a research desk for the news on
> HydraDB with SelfGraph. It does three things on an archive of 609 news reports:
>
> • Ask a question and get a short answer in which every sentence cites its source. Each
> citation is checked against the source without a model.
> • Screen a name: every report on a person or a company in time order, who published it,
> and the facts reported, each with the sentence that states it.
> • Connect two names, and see how strong the link is.
>
> I measured the retriever on MultiHop-RAG, a public benchmark, with 2,045 questions held out
> before I wrote any retrieval code: 89.9% against 72.2% for vector RAG with the same model,
> and 81.8% against 65.3% with the cheapest model.
>
> Who is it for? Due-diligence and adverse-media analysts, communications teams and research
> desks: people who have to answer from the news and keep the trail for an auditor.
>
> Every number reruns with `make eval`. Code, stored answers and the ablations are open.
>
> Live: LIVE_APP_URL
> Code: https://github.com/samay-hash/Dateline
