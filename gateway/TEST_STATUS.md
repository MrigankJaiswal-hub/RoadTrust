# Verification — RoadTrust v0.2

Verified in this build environment on 23 October 2026.

## Passed

- **28 Python tests**, including actual local HTTP servers and mutual TLS.
- Detector behaviour: normal input, persistent mismatch evidence, high-rate
  messages, missing frames during silence, stale-input uncertainty and hysteresis.
- Label validation: profile mismatch, invalid payloads, non-finite/out-of-order
  timestamps and overlapping same-rule labels are rejected.
- Metrics: one-to-one same-rule matching, duplicate/wrong-time false positives,
  unmatched-label false negatives, boundary handling, undefined ratios and
  normal-exposure false-alert denominators.
- Identical frame consumption across A/B/C/D; fresh state per evaluation.
- The stationary 3 km/h mismatch distinguishes B from state-conditioned C/D.
- The combined stale+mismatch case explicitly records D's missed inconsistency.
- Replay pause/step rules, final fractional-frame consumption and no EOF tail.
- API trace loading/upload, independent evaluation, persistent results,
  CSV/JSON exports and full saved evidence retrieval.
- Persistent pending IDs, queue-capacity loss accounting, outage/recovery,
  receiver deduplication and conflicting ID rejection.
- Real TLS success, rejection without a client certificate, and rejection of
  an untrusted server certificate. No TLS tests were skipped.
- JavaScript syntax check; unique HTML IDs and resolved literal JS ID references.
- Full 24-journey CLI suite; measured JSON/CSV included in `reference_results`.

## Measured synthetic speed-consistency result

| Variant | TP | FP | FN | Precision | Recall |
|---|---:|---:|---:|---:|---:|
| A | 0 | 0 | 9 | N/A | 0% |
| B | 6 | 2 | 3 | 75% | 66.7% |
| C | 9 | 2 | 0 | 81.8% | 100% |
| D | 6 | 0 | 3 | 100% | 66.7% |

These values concern the named fictional profile, labels and synthetic suite
only. All four have zero consistency false alerts during normal exposure
(1,287 seconds across the suite), so a percentage reduction against that
baseline is undefined. The two unmatched B/C alerts occur within other labelled
abnormal intervals; they reduce precision but not FP/normal hour.

## Not verified

- Browser visual/interaction QA: no Chromium executable was available in this
  environment. Responsive CSS and static checks are included; inspect desktop
  and phone layouts in your browser before presenting. No screenshot validation
  is claimed.
- Physical CAN acquisition, actual acquisition loss, Uno Q execution/resources,
  power-loss durability, real wireless outages, vehicle profiles and field results.
- Independent generalisation: development and reserved seeds are synthetic
  profile variations, not an external held-out vehicle dataset.
- Research novelty, attack attribution, customer benefit and production security.

## Reproduce

From the extracted project directory:

```bash
python3 -m unittest -v
python3 experiments.py --output evaluation.json
python3 app.py
```

Optional actual telemetry TLS:

```bash
python3 setup_tls.py
python3 app.py --tls-dir certs
```

Generated IDs, timestamps and host wall-time measurements vary. Episode counts
and matching results are deterministic for the same trace/configuration.
