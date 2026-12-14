# Launch kit

Everything to paste at submission time. Replace `LIVE_APP_URL` and `LOOM_URL`.

## Submission form

**Project name:** Dateline

**One-line pitch:** A news-intelligence desk on HydraDB where every answer shows the reports
it came from, when they were published and how they connect. 89.9% on MultiHop-RAG against
72.2% for vector RAG with the same model.

**Technical: metric, baseline, improvement**

Benchmark: MultiHop-RAG, 609 news articles, 2,556 questions with gold answers. The dataset
has no official dev portion, so we held out 2,045 questions by hash before writing retrieval
code and tuned only on the other 511.

Metric: answer accuracy with a strict scorer (every gold word, no partial names), plus the
official scorer, cost and latency per question, with bootstrap intervals and paired
comparisons.

Baseline: vector RAG in the benchmark's own configuration (bge-base, 256-token chunks with
metadata, top 10), same text, same model (claude-haiku-5-5), same prompt. We also built BM25
and hybrid baselines, which are stronger on this corpus.

Result on the 2,045 held-out questions, with claude-opus-5-5 for every system: Dateline
89.9%, vector RAG 72.2%: 17.8 points ahead (95% interval 16.0 to 19.6). Dateline answers 393
questions vector RAG gets wrong and loses 30. Cost $0.035 against $0.020 per question, 2.8 s
against 1.3 s.

With the cheapest model (claude-haiku-5-5), all 2,045 questions for every system: Dateline
81.8%, vector RAG 65.3%, hybrid 71.3%, BM25 72.1%, gold evidence 82.2%, at $0.001 a question.
More text does not close the gap: vector RAG given as many tokens as Dateline (top 18
passages) reaches 69.2%, still 12.6 points behind (95% interval 10.7 to 14.4).
Dateline on the cheapest model beats vector RAG on the most accurate one by 9.6 points at one
nineteenth of the cost. `make eval` reruns the numbers; every stored answer is in the
repository. We report two rounds: 80.0% first, then 89.9% after changes made on dev only.

