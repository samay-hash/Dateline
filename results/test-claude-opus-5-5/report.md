Split `test`: 2045 questions (inference 649, comparison 685, null 243, temporal 468). Model `claude-opus-5-5`, effort `low`.

| System | N | Accuracy (official) | 95% CI | Accuracy (strict) | 95% CI | Cost / question | Latency mean | p50 | p95 |
|---|---|---|---|---|---|---|---|---|---|
| `vector` | 2045 | **0.721** | [0.701, 0.741] | 0.722 | [0.702, 0.741] | $0.01968 | 1.29s | 0.98s | 2.88s |

| Question type | `vector` |
|---|---|
| inference (official) | 0.971 |
| comparison (official) | 0.504 |
| temporal (official) | 0.560 |
| null (official) | 0.979 |
| inference (strict) | 0.975 |
| comparison (strict) | 0.501 |
| temporal (strict) | 0.560 |
| null (strict) | 0.979 |

| System | Gold articles found | All gold articles found | Gold sentences found | All gold sentences found | Retrieval time | Input tokens / q | Output tokens / q |
|---|---|---|---|---|---|---|---|
| `vector` | 0.585 | 0.267 | 0.413 | 0.134 | 62 ms | 4681 | 48 |

| Versus `vector` | Metric | Questions | Better | Worse | Tied | Accuracy difference | 95% CI |
|---|---|---|---|---|---|---|---|
