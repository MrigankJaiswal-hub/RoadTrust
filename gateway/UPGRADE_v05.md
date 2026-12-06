# RoadTrust Mission Control 0.5

Light-first Bento console built with Next.js 15, React 19, Tailwind CSS 4 and Lucide icons. Optional dark theme, browser-local preference. Static export is included in ui/out: the UNO Q needs only the existing Python runtime, not Node or npm.

## New in 0.5
- Current-session operational summary with input quality and active-rule count.
- Evidence scope filters and explicit active/historical condition labels.
- Hover inspection of chart samples with stale readings clearly identified.
- More readable metadata, compact cards and descriptive alert names.

## Changes
- Distinct CAN acquisition, API connection, detector state, delivery and security indicators.
- Five signal cards with units, freshness and last-known values.
- Responsive SVG speed chart with 30/60 second windows and clickable event markers.
- Evidence search, family/delivery/session filters, filtered JSON and individual evidence exports.
- Physical source labels, input reliability, onset-to-alert interval and raw frame evidence.
- Structured CAN and persistence diagnostics; session detector counters and delivery audit.
- Existing reserved-seed synthetic evaluation connected to the interface, including CSV/JSON exports.
- Generated/replay controls with physical acquisition safeguards. Advanced original console retained at /legacy.
- Upload changes show confirmation only after API success; failures show an error.
- CAN last-frame age computed on the gateway with its monotonic clock. Reception becomes stale after 350 ms without a frame.

## Install alongside the working version
Keep the existing roadtrust-can directory and roadtrust-can-data. Stop the laptop sender during installation. On the laptop, after downloading/extracting this zip:

    scp -r ~/Downloads/roadtrust-can-v05 arduino@10.147.70.253:/home/arduino/
    ssh arduino@10.147.70.253

On the board:

    test -f /home/arduino/roadtrust-can-v05/ui/out/index.html
    sudo mkdir -p /etc/systemd/system/roadtrust.service.d
    sudo tee /etc/systemd/system/roadtrust.service.d/ui-v05.conf >/dev/null <<'UNIT'
    [Service]
    WorkingDirectory=/home/arduino/roadtrust-can-v05
    ExecStart=
    ExecStart=/usr/bin/python3 -u /home/arduino/roadtrust-can-v05/app.py --can-device /dev/ttyUSB0 --port 8101 --receiver-port 8767 --data-dir /home/arduino/roadtrust-can-data
    UNIT
    sudo systemctl daemon-reload
    sudo systemctl restart roadtrust
    systemctl is-active roadtrust
    sudo journalctl -u roadtrust --no-pager -n 20

Use the same laptop tunnel and URL:

    ssh -N -o ExitOnForwardFailure=yes -o ServerAliveInterval=15 -L 8101:127.0.0.1:8101 arduino@10.147.70.253

Open http://127.0.0.1:8101 and hard-refresh. No manual app.py launch is needed. Preserves the existing SQLite data directory. The included code never sends CAN control frames.

## Roll back
On the board:

    sudo rm /etc/systemd/system/roadtrust.service.d/ui-v05.conf
    sudo systemctl daemon-reload
    sudo systemctl restart roadtrust

This removes only the version-specific override. If the earlier ui-v04.conf override is present, the service returns to v0.4. Otherwise it returns to the original service command. Source/data remain in place.

## Develop
From ui: npm ci; npm run build. Build on the laptop, then copy the static export with the project. No external fonts, chart services or CDNs are required at runtime. Run python3 -m unittest -q in the project root.

## Boundaries
No new remote telemetry endpoint, actual Wi-Fi outage feature, vehicle validation, CPU monitor or incident-correlation engine is claimed. The receiver remains local. TLS support is inherited but not enabled by this UI upgrade. The UI clearly reports HTTP versus mutual TLS. Existing source-specific safeguards and control-origin checks remain intact. API polls once per second; signal ages are gateway measurements at snapshot time, not network latency.
