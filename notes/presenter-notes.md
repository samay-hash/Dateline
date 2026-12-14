# Dateline: presenter notes

For you, to read from while recording the Loom and answering judges. Every number here
matches the README and the app's Benchmark tab.

---

## 0. Links and status

| What | Where | Status |
|---|---|---|
| Live app | https://splendid-proactive-imprecise.ngrok-free.dev | Temporary: runs from this laptop, stops if it sleeps. Permanent Hugging Face link still to do |
| Code | https://github.com/samay-hash/Dateline | Pushed. **Private: make it public before submitting** |
| SelfGraph bug report | https://github.com/hydra-db/selfgraph/issues/1467 | Open, waiting for a maintainer's approval |
| Form answers, X and LinkedIn posts, Loom script | `docs/launch-kit.md` | Ready; fill in the live app, Loom and post links |
| Loom video | LOOM_URL | To record |
| Social post tagging HydraDB | POST_URL | To post |

---

## 1. The ten-second version

Dateline is a news-intelligence desk built on HydraDB. You ask a question across an archive
of news reports; it answers and shows which reports it used, when they were published and how
they connect. On the public MultiHop-RAG benchmark it scores **89.9%** against **72.2%** for
vector RAG, with the same text and the same model.

---

## 2. The hackathon rules, and how we meet each

| Rule | What we have |
|---|---|
| Build on HydraDB as the graph database | The whole graph is stored in HydraDB and walked with Cypher queries on every question |
| SelfGraph turns text into the graph | SelfGraph 0.3.0 extracted entities and facts from all 609 articles |
| Pick an industry | News and intelligence |
| Public benchmark with real documents, gold answers and a test split | MultiHop-RAG. It has no official split, so we made one by hash before writing retrieval code |
| Beat vector RAG on the same text with the same LLM | +17.8 points on Opus, +16.5 on Haiku |
| Report accuracy, cost and latency per question | Benchmark tab and README tables |
| `make eval` reruns every number | Yes; every stored answer is in `results/` |
| Engineering judging: real gain over a fair baseline, graph doing work a vector index can't, rerunnable numbers | Four baselines plus a matched-text one, a gold-evidence ceiling, an ablation, `make eval` |
| Go-to-market judging: who needs it, would they pay | Due-diligence and adverse-media teams (section 17) |
| Submission | Live app, public repo, Loom, form, social post tagging HydraDB |

---

## 3. The problem

- Vector RAG cuts the archive into chunks and gives the model the 10 chunks that look most
  like the question.
- An analyst's question often points at specific reports: "Did TechCrunch report on Sam
  Altman's firing before Fortune did?" That is two reports, each with a publisher and a date.
- A vector index turns the whole question into one embedding. It cannot tell which half of
  the question is about which report, and nothing in an embedding says a chunk came from
  TechCrunch on a given day.
- On the test set, vector RAG retrieves every gold sentence for only 13% of questions.

---

## 4. How Dateline works

### 4.1 Building the graph (done once)

1. SelfGraph reads each article and extracts entities (Person, Organization, Team, Product,
   Event, Place, Work) and facts between them (for example CEO_OF, SUED).
2. We add structure: an **Article** node for each report, linked to its **Publisher**
   (`PUBLISHED_BY`), its **Day** (`PUBLISHED_ON`), and the entities it is **ABOUT** or
   **MENTIONS**.
3. Everything is stored in HydraDB. SelfGraph also stores the article text as **Chunk** nodes
   (3,320 passages), which Dateline quotes from.
4. The extraction of every article is saved in `graph_cache/extraction/` (609 files), so the
   graph rebuilds with no model cost (`make graph`).

### 4.2 Answering a question (the five steps shown in the app)

Example: *"Did TechCrunch report on Sam Altman's firing before Fortune did?"*

1. **Read the question.** Each report the question refers to becomes a *slot*: here a
   TechCrunch slot and a Fortune slot. A date next to a publisher joins that slot. The
   question is split into clauses so each slot knows which words describe it.
2. **Walk the graph in HydraDB.** `Publisher ← PUBLISHED_BY ← Article` and
   `Day ← PUBLISHED_ON ← Article` give each slot its candidate reports. Their overlap is
   often only a handful.
