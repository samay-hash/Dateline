Split `dev`: 511 questions (inference 167, comparison 171, null 58, temporal 115). Model `claude-opus-5-5`, effort `low`.

| System | N | Accuracy (official) | 95% CI | Accuracy (strict) | 95% CI | Cost / question | Latency mean | p50 | p95 |
|---|---|---|---|---|---|---|---|---|---|
| `oracle` | 511 | **0.933** | [0.910, 0.953] | 0.926 | [0.900, 0.947] | $0.00283 | 1.10s | 0.84s | 2.44s |

| Question type | `oracle` |
|---|---|
| inference (official) | 1.000 |
| comparison (official) | 0.889 |
| temporal (official) | 0.896 |
| null (official) | 0.948 |
| inference (strict) | 0.982 |
| comparison (strict) | 0.889 |
| temporal (strict) | 0.887 |
| null (strict) | 0.948 |

| System | Gold articles found | All gold articles found | Gold sentences found | All gold sentences found | Retrieval time | Input tokens / q | Output tokens / q |
|---|---|---|---|---|---|---|---|
| `oracle` | 1.000 | 1.000 | 1.000 | 1.000 | 0 ms | 503 | 41 |

| Versus `oracle` | Metric | Questions | Better | Worse | Tied | Accuracy difference | 95% CI |
|---|---|---|---|---|---|---|---|
