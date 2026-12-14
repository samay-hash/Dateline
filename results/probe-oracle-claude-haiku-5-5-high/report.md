Split `dev`: 511 questions (inference 167, comparison 171, null 58, temporal 115). Model `claude-haiku-5-5`, effort `high`.

| System | N | Accuracy (official) | 95% CI | Accuracy (strict) | 95% CI | Cost / question | Latency mean | p50 | p95 |
|---|---|---|---|---|---|---|---|---|---|
| `oracle` | 511 | **0.845** | [0.812, 0.877] | 0.832 | [0.798, 0.863] | $0.00015 | 1.49s | 1.24s | 3.32s |

| Question type | `oracle` |
|---|---|
| inference (official) | 0.994 |
| comparison (official) | 0.807 |
| temporal (official) | 0.670 |
| null (official) | 0.879 |
| inference (strict) | 0.982 |
| comparison (strict) | 0.795 |
| temporal (strict) | 0.643 |
| null (strict) | 0.879 |

| System | Gold articles found | All gold articles found | Gold sentences found | All gold sentences found | Retrieval time | Input tokens / q | Output tokens / q |
|---|---|---|---|---|---|---|---|
| `oracle` | 1.000 | 1.000 | 1.000 | 1.000 | 0 ms | 503 | 208 |

| Versus `oracle` | Metric | Questions | Better | Worse | Tied | Accuracy difference | 95% CI |
|---|---|---|---|---|---|---|---|
