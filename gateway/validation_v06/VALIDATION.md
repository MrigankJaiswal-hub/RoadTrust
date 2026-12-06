# RoadTrust 0.6 — validation status

## Completed on the development host
- Production Next.js static build passed; prebuilt ui/out included.
- 35 Python regression tests passed, including event recurrence isolation, plaintext remote rejection and non-mutating evaluation labels.
- Headless Chromium passed: replay case/seed load, JSON upload, play/pause/100 ms step/speed, labels/progress, selected-trace evaluation, descriptive evidence search, exact active-event label, investigation drawer, resource diagnostics, missed-label audit, theme and mobile overflow. No JavaScript errors observed.
- Telemetry verification launched separate receiver and gateway processes with temporary certificates. It tested authorised access, missing and foreign client-certificate rejection, server-hostname mismatch rejection, deployment admission probe, TCP endpoint outage, pending-event survival across gateway termination/restart, authenticated receipts and body digests, recovery, retry deduplication and event-ID content-conflict rejection. See telemetry-local.json for measured IDs/results. The stored record count for the retried test event was one; a duplicate attempt was counted.
- Detector implementation was frozen by hash before the 24-journey campaign on seeds 404/505/606. Full results, host resource measurements, CSV and missed-label details are in campaign/.

## Measured consistency tradeoff
| Variant | TP | FP | FN | Precision | Recall |
|---|---:|---:|---:|---:|---:|
| B | 6 | 2 | 3 | 75% | 66.7% |
| C | 9 | 2 | 0 | 81.8% | 100% |
| D | 6 | 0 | 3 | 100% | 66.7% |

D misses the three stale_inconsistent intervals, each with 96.25% sampled uncertainty overlap. Input-quality/timing events continue. This is an explicit diagnostic tradeoff, not evidence of universally superior detection. No detection thresholds were changed to fit these campaign seeds. All variants have zero consistency false alerts in globally unlabelled normal windows; the 20% normal-hour reduction target remains unestablished with this zero baseline.

## Not performed here
- Deployment of v0.6 to the user's UNO Q or laptop.
- Cross-machine Wi-Fi mutual TLS and certificate probes.
- Physical CAN v0.6 frame-count/resource acceptance at tested loads.
- Real Wi-Fi interruption with continuing capture, pending delivery and recovery.
- Power-loss testing, real-vehicle validation, hardware-bus timestamps, pilot or operator usability validation.

The scripts/runbook make these remaining checks repeatable; they are not pre-populated as passed. CPU/RSS in the synthetic campaign describe this development host. Hardware acceptance output is generated only when the user runs bench_acceptance.py on the actual bench. Aggregate frame-count equality does not prove per-frame identity.