3. **Pick the right report.** The graph ranks each slot's candidates by how well their
   passages match that slot's clause. The model reads the best six (title, date, two
   sentences each) and says which one the question means. *The graph cut 609 reports to six;
   the model only has to choose.*
4. **Find what links them.** One more hop from the chosen reports to what they are `ABOUT`
   gives the people and companies they share, plus the reports' order in time.
5. **Answer from those reports only.** The best sentences of each chosen report are quoted
   from the Chunk nodes, plus three passages found by plain keyword search as a safety net.
   The answer model writes the answer; the app shows the path and every passage.

Facts to quote:
- A question costs three or four Cypher queries, about 0.13 s in total; each hop takes 2 to
  60 ms.
- No embeddings are used anywhere in the graph path.
- Step 3's model call is the only extra model call. Without it, Dateline still scores 80.0%
  on Haiku, in 1.37 s.

---

## 5. The data: every number

| Item | Number |
|---|---|
| News reports (articles) | **609** |
| Publishers | **49** |
| Date range | **26 September to 25 December 2023** |
| Topics | Sports 211, Technology 172, Entertainment 114, Business 81, Science 21, Health 10 |
| Words in the archive | about 1.06 million (about 1.4 million tokens) |
| Distinct names in the graph (people, companies, events and so on) | **18,589** |
| Passages SelfGraph stored for quoting | 3,320 |
| Chunks in the vector baseline's index (256 tokens, 25 overlap) | 6,271 |
| Benchmark questions, each with a gold answer and gold evidence sentences | **2,556** |
| Dev questions (used for tuning) | **511** |
| Test questions (held out; every reported number) | **2,045** |

Source: MultiHop-RAG, Tang and Yang, COLM 2024. Gold evidence comes from 2 to 4 articles per
question.

---

## 6. The four question types

| Name in the app | Benchmark name | Test questions | What it asks |
|---|---|---|---|
| Two reports compared | comparison | 685 (33%) | "Does the TechCrunch report say X while the Fortune report says Y?" Answer: yes or no |
| Who or what links reports | inference | 649 (32%) | "Which person or company appears in both reports...?" Answer: a name |
| Order and change over time | temporal | 468 (23%) | "Did A report it before B?" or "Was the coverage consistent between two dates?" |
| Not in the archive | null | 243 (12%) | The archive has no answer. Right answer: "Insufficient information" |

---

## 7. The split, and why it is not overfitting

- MultiHop-RAG ships as one evaluation set with no dev portion.
- Before writing any retrieval code we fixed a rule: a question is **dev** when the SHA-256
  hash of its text is divisible by five (511 questions), **test** otherwise (2,045).
- Every design choice was made on dev. Each system answered the test set once per round.
- The organizer (Arrry, on Discord) answered a team using MultiHop-RAG: *"It's fine, keep train
  and test split diverse and don't overfit."* Our split is diverse:

| Type | Dev (511) | Test (2,045) |
|---|---|---|
| Two reports compared | 33.5% | 33.5% |
| Who links reports | 32.7% | 31.7% |
| Order over time | 22.5% | 22.9% |
| Not in the archive | 11.4% | 11.9% |

---

## 8. The systems compared (the rows)

| Row | What it is |
|---|---|
| **Dateline (graph on HydraDB)** | The full system, as in the app |
| Dateline, no model call in retrieval | The graph picks the reports on its own, without step 3's model call |
| Dateline, graph path only | Also without the three keyword passages (the safety net) |
| Vector RAG (bge-base, top 10) | The benchmark's own baseline: `BAAI/bge-base-en-v1.5` embeddings, 256-token chunks with 25 overlap, each chunk carrying the article's title, source and date, top 10 chunks |
| Vector RAG given as much text as Dateline (top 18) | The same, with 18 chunks: about 8,300 tokens, a little more than Dateline reads |
| Hybrid RAG (vector + keyword) | Vector and BM25 results merged by reciprocal rank fusion |
| Keyword RAG (BM25, top 10) | Plain keyword search; the strongest baseline on this corpus |
| Gold evidence sentences (ceiling) | The model is handed the exact gold sentences. No retrieval can do better than this |

