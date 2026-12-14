# Video scripts

Two videos. Record both yourself, with your own voice: no AI voiceover.

- **Technical walkthrough** (Loom, screen and face, about 6 minutes): what we built, the
  problems we hit and how we solved them.
- **Launch video** (30 to 45 seconds, for X and LinkedIn): the product, no slides.

Say the lines in your own words. If the screen shows something different from a line below,
say what the screen shows.

## Before you record

1. Open the live app. Ask one question first so the model is warm.
2. Open in other tabs: `README.md` on GitHub, `benchmark/README.md`, issue
   [#1467](https://github.com/hydra-db/selfgraph/issues/1467), and a terminal in the repo with
   `make repair-report` and `make retrieval-check` already run (both are free).
3. In Loom choose "Screen and camera".

## Technical walkthrough

**1. What it is (30 s). App, Ask tab.**
"This is Dateline. It is a research desk for the news, built on HydraDB with SelfGraph. You
can ask it a question, screen a name, or connect two names. Every answer cites the reports it
came from."

**2. Ask (60 s). Click "Which outlet reported first".**
"I ask: did TechCrunch report on Sam Altman's firing before Fortune did? The answer is yes,
and it gives the two dates. Each sentence has a source number. If I click the number, it
jumps to the passage it came from. This line, 'Citations checked', is SelfGraph's
check_citations: with no model, it checks that the names and numbers in each sentence are in
the source it cites."
Point at the left column.
"Here is how it found the answer. It read two reports in my question, TechCrunch and
Fortune. It walked the graph in HydraDB from each publisher to its reports. The model picked
the right report from a short list. And here, below the answer: plain keyword search over the
same passages could not answer, because it never found the Fortune report."

**3. People do not type like a benchmark (20 s). Click "Typed in a hurry", then "Coverage over a week".**
"It also works when I type in lower case, and when I give a range of dates."

**4. Screen a name (50 s). Screen tab, click "Binance".**
"This is the part for a due-diligence analyst. I pick Binance. I get every report that names
it in time order, coverage by week, who published them, and who appears with it. And these
are facts SelfGraph extracted, like 'Binance pleaded guilty'. Each fact is shown only with
the sentence of the report that states it, so I can check it."

**5. Connect two names (20 s). Connect tab: Sam Altman and Microsoft.**
"Two names: it shows the reports that name both, and how strong the link is."

**6. How it is built (50 s). README, the diagram.**
"SelfGraph reads each article. It stores the text as passages and extracts people, companies
and the facts between them. I add one node for each report, linked to its publisher and its
day. All of it is in HydraDB. At question time there are three or four Cypher queries. Each
one takes a few milliseconds, because it seeks by key."

**7. Problem one: wrong merges (60 s). Issue #1467, then terminal with `make repair-report`.**
"The biggest problem was in the graph itself. SelfGraph merges two entities when they share
an alias. A language model lists 'the company' as an alias for every company. So Uber, Boeing
and Tesla all became one node with Alameda Research. Taylor Swift was merged with a football
player called Swift. I reported it to SelfGraph, this is issue 1467. Then I fixed it in my
own pipeline. This repair step reads the article text to decide which name each mention
really was. It gave 968 entities back their own node, with no model call."

**8. Problem two: I built for the benchmark first (45 s). App.**
"My second mistake: I started from the benchmark. My first app answered 'Yes' and nothing
else, because it used the benchmark's prompt. And my parser only understood questions written
the way the benchmark writes them. Lower case broke it. 'Nov 6' was not a date. So I rebuilt
the answer, with an explanation and citations, and I rebuilt the parser for how people really
write. Then I measured again, last."

**9. Problem three: HydraDB limits and a small laptop (30 s). README, "What went wrong".**
"HydraDB stops a query after 30 seconds, and SelfGraph's writes scan the whole graph. My
build stopped near article 450. I raised the query limit for the build, and at question time
I only use hops that seek by key. I also have an 8 GB laptop, and HydraDB's cache defaults to
8 GB, so I had to set it."

**10. The benchmark (60 s). App, Benchmark tab, then `benchmark/README.md`.**
"The benchmark is MultiHop-RAG: 609 news reports and 2,556 questions with gold answers. It
has no test split, so I split it by a hash before writing retrieval code: 511 questions to
tune on, 2,045 held out. Every system gets the same text, the same model and the same prompt.
With the cheapest model, Dateline scores 81.8 and vector RAG scores 65.3. I also gave
vector RAG as much text as Dateline reads: it reached 69. With the most accurate model,
Dateline scores 89.9 and vector RAG 72.2. These numbers are from before my last product
changes. I did not pay to rerun everything, so I checked it two cheaper ways: retrieval is
the same on 1,761 of the 2,045 questions, and on the 1,649 questions I did re-answer, the
final code scores 81.5 against 81.3 before. I report every round I ran on the test set."

**11. What it does not show (25 s). `benchmark/README.md`, the limits.**
"Two honest points. The benchmark's questions name their publishers, so the publisher and
date hops do most of the work there. And on questions that name only one publisher, keyword
search is ahead of Dateline. The gain is on questions about two reports."

**12. Who it is for (20 s). Screen tab.**
"Dateline is for analysts who must answer from the news and show the trail: due-diligence
teams at banks first. It costs about a tenth of a cent a question. Thank you."

## Launch video (30 to 45 seconds)

Record the screen only, at normal speed, then cut. Speak the lines or put them on screen as
captions; do not use a generated voice.

| Seconds | Screen | Line |
|---|---|---|
| 0 to 5 | Ask tab, typing the question | "Ask the news a question." |
| 5 to 13 | The answer appears: "Yes", the two dates, the source numbers | "Get the answer, the reports, and the dates." |
| 13 to 18 | Click a source number; the passage lights up | "Every sentence cites its source. Every citation is checked." |
| 18 to 27 | Screen tab, click Binance; scroll the facts | "Screen a name: every report, every fact, with the sentence it came from." |
| 27 to 34 | Benchmark tab, the bars | "On a public benchmark: 90%, against 72% for vector RAG." |
| 34 to 40 | The Dateline name and the link | "Dateline. Built on HydraDB with SelfGraph." |
