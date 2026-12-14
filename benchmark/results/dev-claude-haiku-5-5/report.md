Split `dev`: 511 questions (inference 167, comparison 171, null 58, temporal 115). Model `claude-haiku-5-5`, effort `low`.

| System | N | Accuracy (official) | 95% CI | Accuracy (strict) | 95% CI | Cost / question | Latency mean | p50 | p95 |
|---|---|---|---|---|---|---|---|---|---|
| `graph` | 511 | **0.816** | [0.783, 0.849] | 0.804 | [0.769, 0.840] | $0.00071 | 1.22s | 0.93s | 2.58s |
| `graph-resolve` | 511 | **0.830** | [0.796, 0.863] | 0.822 | [0.787, 0.855] | $0.00104 | 2.99s | 2.63s | 6.07s |
| `graph-resolve-nonotes` | 511 | **0.822** | [0.789, 0.857] | 0.814 | [0.781, 0.849] | $0.00101 | 2.98s | 2.71s | 6.13s |
| `graph-nonotes` | 511 | **0.804** | [0.769, 0.840] | 0.798 | [0.761, 0.836] | $0.00069 | 1.26s | 1.12s | 2.50s |

| Question type | `graph` | `graph-resolve` | `graph-resolve-nonotes` | `graph-nonotes` |
|---|---|---|---|---|
| inference (official) | 0.976 | 0.994 | 0.994 | 0.988 |
| comparison (official) | 0.661 | 0.678 | 0.673 | 0.643 |
| temporal (official) | 0.730 | 0.739 | 0.713 | 0.696 |
| null (official) | 0.983 | 0.983 | 0.983 | 0.966 |
| inference (strict) | 0.964 | 0.982 | 0.982 | 0.976 |
| comparison (strict) | 0.661 | 0.678 | 0.667 | 0.643 |
| temporal (strict) | 0.696 | 0.722 | 0.704 | 0.687 |
| null (strict) | 0.983 | 0.983 | 0.983 | 0.966 |

| System | Gold articles found | All gold articles found | Gold sentences found | All gold sentences found | Retrieval time | Input tokens / q | Output tokens / q |
|---|---|---|---|---|---|---|---|
| `graph` | 0.811 | 0.572 | 0.714 | 0.435 | 111 ms | 6471 | 123 |
| `graph-resolve` | 0.845 | 0.611 | 0.747 | 0.468 | 1827 ms | 8285 | 414 |
| `graph-resolve-nonotes` | 0.843 | 0.607 | 0.748 | 0.466 | 1819 ms | 7985 | 416 |
| `graph-nonotes` | 0.811 | 0.572 | 0.714 | 0.435 | 69 ms | 6191 | 138 |

| Versus `graph` | Metric | Questions | Better | Worse | Tied | Accuracy difference | 95% CI |
|---|---|---|---|---|---|---|---|
| `graph-resolve` | official | 511 | 24 | 17 | 470 | +0.014 | [-0.012, +0.039] |
| `graph-resolve` | strict | 511 | 24 | 15 | 472 | +0.018 | [-0.006, +0.043] |
| `graph-resolve-nonotes` | official | 511 | 28 | 25 | 458 | +0.006 | [-0.022, +0.035] |
| `graph-resolve-nonotes` | strict | 511 | 30 | 25 | 456 | +0.010 | [-0.018, +0.039] |
| `graph-nonotes` | official | 511 | 20 | 26 | 465 | -0.012 | [-0.037, +0.016] |
| `graph-nonotes` | strict | 511 | 21 | 24 | 466 | -0.006 | [-0.031, +0.022] |
