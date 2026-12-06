# RoadTrust Mission Control 0.6

Start with **RUNBOOK_v06.md** for installation, separate-machine mutual TLS, physical acceptance, outage/restart receipt checks and the final demonstration. The prebuilt Next.js interface is included; UNO Q needs only Python. **validation_v06/VALIDATION.md** distinguishes completed local tests from hardware checks still to run.

---

# Physical CAN integration update

Start with **HARDWARE.md** for the UNO Q and laptop installation, signal format, demo commands and limitations. The older desktop/replay instructions below remain for reference. Physical mode now uses --can-device; standard bench CAN at 500 kbit/s only.

# RoadTrust research console v0.2

A runnable software prototype for Track 04: CAN diagnostics and secure telemetry.
The new functional addition is **labelled trace replay and fair, auditable detector evaluation**.

**No hardware is required. No physical CAN acquisition or Uno Q execution is implemented.**
The CAN profile is fictional. The decoder, detectors, persistent queue, receiver,
replay clock, evaluation runner and optional mutual-TLS telemetry are working software.

## Run

Requires Python 3.10+; no pip, npm or Docker dependencies.
Unzip, open a terminal inside `RoadTrust_Prototype_v0_2`, and run:

```bash
python3 app.py
```

Open **http://127.0.0.1:8000**. Receiver: loopback port 8766.
The default gateway-to-receiver connection is labelled **LOCAL HTTP DEMO — no
transport security**. Both servers bind to loopback.

For actual local mutual TLS (requires the `openssl` command):

```bash
python3 setup_tls.py
python3 app.py --tls-dir certs
```

Only gateway-to-receiver telemetry uses mutual TLS. The local dashboard stays
HTTP. This is development certificate provisioning, not production hardening.
Generated private keys stay on your computer; certificates expire in 30 days.
The generator refuses to overwrite keys. Use a new directory for renewal.

Alternative ports:

```bash
python3 app.py --port 8001 --receiver-port 8767
```

## A convincing six-minute demonstration

1. **Overview:** inspect generated signal values, operating state and the last
   30 trace seconds. This is live generated input, not a scored experiment.
2. **Replay & diagnostics:** load `Speed mismatch`, seed 101. Inspect the
   ground-truth rule and interval. Playback starts paused. Step, play, pause,
   and change speed; speed changes wall-clock pacing, not detector thresholds.
3. Play past the labelled interval. In **Event explorer**, inspect the speed
   consistency event. It contains saved values, input ages, state, rule,
   trace hash, session ID and the bounded pre-alert CAN-frame window.
4. Load `Stale input + mismatch`. During staleness, D becomes uncertain and
   reports quality/missing-message evidence. Its consistency check is suspended.
   **Do not describe the quality alert as detection of the speed mismatch.**
5. In **Experiments**, run the 24 reserved-seed journeys. Compare the same
   alert family across A/B/C/D. Audit a journey to inspect unmatched labels.
   Export JSON and CSV; thresholds, implementation hashes and trace hashes
   are recorded alongside the scores.
6. Return to generated mode. Pause uploads, inject an abnormal condition and
   wait for a pending event. Resume uploads and inspect its acknowledgement.
   Detection continues while delivery is paused. This does not disable Wi-Fi.

Loading/resetting an input resets detectors, history and session counts. It does
not delete the persistent gateway queue or receiver history. Only D events enter
that queue. Evaluation runs use separate fresh detectors and do not alter the
live session, queue or receiver.

## Four dashboard views

- **Overview:** actual signal history, input age, operating state, detector
  activity and a compact recent-event table. Stale signals create chart gaps.
- **Event explorer:** rule/state/ID search, family and acknowledgement filters,
  evidence drawer and retained-event JSONL export. Raw JSON is collapsed.
- **Experiments:** event-level precision, recall, TP/FP/FN, false alerts per
  normal hour, onset delay, uncertain fraction and journey matching audits.
- **Replay & diagnostics:** labelled input loading/upload, pacing controls,
  ground truth, queue capacity/loss counters and delivery actions.

Layout uses sharp edges, responsive grids, bounded tables and a side drawer.
Canvas markers open saved events; events are also accessible through table buttons.

