# RoadTrust Mission Control prototype 0.7

This is the working Python gateway application with an upgraded prebuilt React dashboard. It is not the public showcase website. The UI polls this application's /api/state and uses its existing controls and evidence APIs.

## Local presentation / replay

Extract this folder, open a terminal inside it, then:

    python3 app.py --port 8102 --receiver-port 8768 --data-dir replay-data-v07

Open http://127.0.0.1:8102 . No npm install or build is needed to use the included UI.
If port 8102 or 8768 is already in use, stop the previous local replay process first or select unused ports.

Choose Replay & controls, select inconsistent / 101, and Load trace. Click Play, then Overview. The input badge says LABELLED REPLAY; all graph and alert values come from the running backend.

Use Present to expand the workspace and show larger decision information. Presentation navigation remains available. The presentation toggle changes layout only.

## Suggested demo

1. Load and play the inconsistent trace. Open Overview and compare speed signals.
2. Pause after the alert. Inspect the saved event, values, freshness and frame window.
3. In Overview pause uploads, create another scenario/trace condition and observe the queue. Resume uploads and check acknowledgements and Diagnostics delivery audit. This simulates upload interruption; it does not disconnect Wi-Fi.
4. For the hardware segment use the board dashboard with PHYSICAL CAN clearly visible. Run the existing laptop bench sender, then inspect the actual event delivered to EC2.
5. Use Experiments for the existing 24-journey evaluation. Keep detector D's false negatives and uncertainty tradeoff visible.

## Install on UNO Q while preserving your EC2 setup

Copy this extracted folder to /home/arduino/roadtrust-prototype-v07 on the board. Leave /home/arduino/roadtrust-can-data and all existing certificate folders in place.

On the UNO Q terminal (arduino@nadine), run:

    cd /home/arduino/roadtrust-prototype-v07
    python3 install_ui_v07.py

The script saves the current effective service text and creates zzzz-ui-v07.conf. It replaces the app path and working directory, while retaining your existing CAN device, receiver URL, TLS directory, ports and data directory. The service restart starts a new process/session and briefly interrupts acquisition, so install between test runs. Pending events stay in the existing persistent data directory.

On your laptop, connect the existing dashboard SSH tunnel:

    ssh -L 8101:127.0.0.1:8101 arduino@10.147.70.253

Open http://127.0.0.1:8101 and refresh. Board IP may change with the hotspot.

Rollback on UNO Q:

    sudo rm /etc/systemd/system/roadtrust.service.d/zzzz-ui-v07.conf
    sudo systemctl daemon-reload
    sudo systemctl restart roadtrust

Do not run install_gateway_v06.sh or configure_remote_v06.sh for this upgrade; those older scripts are retained for reference and use older settings.

## What changed

- RoadTrust logo, copyright footer, clearer typography and responsive panels.
- Source badge and session clock across all views.
- API-driven evidence pipeline on Overview.
- Presentation layout toggle with navigation.
- Applications tab with icons, illustrative images and buttons leading to working tools.
- Static /assets/ files use the same restricted traversal-safe serving logic as /_next/.

Detector rules, event persistence, playback semantics, TLS and receiver behavior are unchanged.
The dashboard remains a local control interface. Do not expose it directly as an unauthenticated public app.

## Rebuild and test

    python3 -m unittest discover -v
    cd ui
    npm ci
    npm run build

All frontend source and prebuilt ui/out assets are included. Private keys, runtime databases and installed dependencies are excluded. See RUNBOOK_v06.md for the original backend/hardware workflow.
