# Video part 4: Benchmark (about 2.5 minutes)

## Words to understand first

| Word | Meaning |
|---|---|
| MultiHop-RAG | A public test: 609 news reports and 2,556 questions with known correct answers |
| Held-out questions | The final exam: 2,045 questions set aside before writing search code, never used for tuning |
| Vector RAG | The standard way to give an AI documents: find text that looks similar to the question |
| Keyword RAG (BM25) | Plain keyword search |
| Hybrid RAG | Vector and keyword search mixed |
| 95% interval | How much the score could move by luck. If two ranges do not overlap, the gap is real |
| Gold evidence (ceiling) | The model is handed the exact correct sentences: the best score possible |

## 1. What this test is (20 s). Top of the page
**Say:** "To prove it works, I measured it on MultiHop-RAG, a public benchmark: the same 609 news reports, and 2,556 questions with known correct answers. Before writing any search code, I set aside 2,045 questions as a final exam, and tuned only on the other 511."

## 2. Why it is fair (10 s)
**Say:** "In each table, every system reads the same text, uses the same AI model and the same prompt. The only difference is how it finds the passages."

## 3. The top table (20 s). Point at 89.9% and 72.2%
**Say:** "With the most accurate model, Claude Opus, Dateline answers 89.9% correctly. Vector RAG, the standard method, gets 72.2%. The 95% intervals do not overlap, so this gap is not luck."

## 4. The bars (25 s). Point at each pair
**Say:** "The bars show where the gain comes from. When one report is enough, both are near 98%. But when the question compares two reports, Dateline gets 84.5% and vector RAG 50%. For order over time, 82% against 56%. Those are exactly the questions where you need to know which report is which, and when it came out. That is what the graph knows."

## 5. The cheapest model (30 s). Scroll to the second table
**Say:** "With the cheapest model, Claude Haiku, I tested every baseline I could build: keyword search, hybrid search, and even vector RAG given as much text as Dateline reads. The best of them reaches 72%. Dateline reaches 81.8%. The last row hands the model the correct sentences directly: 82.2%. That is the ceiling, and Dateline is almost there. In fact, Dateline on the cheapest model beats vector RAG on the most expensive one, at a nineteenth of the cost."

## 6. Cost and time (15 s). Point at the last two columns
**Say:** "It costs about a tenth of a cent per question and takes about three seconds. That is slower than vector RAG because of the one step where the model picks the report. Without that step, it still scores 80% in 1.4 seconds."

## 7. Honesty (15 s). Point at the grey paragraph at the top
**Say:** "These numbers were measured before my last product changes. Instead of rerunning everything, I checked: retrieval is identical on 1,761 of the 2,045 questions, and the re-answered questions score the same, 81.5 against 81.3. Every answer is stored in the repo, and one command, make eval, reruns all of it."

## 8. Close (15 s). Look at the camera
**Say:** "So Dateline is a product for news analysts: ask a question, screen a name, connect two names, with every answer traced to its source. And the numbers show the graph does real work that a vector index cannot. Thank you."