## Fair comparison

| Variant | Behaviour |
|---|---|
| A | Timing and missing-message rules only |
| B | A plus fixed speed consistency and selected temperature diagnostic |
| C | B with state-conditioned thresholds; retain last state when unreliable |
| D | Explicit uncertainty; suspend state-dependent consistency when unreliable; add quality evidence |

C and D are internal ablations, not reproductions of published research.
All four receive identical ordered frames and clocks, fresh detector state,
and the same fixed profile constants. The evaluator does not reset a detector
at anomaly onset or provide it with labels. Families are scored separately so
quality/timing alerts cannot conceal missed consistency episodes.

The bundled suite contains eight full 60-second cases for each of three seeds:
normal, temperature, rate, mismatch, small stationary mismatch, stale, stale+mismatch, and contradictory
state inputs. Seeds vary journey phase and anomaly timing, not real sensor
noise or traffic distributions. Evaluation seeds are 101/202/303; development
seed is 11. Once inspected, these examples are no longer unseen evidence.
Independent traces are needed for stronger generalisation claims.

### Exact metrics

- **TP:** an alert onset inside an unmatched label interval `[start,end)` of
  the same rule. One event matches one episode. No post-label grace period.
- **FP:** every unmatched alert, including duplicate alerts and wrong-rule
  alerts during another labelled episode.
- **FN:** every unmatched label, including episodes a variant cannot detect.
- **Precision:** TP/(TP+FP). **Recall:** TP/(TP+FN). Undefined values show N/A.
- **FP/normal hour:** unmatched alerts outside the union of *all* labelled
  intervals, divided by that normal exposure in hours. Wrong-rule alerts inside
  an abnormal interval still reduce precision, even though excluded from this rate.
- **Onset delay:** matched alert time minus label onset, including persistence
  and clock quantisation. p95 uses the nearest-rank method.
- **Uncertain fraction:** fraction of sampled detector clock ticks marked
  uncertain; it is not confidence or attack-detection accuracy.
- **Host step p95:** wall time around each detector call on this computer.
  Aggregate export reports the maximum per-journey p95, not a pooled p95.
  No Uno Q resource or latency claim follows from it.

Totals are micro-aggregated. There is no true-negative count or overall accuracy.
The short normal exposure makes FP/hour estimates unstable. The dashboard gives
no percentage-reduction claim when the normal-exposure baseline is zero.

### Observed reference result, not a success claim

The included `reference_results` were measured on the bundled synthetic suite.
For speed consistency, B detects 6/9 episodes with 2 unmatched alerts; C detects 9/9 with 2
unmatched alerts; D detects 6/9 with no unmatched alerts. D therefore has
66.7% recall in this family. The stationary case tests the lower state-conditioned
threshold separately from the uncertainty fallback. The
combined stale+mismatch cases reveal the cost of suppressing uncertain checks.
All variants have zero unmatched consistency alerts during normal exposure.
This is a reproducible tradeoff, not proof that D is better or vehicle-ready.
See `TEST_STATUS.md` for verification limits.

## Command-line evaluation

```bash
python3 experiments.py --output evaluation.json
python3 experiments.py --example labelled_trace.json
python3 experiments.py --trace labelled_trace.json --output selected_results.json
python3 -m unittest -v
```

JSON results and a companion CSV are written. The experiment ID fingerprints
ordered trace hashes and actual detector/evaluator source hashes; run date and
host timing are naturally variable. Exact source changes alter experiment identity.
Dashboard results persist to `data/last_experiment.json` and reload on restart.

## Labelled trace format

Download an example from the dashboard or use `examples/labelled_speed_mismatch.json`.
The format is a JSON object, not the older unlabelled JSONL replay format:

```json
{
  "schema_version": 1,
  "profile": "roadtrust-bench-v0.1",
  "trace_id": "my-bench-run",
  "source": "generated",
  "split": "evaluation",
  "duration_s": 2,
  "frames": [{"timestamp": 0, "arbitration_id": 256, "data_hex": "0000"}],
  "labels": [],
  "notes": "Minimal schema illustration, not a normal complete-signal journey"
}
```