Within each table every system reads the same 609 articles and answers with the same model,
the same effort setting (`low`) and the same prompt: the official MultiHop-RAG answer prompt
plus one sentence asking for a bare answer.

---

## 9. How to read the Benchmark tab

- **Accuracy:** share of the 2,045 test questions answered correctly, with our *strict* scorer:
  after lowercasing and removing punctuation and "a/an/the", every word of the gold answer
  must be in the answer, and a yes/no answer must not also contain the opposite. The
  benchmark's *official* scorer counts any shared word ("Sam Altman" passes for "Sam
  Bankman-Fried"); we report both and lead with strict. Official: Dateline 89.9% on Opus,
  82.1% on Haiku.
- **95% interval:** how far the score could move by chance, from a bootstrap over questions
  (2,000 resamples, fixed seed). When two systems' intervals do not overlap, the gap is real.
- **Cost per question:** the model bill for one question, end to end: Dateline's own model
  call plus the answer call. Prices: Haiku $0.10 / $0.50 per million input / output tokens,
  Opus $4 / $20.
- **Time per question:** seconds from question to answer, end to end.
- **Bars:** accuracy per question type, Dateline (blue) against vector RAG (grey).

---

## 10. The results

### 10.1 Most accurate model (`claude-opus-5-5`), 2,045 test questions

| System | Accuracy | 95% interval | Cost / question | Time / question |
|---|---|---|---|---|
| **Dateline** | **89.9%** | 88.6 to 91.3 | $0.035 | 2.79 s |
| Vector RAG (top 10) | 72.2% | 70.2 to 74.2 | $0.020 | 1.29 s |

- Gap: **+17.8 points** (95% interval 16.0 to 19.6, paired).
- Question by question: Dateline is right on **393** questions vector RAG gets wrong, and wrong
  on **30** it gets right.

### 10.2 Cheapest model (`claude-haiku-5-5`), 2,045 test questions, every row

| System | Accuracy | 95% interval | Cost / question | Time / question |
|---|---|---|---|---|
| **Dateline** | **81.8%** | 80.1 to 83.4 | $0.00102 | 2.99 s |
| Dateline, no model call in retrieval | 80.0% | 78.2 to 81.6 | $0.00071 | 1.37 s |
| Dateline, graph path only | 77.9% | 76.1 to 79.8 | $0.00045 | 1.25 s |
| Vector RAG (top 10) | 65.3% | 63.3 to 67.3 | $0.00054 | 1.31 s |
| Vector RAG, as much text as Dateline (top 18) | 69.2% | 67.2 to 71.2 | $0.00090 | 1.30 s |
| Hybrid RAG | 71.3% | 69.3 to 73.3 | $0.00055 | 1.61 s |
| Keyword RAG (BM25) | 72.1% | 70.2 to 74.1 | $0.00055 | 1.19 s |
| Gold evidence (ceiling) | 82.2% | 80.5 to 83.8 | $0.00009 | 0.96 s |

- Dateline vs vector RAG: **+16.5 points**; right on 404 questions vector gets wrong, wrong on 67.
- Dateline vs the strongest baseline (BM25): **+9.7 points**.

### 10.3 Where the gain comes from (by question type)

| Type | Opus: Dateline | Opus: vector | Haiku: Dateline | Haiku: vector |
|---|---|---|---|---|
| Two reports compared | **84.5%** | 50.1% | **69.1%** | 41.9% |
| Order and change over time | **82.1%** | 56.0% | **69.9%** | 42.3% |
| Who or what links reports | 98.3% | 97.5% | 97.2% | 94.5% |
| Not in the archive | 97.9% | 97.9% | 99.2% | 97.5% |

The line to say: *where one report is enough, both are near 98%. Where you have to know which
report is which and when it was published, the graph wins by 25 to 35 points.*

### 10.4 Five headline points

1. **Big, real gap:** +17.8 on Opus, +16.5 on Haiku; intervals do not overlap.
2. **More text does not close it:** vector RAG with as much text as Dateline (top 18, about
   8,300 tokens) reaches 69.2%, still **12.6 points behind** (95% interval 10.7 to 14.4). The
   graph path alone reads 3,800 tokens, less than half, and is still 8.8 points ahead of it.
