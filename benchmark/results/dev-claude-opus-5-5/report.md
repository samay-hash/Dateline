Split `dev`: 511 questions (inference 167, comparison 171, null 58, temporal 115). Model `claude-opus-5-5`, effort `low`.

| System | N | Accuracy (official) | 95% CI | Accuracy (strict) | 95% CI | Cost / question | Latency mean | p50 | p95 |
|---|---|---|---|---|---|---|---|---|---|
| `graph` | 511 | **0.885** | [0.857, 0.912] | 0.877 | [0.847, 0.904] | $0.02675 | 1.31s | 0.96s | 2.85s |
| `graph-resolve` | 511 | **0.906** | [0.879, 0.932] | 0.894 | [0.867, 0.920] | $0.03583 | 2.95s | 2.58s | 5.87s |
| `graph-resolve-24k` | 511 | **0.904** | [0.877, 0.930] | 0.896 | [0.869, 0.922] | $0.04679 | 2.83s | 2.53s | 5.32s |

| Question type | `graph` | `graph-resolve` | `graph-resolve-24k` |
|---|---|---|---|
| inference (official) | 0.988 | 1.000 | 1.000 |
| comparison (official) | 0.789 | 0.842 | 0.830 |
| temporal (official) | 0.826 | 0.826 | 0.835 |
| null (official) | 0.983 | 0.983 | 0.983 |
| inference (strict) | 0.970 | 0.970 | 0.982 |
| comparison (strict) | 0.789 | 0.842 | 0.830 |
| temporal (strict) | 0.817 | 0.817 | 0.826 |
| null (strict) | 0.983 | 0.983 | 0.983 |

| System | Gold articles found | All gold articles found | Gold sentences found | All gold sentences found | Retrieval time | Input tokens / q | Output tokens / q |
|---|---|---|---|---|---|---|---|
| `graph` | 0.811 | 0.572 | 0.714 | 0.435 | 100 ms | 6471 | 43 |
| `graph-resolve` | 0.852 | 0.629 | 0.753 | 0.477 | 1725 ms | 8292 | 133 |
| `graph-resolve-24k` | 0.859 | 0.640 | 0.808 | 0.547 | 1690 ms | 11039 | 132 |

| Versus `graph` | Metric | Questions | Better | Worse | Tied | Accuracy difference | 95% CI |
|---|---|---|---|---|---|---|---|
| `graph-resolve` | official | 511 | 16 | 5 | 490 | +0.022 | [+0.004, +0.039] |
| `graph-resolve` | strict | 511 | 16 | 7 | 488 | +0.018 | [+0.000, +0.035] |
| `graph-resolve-24k` | official | 511 | 19 | 9 | 483 | +0.020 | [+0.000, +0.039] |
| `graph-resolve-24k` | strict | 511 | 19 | 9 | 483 | +0.020 | [+0.000, +0.039] |