`labels: []` declares no abnormal episodes; it does not infer normality.
Rules include `speed_inconsistency`, `high_temperature`,
`state_inputs_unreliable`, and `missing_`/`rate_` plus the profile signal name.
Each label has `rule`, `start`, `end` in relative seconds. Use full journeys,
independent labels, valid preconditions and enough time for rule persistence.

Validation enforces known profile/IDs/payload lengths, finite ordered timestamps,
1–1800 seconds, 1–50,000 frames, up to 1,000 labels and no overlapping intervals
of the same rule. HTTP requests are capped at 12 MB. Source may be `generated`
or `captured`; origin and split are uploader assertions, not verified provenance.
Do not upload arbitrary vehicle recordings without a validated mapping to this
profile. No physical capture adapter is included.

Replay uses 100 ms checks through declared silent intervals and a final partial
clock step just before the declared end. It consumes final fractional frames
without inventing an after-EOF tail. Input freshness uses trace time; pausing
freezes that clock. Evidence windows contain up to 150 pre-alert frames, not
post-alert data. More than one anomaly per journey is supported by labels.

## Fictional signal profile

| CAN ID | Signal | Binary encoding | Scale |
|---|---|---|---|
| 0x100 | speed_kmh | unsigned 16-bit little endian | 0.01 |
| 0x101 | wheel_kmh | unsigned 16-bit little endian | 0.01 |
| 0x102 | accel_mps2 | signed 16-bit little endian | 0.01 |
| 0x103 | brake | unsigned byte | 1 |
| 0x104 | temperature_c | signed 16-bit little endian | 0.01 |

Nominal period: 100 ms. Constants: input freshness 350 ms, excessive rate below
50 ms inter-arrival, state persistence 300 ms, rule persistence 400 ms, fixed
mismatch above 5 km/h, stationary mismatch above 2 km/h, temperature above 105 C.
State hysteresis uses 0.5/1.0 km/h stationary enter/exit thresholds.
Brake-on and positive acceleration above 0.5 m/s² are treated as contradictory
only under this fictional profile. These relationships require validation for
any actual vehicle. An inconsistency alert does not identify an attack or cause.

## Telemetry and persistence

SQLite queues stable event IDs before delivery. The receiver commits before
acknowledging; retries deduplicate on ID and reject conflicting content. Retries
use bounded backoff. Missing/invalid client certificates and untrusted server
certificates are rejected when mutual TLS is enabled. TLS authenticates endpoints
and protects transport; it does not make received CAN data trustworthy.

Pending capacity is 1,000 events or 8 MB of JSON payload. New events are refused
at capacity and a persistent discarded counter increases. Acknowledged gateway
history retains 200 events. This is not a hard physical disk quota. The demo
receiver retains all accepted events and needs a production retention policy.
The explorer lists the latest 100 retained records; export includes all retained
records. To demonstrate restart recovery, leave an event pending, stop with
Ctrl+C and restart using the same data directory. Uploads start enabled.

## Before the hardware MVP

Confirm board access and actual OS/firmware. Verify native MCU CAN with an
appropriate external transceiver or a compatible USB-CAN route. Neither is
implemented or proven here. Add a receive-only adapter, validate termination,
voltage domains and timestamps on an isolated bench, and measure acquisition
loss against known transmitted counts. Validate signal definitions separately.

Then measure board resources and outage recovery on hardware, collect independent
labelled traces, qualify persistence under power loss, and arrange supervised
operator validation. No vehicle control frames are transmitted by this package.
No 5G/V2X functionality, attack attribution, field effectiveness, pilot or research
novelty is claimed.

## Package

`app.py`, `session.py`: local runtime, APIs, replay and delivery.
`core.py`: binary profile, detectors and persistent stores.
`experiments.py`: trace validation, generation, evaluation and CLI.
`dashboard.html`, `styles.css`, `console.js`: responsive research console.
`setup_tls.py`: local development certificates.
`test_roadtrust.py`, `test_experiments.py`: behaviour and integration tests.
`examples/`, `reference_results/`: reproducible sample inputs and measured output.

Private keys, active databases and caches are excluded from the distribution.
