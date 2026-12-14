# The benchmark

This folder measures Dateline's retriever against vector, keyword and hybrid RAG on
[MultiHop-RAG](https://github.com/yixuantt/MultiHop-RAG) (Tang and Yang, COLM 2024). It holds
the harness, the baselines, the scorers and every stored answer. The product is in
[`dateline/`](../dateline); the benchmark calls the same retriever the app uses.

One thing differs from the app: the answer prompt. The app asks for an explained answer with
citations. The benchmark's gold answers are a word or a name, so here every system answers
through the benchmark's own prompt ([`prompt.py`](prompt.py)).

## The result

2,045 held-out questions over 609 news articles. Within each table every system reads the
same text and answers with the same model and the same prompt. Only the way passages are
found differs.

**With the most accurate model (`claude-opus-5-5`)**

| System | Accuracy | 95% interval | Cost per question | Time per question |
|---|---|---|---|---|
| **Dateline: graph on HydraDB** | **89.9%** | 88.6 to 91.3 | $0.035 | 2.79 s |
| Vector RAG (bge-base, 256-token chunks, top 10) | 72.2% | 70.2 to 74.2 | $0.020 | 1.29 s |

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
RAG with its top 10 passages about 4,700. Given its top 18 passages, about 8,300 tokens,
vector RAG gains 3.9 points and stays 12.6 behind (95% interval 10.7 to 14.4). The graph path
on its own reads 3,800 tokens and is still 8.8 points ahead of it.

**The graph is worth more than the bigger model.** Dateline with the cheapest model scores
81.8% where vector RAG with the most accurate model scores 72.2%: 9.6 points more (95%
interval 7.5 to 11.5) at about one nineteenth of the cost per question.

Where the gain comes from, per question type (Dateline against vector RAG):

| Question type | Share | Opus: Dateline | Opus: vector RAG | Haiku: Dateline | Haiku: vector RAG |
|---|---|---|---|---|---|
| Two reports compared | 33% | 84.5% | 50.1% | 69.1% | 41.9% |
| Order and change over time | 23% | 82.1% | 56.0% | 69.9% | 42.3% |
| Who or what links several reports | 32% | 98.3% | 97.5% | 97.2% | 94.5% |
| Not in the archive | 12% | 97.9% | 97.9% | 99.2% | 97.5% |

Accuracy is our strict metric (below); the official MultiHop-RAG scorer gives the same
picture (89.9% for Dateline on Opus, 82.1% on Haiku).

## The rounds we ran on the test set

A test set stops being a test once you look at it and change things, so here is every time
we scored it.

| Round | When | What ran on test | Result |
|---|---|---|---|
| 1 | 13 Dec | A design with no model call in retrieval, cheapest model, every system | Dateline 80.0%, vector RAG 65.3% |
| 2 | 13 Dec | The same plus the model's pick among each slot's candidates, on both models | Dateline 81.8% (Haiku), 89.9% (Opus). **These are the numbers above** |
| Baselines completed | 14 Dec | Vector RAG on Opus finished from 1,775 to all 2,045 questions; vector RAG with 18 passages added on Haiku | 72.2%; 69.2% |
| Check of the final code | 14 Dec | 1,649 questions re-answered by Dateline on Haiku, then stopped to limit cost | 81.5%, against 81.3% in round 2 on the same questions |

Having seen round 1's totals, we went back to dev only and made two changes. First, the
answer model: with the gold evidence in hand, Haiku scores 81 to 83% on dev, Sonnet 5.5
77.7% and Opus 5.5 92.6%, so the model was the ceiling. Second, the step where the model
picks each slot's report from the graph's shortlist, which raised the share of slots filled
with a gold article from 75% to 86% on dev. On dev with Opus, where every baseline ran in
full: Dateline 89.4%, Dateline without the model call 87.7%, keyword RAG 81.4%, vector RAG
68.1%.

**After round 2 we changed the product, and did not rerun the whole test set.** We repaired
the wrongly merged entities and rebuilt the graph, and widened the question parser (lower
case, more date forms). Both were checked on dev by retrieval alone: the share of gold
sentences found moved from 71.4% to 71.2%. Rerunning both models on test would have cost about $77, so
instead we show how little moved:

- **Retrieval, which needs no model.** 1,761 of the 2,045 test questions retrieve exactly the
  passages they did in round 2. Over all of them the share of gold sentences found is 69.9%
  before and after, and of gold articles 79.7% before and after. `make retrieval-check`
  reruns this for free.
- **Answers.** The final code re-answered 1,649 test questions on Haiku before we stopped it:
  81.5%, against 81.3% in round 2 on the same questions (difference 0.2 points, 95% interval
  −1.0 to +1.5). Those answers are in `results/final-check/`.

Between rounds we worked on the 511 dev questions and on the product, never on test
questions. One finding below comes from the test set itself (the breakdown by how many
publishers a question names). We report it and have not tuned anything on it.

## How we kept it fair

**Dataset.** 609 English news articles from 49 publishers, 26 September to 25 December 2023,
and 2,556 questions with gold answers and gold evidence sentences from 2 to 4 articles each.

**Split.** MultiHop-RAG ships as one evaluation set with no dev portion. We fixed one before
writing any retrieval code: a question is `dev` when the SHA-256 of its text is divisible by
five (511 questions), `test` otherwise (2,045). The rule is in
[`dateline/data.py`](../dateline/data.py). Each question type has the same share of both:

| Type | Dev (511) | Test (2,045) |
|---|---|---|
| Two reports compared | 33.5% | 33.5% |
| Who or what links reports | 32.7% | 31.7% |
| Order and change over time | 22.5% | 22.9% |
| Not in the archive | 11.4% | 11.9% |

**Same text, same model, same prompt.** All systems read the 609 article bodies. Within a
table all answer with one model at effort `low` through the official MultiHop-RAG answer
prompt, plus one sentence asking for a bare answer (the official scorer splits on
whitespace, so it marks "Yes." wrong against "Yes"; the sentence removes that noise for every
system alike).

**Baselines.** Vector RAG follows the benchmark's own baseline: 256-token chunks with 25
overlap, the article's title, source and publication time embedded with each chunk,
`BAAI/bge-base-en-v1.5`, top 10. Because keyword search turned out stronger than embeddings
on this corpus, we also report BM25 and a vector plus BM25 fusion. A fourth run gives vector
RAG its top 18 chunks, about as many tokens as Dateline reads. The gold-evidence row hands
the model the gold sentences and shows the ceiling for that model.

**Metrics.** *Strict*: lowercase, strip punctuation and articles; every gold word must be in
the answer, and a yes/no answer must not also contain the opposite. *Official*: the
benchmark's `qa_evaluate.py`, reproduced word for word; it counts any shared word, so "Sam
Altman" passes for "Sam Bankman-Fried". We report both and lead with strict. Intervals are a
bootstrap over questions (2,000 resamples, fixed seed); comparisons are paired.

**Cost and latency** are per question, end to end: retrieval, Dateline's own model call and
the answer call, at $0.10 and $0.50 per million input and output tokens for Haiku and $4 and
$20 for Opus.

## What each part of the graph contributes

Measured in round 1 on the first 600 test questions, cheapest model, no model call in
retrieval, each row paired with the first:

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

Resolving each report reference by hops carries the result: take the publisher and day hops
away and accuracy falls to the level of vector RAG. The day hops matter where a date is given
(time-order questions drop from 63.2% to 56.4% without them). The entity hops, the clause
split and the graph records are within noise on accuracy. In the product, the entities and
the facts between them are what Screen a name and Connect are made of.

The same picture from another side: accuracy by how many publishers a test question names
(cheapest model, questions with an answer in the archive).

| The question names | Questions | Dateline | Keyword RAG | Vector RAG |
|---|---|---|---|---|
| one publisher | 272 | 76.5% | **81.6%** | 72.1% |
| two or more publishers | 1,509 | **79.8%** | 66.4% | 58.6% |
| no publisher | 21 | 90.5% | 85.7% | 85.7% |

The whole gain is on questions about two or more reports, which is where a question has to
be split by report. On questions that name one publisher, keyword search is ahead. We saw
this on the test set, so we have not tuned anything for it.

## What this result does not show

- The questions name their publishers (99% of those with an answer do), so the publisher and
  day hops do most of the work. A corpus whose questions name people and companies but not
  outlets would lean on the entity hops instead, and we have not measured that.
- MultiHop-RAG's questions were written by a language model in a few fixed forms, and dev
  and test share them. Tuning on dev therefore also fits those forms. The product parser was
  widened afterwards for how people write, and that did not change the score.
- The reported numbers are round 2's. The final code was checked on retrieval for all test
  questions and on answers for 1,649 of them, not rerun in full.
- Putting the graph records in the prompt did not help accuracy and may cost a little. We
  chose the system on dev and report it unchanged.
- Dateline costs more per question than the top-10 baselines: it reads about 8,100 tokens
  over two model calls against 4,700 in one, and takes about 3 s against 1.3 s. Its own model
  call is most of the extra time; without it Dateline scores 80.0% in 1.37 s.
- On Opus we ran the keyword, hybrid and gold-evidence rows only on dev, to limit cost.
- The baselines are not starved of metadata: every chunk they index carries the article's
  title, source and publication time, as in the benchmark's own baseline.
- Gold answers were generated with GPT-4 and are noisy: with the gold sentences in hand
  Haiku scores 82.2% on test and Opus 92.6% on dev.
- One run per system. Answers are not deterministic; a rerun moves a system by about a
  point.

## Reproduce

Needs the setup in the [main README](../README.md#run-it) plus `make index` for the vector
baseline.

```bash
make report            # re-score the committed answers: no model calls, no cost
make retrieval-check   # rerun retrieval without the model and compare it with the committed answers
make eval-quick        # every system on the first 100 test questions, a few cents
make eval              # every system on all 2,045 test questions with Haiku, about $10
make eval MODEL=claude-opus-5-5 SYSTEMS=vector,graph-resolve   # the most accurate tier, about $112
```

`make eval` writes to `results/rerun-*`, so the committed answers stay as they are.
`make retrieval-check` reruns retrieval for the systems that need no model and counts the
questions that retrieve exactly the stored passages: all 2,045 for keyword RAG, and 1,761 of
2,045 for Dateline, the rest being the questions the entity repair and the wider parser
touched after round 2.

## What is here

```text
eval.py       the runner: retrieve, answer, score, resume; --retrieve-only, --report-only
systems.py    the systems under test: vector, hybrid, BM25, gold evidence, and Dateline's variants
vector.py     the vector and hybrid baselines
chunks.py     the baselines' 256-token chunks
prompt.py     the answer prompt every benchmarked system uses
metrics.py    official and strict scoring, bootstrap intervals, paired comparison
summary.py    writes results/summary.json, which the app's Benchmark tab reads
check.py      reruns retrieval and compares it with the committed answers
tune.py       the dev-only retrieval tuner
results/
  test-claude-haiku-5-5/    every answer of every system, cheapest model (rounds 1 and 2)
  test-claude-opus-5-5/     the most accurate model (round 2)
  final-check/              the 1,649 test questions re-answered with the final code
  dev-*/                    the dev runs each choice was made on
  ablation-test600/         the ablation
  probe-oracle-*/           the answer models compared on gold evidence (dev)
```
