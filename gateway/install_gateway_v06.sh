#!/usr/bin/env bash
set -euo pipefail
# Run on UNO Q as arduino, after copying the extracted project.
project_dir="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
if [[ "$(id -un)" != arduino ]]; then
  echo 'Run this on UNO Q as arduino, not on the laptop or with sudo bash.' >&2
  exit 1
fi
test -f "$project_dir/ui/out/index.html"
test -e /dev/ttyUSB0
sudo mkdir -p /etc/systemd/system/roadtrust.service.d
sudo tee /etc/systemd/system/roadtrust.service.d/ui-v06.conf >/dev/null <<EOF
[Service]
WorkingDirectory=$project_dir
ExecStart=
ExecStart=/usr/bin/python3 -u $project_dir/app.py --can-device /dev/ttyUSB0 --port 8101 --receiver-port 8767 --data-dir /home/arduino/roadtrust-can-data
EOF
sudo systemctl daemon-reload
sudo systemctl restart roadtrust
for attempt in {1..30}; do
  if curl -fsS --max-time 2 http://127.0.0.1:8101/ >/dev/null; then
    systemctl show roadtrust -p MainPID -p NRestarts -p ExecStart --no-pager
    echo 'Gateway ready. Refresh the laptop dashboard; look for CONSOLE 0.6.'
    exit 0
  fi
  sleep 1
done
sudo journalctl -u roadtrust --no-pager -n 30
exit 1
