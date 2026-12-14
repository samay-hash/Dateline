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

<!-- TABLES -->

## The rounds we ran on the test set

A test set stops being a test once you look at it and change things, so here is every time
we scored it.

<!-- ROUNDS -->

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

<!-- ABLATION -->

## What this result does not show

<!-- CAVEATS -->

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
`make retrieval-check` is the cheapest proof that the stored numbers belong to this code: for
the systems whose retrieval makes no model call, every question must retrieve exactly the
stored passages.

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
  test-claude-haiku-5-5/    every answer of every system, cheapest model, final code
  test-claude-opus-5-5/     the most accurate model
  round2/                   Dateline's answers from round 2, before the entity repair
  dev-*/                    the dev runs each choice was made on
  ablation-test600/         the ablation
  probe-oracle-*/           the answer models compared on gold evidence (dev)
```
