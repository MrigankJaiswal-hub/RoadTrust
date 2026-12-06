#!/usr/bin/env bash
set -euo pipefail
project_dir="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
if [[ "$(id -un)" != arduino ]]; then echo 'Run on UNO Q as arduino.' >&2; exit 1; fi
receiver_host="${1:?Usage: bash configure_remote_v06.sh RECEIVER_IP_OR_DNS}"
if [[ ! "$receiver_host" =~ ^[a-zA-Z0-9][a-zA-Z0-9.-]*$ ]]; then echo 'Use an IPv4 address or DNS name.' >&2; exit 1; fi
cert_dir=/home/arduino/roadtrust-gateway-certs
for cert in ca.crt client.crt client.key; do test -r "$cert_dir/$cert"; done
# Admission probe before changing the running service.
python3 "$project_dir/probe_receiver.py" --url "https://$receiver_host:8767/events" --tls-dir "$cert_dir" --output /home/arduino/roadtrust-tls-admission.json
sudo tee /etc/systemd/system/roadtrust.service.d/zz-remote-v06.conf >/dev/null <<EOF
[Service]
WorkingDirectory=$project_dir
ExecStart=
ExecStart=/usr/bin/python3 -u $project_dir/app.py --can-device /dev/ttyUSB0 --port 8101 --receiver-url https://$receiver_host:8767/events --tls-dir $cert_dir --data-dir /home/arduino/roadtrust-can-data
EOF
sudo systemctl daemon-reload
sudo systemctl restart roadtrust
for attempt in {1..30}; do
  if curl -fsS --max-time 2 http://127.0.0.1:8101/api/state >/dev/null; then
    systemctl show roadtrust -p MainPID -p ExecStart --no-pager
    echo 'Remote receiver configured. Check Diagnostics for endpoint and fresh authenticated receiver counters.'
    exit 0
  fi
  sleep 1
done
sudo journalctl -u roadtrust --no-pager -n 30
exit 1
