Split `dev`: 511 questions (inference 167, comparison 171, null 58, temporal 115). Model `claude-sonnet-5-5`, effort `low`.

| System | N | Accuracy (official) | 95% CI | Accuracy (strict) | 95% CI | Cost / question | Latency mean | p50 | p95 |
|---|---|---|---|---|---|---|---|---|---|
| `oracle` | 511 | **0.775** | [0.738, 0.810] | 0.777 | [0.740, 0.812] | $0.00128 | 0.88s | 0.68s | 1.81s |

| Question type | `oracle` |
|---|---|
| inference (official) | 0.970 |
| comparison (official) | 0.725 |
| temporal (official) | 0.643 |
| null (official) | 0.621 |
| inference (strict) | 0.952 |
| comparison (strict) | 0.766 |
| temporal (strict) | 0.617 |
| null (strict) | 0.621 |

| System | Gold articles found | All gold articles found | Gold sentences found | All gold sentences found | Retrieval time | Input tokens / q | Output tokens / q |
|---|---|---|---|---|---|---|---|
| `oracle` | 1.000 | 1.000 | 1.000 | 1.000 | 0 ms | 503 | 28 |

| Versus `oracle` | Metric | Questions | Better | Worse | Tied | Accuracy difference | 95% CI |
|---|---|---|---|---|---|---|---|