3. **Close to the ceiling:** with the gold sentences Haiku scores 82.2%; Dateline scores
   81.8%. Finding the right reports is close to solved; what is left is the model's reading
   and noise in the gold answers.
4. **The graph beats the bigger model:** Dateline on Haiku (81.8%) beats vector RAG on Opus
   (72.2%) by **9.6 points** (95% interval 7.5 to 11.5), at about **one nineteenth** of the
   cost per question.
5. **Dev, where every baseline ran on Opus (511 questions):** Dateline 89.4%, Dateline without
   the model call 87.7%, keyword RAG 81.4%, vector RAG 68.1%.

### 10.5 Tokens read per question (Haiku)

| System | Input tokens |
|---|---|
| Dateline | about 8,100 (over two model calls) |
| Vector RAG top 10 | about 4,700 |
| Vector RAG top 18 | about 8,300 |
| Dateline, graph path only | about 3,800 |

---

## 11. Why the comparison is fair (say these if challenged)

- Same 609 articles, same model, same prompt, same effort setting for every system in a table.
- The vector baseline is the benchmark's own configuration, and its chunks carry title, source
  and date, so it is not starved of metadata.
- We also built keyword and hybrid baselines, which are stronger here, and compare against the
  best of them.
- Vector RAG given as much text as Dateline is still 12.6 points behind.
- The gold-evidence row shows the ceiling, and Dateline is 0.4 points under it.
- The split was fixed by hash before any retrieval code, and tuning used dev only.
- Both rounds are reported (section 13).
- Every answer of every system is stored in the repo, and `make eval` reruns all of it.

---

## 12. Proof the graph does the work (ablation)

First 600 test questions, Haiku, Dateline without the model call in retrieval, removing one
part at a time (each paired with the first row):

| Variant | Accuracy | Change | 95% interval of the change |
|---|---|---|---|
| Dateline, no model call in retrieval | 79.0% | | |
| without the publisher and day hops | 66.0% | **−13.0** | −16.3 to −9.8 |
| without any graph (keyword ranking only) | 65.2% | −13.8 | −17.3 to −10.5 |
| without the keyword safety net | 75.8% | −3.2 | −5.8 to −0.8 |
| without the day hops | 78.5% | −0.5 | −2.8 to +1.7 |
| without the entity hops | 78.5% | −0.5 | −2.5 to +1.5 |
| without the clause split | 78.0% | −1.0 | −2.8 to +1.0 |
| without the graph records in the prompt | 81.2% | +2.2 | −0.2 to +4.5 |

- **Take the publisher and day hops away and accuracy falls 13 points, to vector RAG's level.**
  Resolving each report by hops in HydraDB is what carries the result.
- The day hops matter where a date is given: time-order questions drop from 63.2% to 56.4%
  without them.
- Honest point: the entity hops, the clause split and the graph records in the prompt are
  within noise on accuracy here. They are what the path display and Connect two names are
  built from.

---

## 13. Two rounds, both reported

- **Round one:** froze a design with no model call in retrieval, ran test once on Haiku:
  **80.0%** against 65.3% for vector RAG.
- Then, on dev only, two changes:
  1. The answer model. With gold evidence on dev, Haiku scores 81 to 83%, Sonnet 5.5 77.7%,
     Opus 5.5 92.6%, so the model was the ceiling.
  2. The model call that picks each slot's report from the graph's shortlist. It raised the
     share of slots filled with a gold article from 75% to 86% on dev.
- **Round two:** ran test once: **89.9%** on Opus, **81.8%** on Haiku.
- The test set was therefore scored twice for Dateline, and round one's numbers stay in the
  tables (the "no model call in retrieval" row).

---

## 14. Cost and time

### Per question

| | Dateline | Vector RAG |
|---|---|---|
| Opus | $0.035 | $0.020 |
| Haiku | $0.00102 (a tenth of a cent) | $0.00054 |
| Time | 2.8 to 3.0 s | 1.3 s |

- **Why Dateline costs more and is slower:** step 3's model call, and it reads about 8,100
  tokens against 4,700. Without that call: 80.0% in 1.37 s at $0.00071, as fast as vector RAG.
