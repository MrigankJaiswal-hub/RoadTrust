# Validation — RoadTrust prototype 0.8

29 November 2026

## Passed

- Python unit/integration suite: 48 tests, including all 35 pre-existing tests.
- Coverage tests: independent temperature eligibility, stale wheel-speed gating, contradictory inputs, sampled-duration accounting, reset and no backwards clock.
- Assistant tests: Hindi/English evidence references and numeric facts, unsupported control requests have no operational effect, missing-event handling, input bounds, origin guard and session scope.
- Cloud adapter: mocked valid structured selection, invented fact references rejected, no raw frame payload/key in model prompt, store:false and strict schema, sanitized errors and explicit local fallback. No live cloud inference.
- Receipt comparison: missing receipt, matching bodies, deliberately altered receiver body (mismatch), unknown event rejected.
- Node tests: speech feature detection, short utterance transcription callback, no automatic submission, cancellation/late result suppression, permission-denied path, read-aloud unavailable/voice-missing cases. Translation preserves canonical select values and raw JSON.
- Production Next.js build and static export passed.
- Browser against running Python backend: generated temperature event explained in English and Hindi; event IDs/values/ages and 150-frame count cited; actual receiver hash matched gateway body.
- Browser stale-input scenario: state and speed consistency unavailable with reason/duration; temperature and timing remain eligible. Recovery retains cumulative unavailable duration.
- Browser report download completed.

## Limits

- No configured API key: actual cloud model access, latency, billing and semantic selection quality are not validated. Local mode is explicitly deterministic and is not presented as generative AI.
- No physical microphone/audio verification: real speech transcription and Hindi/English voice quality must be checked on the presentation laptop. Browser/API support and speech-service connectivity vary.
- Physical CAN and the live EC2/mTLS path have not been rerun on this build in this workspace. Previous hardware results do not replace a new release check on the UNO Q.
- Board installer syntax checked, not executed on the user's device. Pending-data path/certificate options are preserved by its generated service command.
- Coverage is sampled eligibility in the current process/session, not detector accuracy or proof of vehicle safety. Detector rules and evaluation false-negative labels are unchanged.
- Receipt digest match establishes body equality at the checked receiver; it is not a digital signature or proof of trustworthy CAN data.
