# Measured synthetic campaign

Synthetic/profile-specific software evaluation. No physical CAN or field performance claim.

Implementation SHA-256: 8b09399d95a5540ea8a2269b615151f14051093011ea80ec5c71fb7ec63b1715

| Variant | TP | FP | FN | Precision | Recall |
|---|---:|---:|---:|---:|---:|
| A | 0 | 0 | 9 | None | 0.0 |
| B | 6 | 2 | 3 | 0.75 | 0.6666666666666666 |
| C | 9 | 2 | 0 | 0.8181818181818182 | 1.0 |
| D | 6 | 0 | 3 | 1.0 | 0.6666666666666666 |

D missed-label detail is in missed-labels.json. No thresholds were adjusted to these campaign results.
Replay/software timing is distinct from physical bus or network latency.