- **Rerunning everything:** `make eval` costs about $10 on Haiku and takes under an hour.
  `make eval MODEL=claude-opus-5-5 SYSTEMS=vector,graph-resolve` costs about $112.

### The live app

- Answers with **Haiku**, Dateline's full system: about $0.001 a question.
- The "Also answer without the graph" checkbox adds one more Haiku call; that comparison uses
  **keyword search (BM25) over the same stored passages, 6 passages**, not the vector
  baseline, so the hosted app does not need an embedding model in memory.
- Limits: 20 questions per visitor (IP) per 10 minutes, 400 questions a day in total. Worst
  case about $0.40 to $0.65 a day, depending on how often the checkbox is on.
- Connect two names and the Benchmark tab make no model calls.

### If anyone asks what the research cost

About $236 in model calls in total, most of it on Opus runs ($211). Everything a judge reruns
with `make eval` on Haiku costs about $10.

---

## 15. Honest limits (from the README)

- The questions name their publishers, so the publisher and day hops do most of the work. The
  entity hops add no measurable accuracy on this benchmark. A corpus whose questions name
  people and companies but not outlets would lean on them instead; not measured.
- Putting the graph records (reports in time order, shared entities) in the prompt did not
  help accuracy and may cost a little. We chose the system on dev and report it unchanged.
- Dateline costs more per question than the top-10 baselines and takes about 3 s against 1.3 s.
- On Opus, the keyword, hybrid and gold-evidence rows ran on dev only, to limit cost.
- Gold answers were generated with GPT-4 and are noisy: with gold sentences Haiku scores 82.2%
  on test and Opus 92.6% on dev.
- One run per system; a rerun moves a system by about a point.
- The demo archive is the benchmark's (Sept to Dec 2023) so answers can be checked. The same
  pipeline builds the graph from any dated, attributed news feed; we have not measured another
  corpus.

---

## 16. The app

Header: *Searching 609 reports from 49 publishers, linked to 18,589 people, companies and other
names.*

**Ask**
- Question box, an **Ask** button, and the checkbox *Also answer without the graph, to compare*.
- Five example questions: Which report came first, Two reports compared, Who links two
  reports, Two dated reports, Not in the archive.
- Before asking, the right side explains the five steps with a small graph (TechCrunch → the
  report → 17 Nov 2023 → Sam Altman, OpenAI, Microsoft).
- After asking: the answer and why; the answer without the graph; facts (reports read, hops
  in HydraDB, reports found in, answer written in, cost, model); the path diagram; "How this
  answer was found" with each real hop and its milliseconds, the candidates, the model's pick
  and the shared names; and Sources, each with a link to the original article.
- When the archive does not hold the answer, it says so instead of guessing.

**Connect two names**
- Pick two names. If a report names both, it shows those reports with a quote from each.
- If none does, it finds one name that links them through two reports (only people,
  organizations, teams, products, events or works; never a place or a publisher).
- Each link is labelled:
  - **Strong:** the report is about both.
  - **Moderate:** the report is about one and mentions the other.
  - **Weak:** both are only mentioned in passing. The app warns: treat this as a coincidence,
    not a relationship.
- Good demo pair: Sam Altman and Microsoft (strong, several reports). Honest pair: The Epstein
  files and Donald Trump (no report names both; weak link).

**Benchmark**
- The tables and bars of section 10, read from `results/summary.json`.

---

## 17. Go-to-market: who needs it, and would they pay

- **First customer: adverse-media and due-diligence teams at banks and fintechs.** Screening a
  client means reading what was reported, by whom and when, and keeping that trail for the
  auditor. A chatbot that cannot show its sources, or that answers when the archive is silent,
  is not usable there.
- Then **communications and competitive-intelligence teams** (how coverage of a company changed
  between two dates, which outlets said what) and **research desks** in newsrooms and funds
  (checking a claim across outlets).
- **Why they would pay:** today they pay per seat for search tools that return documents, not
  answers. Dateline returns the answer, the path and the sources, and says when the archive is
  silent.
- **Unit cost:** about $0.0007 to $0.001 a question on the cheapest model, so a seat priced like
  those tools carries a margin above 95% on usage.
- **The archive is the customer's own feed:** the same pipeline ingests any set of dated,
  attributed documents.

---

