Split `test`: 600 questions (inference 181, comparison 207, null 79, temporal 133). Model `claude-haiku-5-5`, effort `low`.

| System | N | Accuracy (official) | 95% CI | Accuracy (strict) | 95% CI | Cost / question | Latency mean | p50 | p95 |
|---|---|---|---|---|---|---|---|---|---|
| `graph` | 600 | **0.788** | [0.755, 0.820] | 0.790 | [0.757, 0.823] | $0.00071 | 1.39s | 1.25s | 2.83s |
| `graph-nonet` | 600 | **0.763** | [0.728, 0.797] | 0.758 | [0.723, 0.792] | $0.00044 | 1.23s | 1.04s | 2.57s |
| `graph-nopublishers` | 600 | **0.662** | [0.623, 0.700] | 0.660 | [0.622, 0.698] | $0.00068 | 1.21s | 1.04s | 2.51s |
| `graph-textonly` | 600 | **0.653** | [0.613, 0.692] | 0.652 | [0.613, 0.690] | $0.00066 | 1.15s | 1.01s | 2.34s |
| `graph-nodays` | 600 | **0.785** | [0.753, 0.818] | 0.785 | [0.753, 0.818] | $0.00071 | 1.27s | 1.10s | 2.74s |
| `graph-noentities` | 600 | **0.788** | [0.755, 0.820] | 0.785 | [0.752, 0.817] | $0.00071 | 1.27s | 1.07s | 2.80s |
| `graph-noproximity` | 600 | **0.782** | [0.747, 0.817] | 0.780 | [0.745, 0.813] | $0.00071 | 1.32s | 1.16s | 2.85s |
| `graph-nonotes` | 600 | **0.810** | [0.777, 0.838] | 0.812 | [0.778, 0.840] | $0.00069 | 1.26s | 1.14s | 2.56s |

| Question type | `graph` | `graph-nonet` | `graph-nopublishers` | `graph-textonly` | `graph-nodays` | `graph-noentities` | `graph-noproximity` | `graph-nonotes` |
|---|---|---|---|---|---|---|---|---|
| inference (official) | 0.972 | 0.967 | 0.945 | 0.945 | 0.978 | 0.972 | 0.950 | 0.983 |
| comparison (official) | 0.657 | 0.614 | 0.469 | 0.425 | 0.686 | 0.647 | 0.643 | 0.705 |
| temporal (official) | 0.632 | 0.586 | 0.398 | 0.421 | 0.564 | 0.639 | 0.654 | 0.647 |
| null (official) | 0.975 | 0.987 | 0.962 | 0.975 | 0.975 | 0.987 | 0.975 | 0.962 |
| inference (strict) | 0.978 | 0.967 | 0.945 | 0.950 | 0.983 | 0.972 | 0.956 | 0.989 |
| comparison (strict) | 0.657 | 0.614 | 0.469 | 0.420 | 0.681 | 0.643 | 0.638 | 0.705 |
| temporal (strict) | 0.632 | 0.564 | 0.391 | 0.414 | 0.564 | 0.632 | 0.647 | 0.647 |
| null (strict) | 0.975 | 0.987 | 0.962 | 0.975 | 0.975 | 0.987 | 0.975 | 0.962 |

| System | Gold articles found | All gold articles found | Gold sentences found | All gold sentences found | Retrieval time | Input tokens / q | Output tokens / q |
|---|---|---|---|---|---|---|---|
| `graph` | 0.795 | 0.547 | 0.692 | 0.401 | 162 ms | 6417 | 131 |
| `graph-nonet` | 0.768 | 0.503 | 0.642 | 0.332 | 107 ms | 3827 | 123 |
| `graph-nopublishers` | 0.609 | 0.299 | 0.517 | 0.203 | 93 ms | 6128 | 125 |
| `graph-textonly` | 0.606 | 0.296 | 0.512 | 0.196 | 6 ms | 5893 | 133 |
| `graph-nodays` | 0.783 | 0.536 | 0.671 | 0.384 | 107 ms | 6461 | 136 |
| `graph-noentities` | 0.785 | 0.534 | 0.680 | 0.388 | 79 ms | 6411 | 141 |
| `graph-noproximity` | 0.771 | 0.505 | 0.671 | 0.378 | 112 ms | 6418 | 140 |
| `graph-nonotes` | 0.795 | 0.547 | 0.692 | 0.401 | 69 ms | 6151 | 142 |

| Versus `graph` | Metric | Questions | Better | Worse | Tied | Accuracy difference | 95% CI |
|---|---|---|---|---|---|---|---|
| `graph-nonet` | official | 600 | 21 | 36 | 543 | -0.025 | [-0.050, +0.000] |
| `graph-nonet` | strict | 600 | 20 | 39 | 541 | -0.032 | [-0.057, -0.007] |
| `graph-nopublishers` | official | 600 | 18 | 94 | 488 | -0.127 | [-0.162, -0.095] |
| `graph-nopublishers` | strict | 600 | 18 | 96 | 486 | -0.130 | [-0.165, -0.097] |
| `graph-textonly` | official | 600 | 20 | 101 | 479 | -0.135 | [-0.170, -0.100] |
| `graph-textonly` | strict | 600 | 18 | 101 | 481 | -0.138 | [-0.173, -0.103] |
| `graph-nodays` | official | 600 | 23 | 25 | 552 | -0.003 | [-0.027, +0.020] |
| `graph-nodays` | strict | 600 | 23 | 26 | 551 | -0.005 | [-0.028, +0.018] |
| `graph-noentities` | official | 600 | 18 | 18 | 564 | +0.000 | [-0.020, +0.020] |
| `graph-noentities` | strict | 600 | 18 | 21 | 561 | -0.005 | [-0.025, +0.017] |
| `graph-noproximity` | official | 600 | 14 | 18 | 568 | -0.007 | [-0.025, +0.010] |
| `graph-noproximity` | strict | 600 | 14 | 20 | 566 | -0.010 | [-0.028, +0.008] |
| `graph-nonotes` | official | 600 | 31 | 18 | 551 | +0.022 | [+0.000, +0.045] |
| `graph-nonotes` | strict | 600 | 31 | 18 | 551 | +0.022 | [+0.000, +0.045] |