Where HydraDB and the graph do the work: each report a question refers to ("the TechCrunch
report published on November 6") becomes a slot that is filled by hops in HydraDB,
Publisher ← PUBLISHED_BY ← Article and Day ← PUBLISHED_ON ← Article, then ranked by the
entities SelfGraph extracted (ABOUT, MENTIONS). A further hop finds the entities the chosen
reports share. Without the publisher and day hops accuracy falls by 13 points, to the level
of vector RAG (the ablation is in the README). Comparison questions go from 42% to 66% and
time-order questions from 42% to 68%. No embeddings are used in the graph path.

**Go-to-market: who wants it**

Analysts who must answer from the news and show the trail: adverse-media and due-diligence
teams at banks and fintechs first, then communications, competitive-intelligence and
newsroom research desks. They pay per seat for search tools that return documents. Dateline
returns the answer, the path and the sources, says so when the archive is silent, and costs
about a tenth of a cent a question to run on the cheapest model. Social post: POST_URL

## X post

> Vector RAG scored 72% on MultiHop-RAG. The same model with a graph scored 90%.
>
> I built Dateline for the @hydra_db Prove It hackathon: a news desk on HydraDB + SelfGraph
> where every answer shows its path and its sources.
>
> Same text, same LLM, 2,045 held-out questions. `make eval` reruns all of it.
>
> LIVE_APP_URL
> https://github.com/samay-hash/Dateline

Follow-up replies:

> Why the graph wins: analysts' questions say where to look. "Did TechCrunch report X before
> Fortune reported Y?" A vector index sees one sentence. The graph resolves each report as
> hops: Publisher ← Article → Day, then the people and companies it is about.

> Biggest gains: comparing two reports (50% → 85%) and time order (56% → 82%). On "who links
> these reports" vector RAG was already at 97%.

> The part I like most: the graph with the cheapest model (82%) beats vector RAG with the
> most expensive one (72%), at one nineteenth of the cost per question.

> What did not work: I expected the extracted entities to carry the result. On this
> benchmark they add no measurable accuracy. Resolving each report by publisher and date
> hops does (+13 points). The ablation is in the README.

> Also found a SelfGraph bug on the way: Uber, Boeing and Tesla merged into one node because
> each was called "the company". Reproduction and fix proposal in the repo.

## LinkedIn post

> RAG finds the passage that looks right. It cannot tell you which report said it, or which
> one said it first.
>
> For the HydraDB Prove It hackathon I built Dateline, a news-intelligence desk on HydraDB
> with SelfGraph. You ask a question across an archive of 609 news reports. It answers and
> shows the path: the publishers, the reports in time order, the people and companies that
> link them, and every passage it read.
>
> I measured it on MultiHop-RAG, a public benchmark, with 2,045 questions held out before I
> wrote any retrieval code:
>
> • Dateline (graph on HydraDB): 89.9%
> • Vector RAG, same text, same model: 72.2%
>
> And with the cheapest model, at a tenth of a cent a question: Dateline 81.8%, vector RAG
> 65.3%. The graph with the cheapest model beats vector RAG with the most expensive one.
>
> Who is it for? Due-diligence and adverse-media analysts, communications teams and research
> desks: people who have to answer from the news and keep the trail for an auditor.
>
> Every number reruns with `make eval`. Code, stored answers and the ablations are open.
>
> Live: LIVE_APP_URL
> Code: https://github.com/samay-hash/Dateline
>
> #HydraDB #GraphRAG #RAG

Tag the HydraDB company page in the post.

## Loom walkthrough (about four minutes)

Say what the screen shows: if an answer differs from the lines below, read the screen.

1. **Hook (15 s). Benchmark tab, top.** "Vector RAG answers 72% of these news questions.
   Same text, same model, with a graph on HydraDB: 90%. This is Dateline."
2. **The problem (20 s). Ask tab, before asking.** "Analysts ask things like: did TechCrunch
   report this before Fortune did? Vector RAG turns that into one embedding and fetches
   chunks that look similar. It cannot tell which half of the question is about which
   report, or when each was published."
3. **Ask (45 s). Click "Which report came first", compare box on.** "Dateline turns each
   report the question mentions into a slot. In HydraDB it hops from the publisher to its
   reports and their days, the model picks the report each part of the question means, and
   it finds the people and companies they share." Point at the answer, the path, the hops
   with their milliseconds, and the answer without the graph. Scroll to Sources and open one.
4. **Not in the archive (15 s). Click the last example.** "When the archive does not have
   it, Dateline says so instead of guessing."
5. **Connect two names (20 s).** Sam Altman and Microsoft: a strong link, quoted from the
   reports. Then The Epstein files and Donald Trump: no report names both; the app says so
   and marks the indirect chain as a weak link.
6. **Benchmark (75 s). Benchmark tab.** "MultiHop-RAG is a public benchmark: 609 news
   reports from 49 publishers, 2,556 questions with gold answers. It has no official test
   split, so before writing retrieval code we split it by a hash: 511 questions to tune on,
   2,045 held out. Every number here is on the 2,045. In each table every system uses the
   same model and the same prompt; only how passages are found differs.
   With Opus, 89.9% against 72.2%, and the intervals do not overlap. The bars show where it
   comes from: questions one report can answer, both near 98%. Comparing two reports, 50 to
   85. Order over time, 56 to 82. Those need to know which report is which, and the graph
   knows.
   With Haiku we built every baseline we could: keyword, hybrid, and vector RAG given as much
   text as Dateline reads, 69%. More text does not close the gap. The last row hands the
   model the gold sentences: 82.2%. Dateline is at 81.8%, so finding the right reports is
   close to solved.
   Dateline costs a tenth of a cent a question on Haiku and takes three seconds, twice
   vector RAG, because of one small model call that picks the report. Without it: 80% in 1.4
   seconds."
7. **The graph does the work (20 s). README ablation table.** "Take out the publisher hops
   and accuracy falls 13 points, to vector RAG's level."
8. **Rerun it (15 s). Terminal: `make eval-quick`.** "Every stored answer is in the repo, and
   `make eval` reruns every number, about ten dollars on Haiku."
9. **Who pays (20 s).** "Due-diligence and adverse-media teams at banks and fintechs. They
   must answer from the news and show an auditor where it came from. Dateline gives the
   answer, the path and the sources for a tenth of a cent."