## 18. What we gave back to SelfGraph and HydraDB

- **Bug report #1467:** SelfGraph's default resolver merges unrelated entities that share a
  generic alias such as "the company". In our graph, Uber, Boeing, Tesla, HP and others were
  merged into Alameda Research (96 aliases); 47 lawsuits merged into the Amazon antitrust
  lawsuit through "the case"; three MacBook sizes became one through "the laptop". Reproduced
  with no model call on 0.3.0; the code on main still has it. Next: once approved, open the
  fix PR with `Closes #1467`.
- Other notes in the README for the maintainers: SelfGraph's `search` took 2.6 s a query at
  this size, so we keep HydraDB for the hops (2 to 60 ms each); filtering on `sid` scans while
  the vertex key seeks; HydraDB's data cache defaults to 8 GiB, so `make hydradb` sets 512 MiB;
  `Source` is a reserved entity type, so we use `Publisher`.

---

## 19. Reproduce (what a judge runs)

```bash
make setup      # Python 3.12 venv and dependencies
make data       # download MultiHop-RAG, verify checksums
make hydradb    # start a HydraDB node in Docker
make graph      # build the graph from the saved SelfGraph extractions, no model cost
make index      # embed the passages for the vector baseline
make eval       # answer the 2,045 test questions with each system and print the report
```

- `make eval-quick`: the first 100 test questions (run it before recording; it takes a few
  minutes).
- `make report`: re-score the stored answers with no model calls.
- `make graph-extract`: rebuild the graph from raw text with SelfGraph's extraction (a few
  dollars, about an hour on an 8 GB laptop).

---

## 20. Loom script (about four minutes)

Say what the screen shows: if an answer differs from these lines, read the screen.

1. **Hook (15 s). Benchmark tab, top.** "Vector RAG answers 72% of these news questions. Same
   text, same model, with a graph on HydraDB: 90%. This is Dateline."
2. **The problem (20 s). Ask tab, before asking.** "Analysts ask things like: did TechCrunch
   report this before Fortune did? Vector RAG turns that into one embedding and fetches chunks
   that look similar. It cannot tell which half of the question is about which report, or
   when each was published."
3. **Ask (45 s). Click "Which report came first", checkbox on.** "Dateline turns each report
   the question mentions into a slot. In HydraDB it hops from the publisher to its reports and
   their days, the model picks the report each part of the question means, and it finds the
   people and companies they share." Point at the answer, the path, the hops with their
   milliseconds, and the answer without the graph. Scroll to Sources and open one.
4. **Not in the archive (15 s). Click the last example.** "When the archive does not have it,
   Dateline says so instead of guessing."
5. **Connect two names (20 s).** Sam Altman and Microsoft: a strong link, quoted from the
   reports. Then The Epstein files and Donald Trump: no report names both; the app says so and
   marks the indirect chain as a weak link.
6. **Benchmark (75 s). Benchmark tab.** "MultiHop-RAG is a public benchmark: 609 news reports
   from 49 publishers, 2,556 questions with gold answers. It has no official test split, so
   before writing retrieval code we split it by a hash: 511 questions to tune on, 2,045 held
   out. Every number here is on the 2,045. In each table every system uses the same model and
   the same prompt; only how passages are found differs.
   With Opus, 89.9% against 72.2%, and the intervals do not overlap. The bars show where it
   comes from: questions one report can answer, both near 98%. Comparing two reports, 50 to 85.
   Order over time, 56 to 82. Those need to know which report is which, and the graph knows.
   With Haiku we built every baseline we could: keyword, hybrid, and vector RAG given as much
   text as Dateline reads, 69%. More text does not close the gap. The last row hands the model
   the gold sentences: 82.2%. Dateline is at 81.8%, so finding the right reports is close to
   solved.
   Dateline costs a tenth of a cent a question on Haiku and takes three seconds, twice vector
   RAG, because of one small model call that picks the report. Without it: 80% in 1.4 seconds."
7. **The graph does the work (20 s). README ablation table.** "Take out the publisher hops and
   accuracy falls 13 points, to vector RAG's level."
8. **Rerun it (15 s). Terminal, `make eval-quick` output.** "Every stored answer is in the
   repo, and `make eval` reruns every number, about ten dollars on Haiku."
