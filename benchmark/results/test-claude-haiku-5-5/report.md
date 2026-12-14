Split `test`: 2045 questions (inference 649, comparison 685, null 243, temporal 468). Model `claude-haiku-5-5`, effort `low`.

| System | N | Accuracy (official) | 95% CI | Accuracy (strict) | 95% CI | Cost / question | Latency mean | p50 | p95 |
|---|---|---|---|---|---|---|---|---|---|
| `vector` | 2045 | **0.656** | [0.636, 0.677] | 0.653 | [0.633, 0.673] | $0.00054 | 1.31s | 1.16s | 2.57s |
| `graph-resolve` | 2045 | **0.821** | [0.804, 0.837] | 0.818 | [0.801, 0.834] | $0.00102 | 2.99s | 2.66s | 6.11s |

| Question type | `vector` | `graph-resolve` |
|---|---|---|
| inference (official) | 0.948 | 0.971 |
| comparison (official) | 0.422 | 0.698 |
| temporal (official) | 0.427 | 0.705 |
| null (official) | 0.975 | 0.992 |
| inference (strict) | 0.945 | 0.972 |
| comparison (strict) | 0.419 | 0.691 |
| temporal (strict) | 0.423 | 0.699 |
| null (strict) | 0.975 | 0.992 |

| System | Gold articles found | All gold articles found | Gold sentences found | All gold sentences found | Retrieval time | Input tokens / q | Output tokens / q |
|---|---|---|---|---|---|---|---|
| `vector` | 0.585 | 0.267 | 0.413 | 0.134 | 58 ms | 4681 | 136 |
| `graph-resolve` | 0.828 | 0.587 | 0.734 | 0.448 | 1820 ms | 8131 | 409 |

| Versus `vector` | Metric | Questions | Better | Worse | Tied | Accuracy difference | 95% CI |
|---|---|---|---|---|---|---|---|
| `graph-resolve` | official | 2045 | 401 | 63 | 1581 | +0.165 | [+0.146, +0.184] |
| `graph-resolve` | strict | 2045 | 404 | 67 | 1574 | +0.165 | [+0.147, +0.184] |
