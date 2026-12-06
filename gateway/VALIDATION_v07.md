# Prototype v0.7 validation — 29 November 2026

- Next.js production build and static export passed after the final theme fix.
- All 35 existing backend tests passed.
- Extended static asset test passed: PNG serves, missing asset returns 404, traversal outside ui/out returns 404.
- Browser checked against the running Python backend through a local preview.
- Load inconsistent / seed 101, step and play passed; source badge updates to labelled replay.
- Actual backend event observed at 14.4 s: 61 versus 36 km/h, 0.4 s persistence, 150 saved frames.
- Upload pause: event queued, pending 1. Resume: pending 0 and event acknowledged.
- Presentation navigation, applications imagery/icons, copyright footer and corrected dark theme visually checked.
- Full physical CAN and EC2 hardware path was not rerun in this environment. Existing receiver certificates and board runtime are not bundled or modified here.
- install_ui_v07.py syntax checked; installation must be performed on the UNO Q between runs.

Detector and delivery algorithms are the same as v0.6. The app.py change only extends the existing guarded static-serving branch to /assets/.