9. **Who pays (20 s).** "Due-diligence and adverse-media teams at banks and fintechs. They must
   answer from the news and show an auditor where it came from. Dateline gives the answer, the
   path and the sources for a tenth of a cent."

---

## 21. Questions judges may ask, and answers

| Question | Answer |
|---|---|
| Why your own split? | MultiHop-RAG has none. We fixed a hash rule (SHA-256 of the question, divisible by five) before writing retrieval code. It is in `dateline/data.py`, and every type has the same share in dev and test |
| Did you tune on test? | No. Every choice was made on the 511 dev questions. Each round ran test once, and both rounds are reported |
| Is your vector baseline weak? | It is the benchmark's own configuration, with title, source and date in every chunk. We also report keyword, hybrid and a top-18 vector run that reads as much text as Dateline; the best is 72.1% |
| Do you win just by giving the model more text? | No. Vector RAG with as much text is still 12.6 points behind, and the graph path alone reads less than half that text and is 8.8 points ahead |
| Why is it slower and more expensive? | One small model call that picks the report. Without it: 80.0% in 1.37 s, as fast as vector RAG |
| Why is the ceiling 82%, not 100%? | The gold answers were written by GPT-4 and some are wrong; Haiku also misreads some. With Opus the ceiling is about 92.6% |
| What does HydraDB do that a vector index can't? | It answers "which reports did this publisher publish on this day, and what are they about" with hops of 2 to 60 ms. Remove those hops and accuracy falls 13 points |
| Is the graph more than publisher and date filters? | The publisher and day hops carry the accuracy on this benchmark (we say so). The entity hops power the path display and Connect two names; on a corpus whose questions name people and companies rather than outlets, they would carry more. Not measured yet |
| Does it work on other news? | The pipeline ingests any dated, attributed feed. We have not measured another corpus |
| Why news from 2023? | The benchmark's gold answers are fixed to that archive; live news has no gold answers to measure against |
| Which model does the app use? Who pays? | Haiku, about $0.001 a question, with a per-visitor and a daily cap |
| What is the app's "without the graph" answer? | Keyword search (BM25) over the same passages, 6 passages, same model |
| Did you contribute to SelfGraph? | Yes, bug report #1467 (alias merges), with a no-model reproduction; the fix PR follows approval |
| Can I rerun your numbers? | `make eval`, about $10 on Haiku; `make report` re-scores the stored answers for free |

---

## 22. Words to know

| Word | Meaning |
|---|---|
| RAG | Retrieval-augmented generation: find passages, then let the model answer from them |
| Vector RAG / embedding | Each chunk becomes a list of numbers; the chunks closest to the question's numbers are fetched |
| BM25 / keyword search | Ranks chunks by shared words, weighted by how rare each word is |
| Hybrid | Vector and keyword results merged |
| Graph | Nodes (reports, publishers, days, people, companies) joined by edges (published by, about) |
| Hop | Following one edge in the graph, e.g. from a publisher to its reports |
| Slot | One report the question refers to, to be filled with a real article |
| Resolver | Step 3's model call that picks the report for each slot |
| Ablation | Removing one part to see how much it contributes |
| Oracle / gold evidence | Giving the model the exact right sentences: the best possible score |
| Bootstrap interval | Resampling the questions many times to see how much a score could move by chance |
| Paired comparison | Comparing two systems on the same questions, question by question |
| Dev / test | Practice questions for tuning / held-out questions for the final score |

---

## 23. Submission checklist

- [ ] Permanent live app link (Hugging Face Space) and update `LIVE_APP_URL` in README and launch kit
- [ ] Make the GitHub repo public
- [ ] Record the Loom (section 20) and paste its link
- [ ] Post on X and LinkedIn tagging HydraDB (`docs/launch-kit.md`) and paste the link
- [ ] Verify the Discord email; ask Arrry to look at issue #1467
- [ ] Open the SelfGraph PR once #1467 is approved
- [ ] Fill the submission form from `docs/launch-kit.md` when the form link arrives
- [ ] Confirm the exact deadline time (the previous edition closed at 9 AM IST)
- [ ] After the hackathon: rotate the Anthropic API key and stop the app
