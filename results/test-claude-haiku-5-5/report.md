Split `test`: 2045 questions (inference 649, comparison 685, null 243, temporal 468). Model `claude-haiku-5-5`, effort `low`.

| System | N | Accuracy (official) | 95% CI | Accuracy (strict) | 95% CI | Cost / question | Latency mean | p50 | p95 |
|---|---|---|---|---|---|---|---|---|---|
| `vector-k18` | 2045 | **0.695** | [0.676, 0.715] | 0.692 | [0.672, 0.712] | $0.00090 | 1.30s | 1.16s | 2.62s |

| Question type | `vector-k18` |
|---|---|
| inference (official) | 0.951 |
| comparison (official) | 0.488 |
| temporal (official) | 0.502 |
| null (official) | 0.971 |
| inference (strict) | 0.951 |
| comparison (strict) | 0.477 |
| temporal (strict) | 0.502 |
| null (strict) | 0.971 |

| System | Gold articles found | All gold articles found | Gold sentences found | All gold sentences found | Retrieval time | Input tokens / q | Output tokens / q |
|---|---|---|---|---|---|---|---|
| `vector-k18` | 0.681 | 0.382 | 0.528 | 0.230 | 66 ms | 8297 | 144 |
