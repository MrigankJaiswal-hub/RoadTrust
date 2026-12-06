# RoadTrust 0.6 — measured bench demonstration

This release completes the product interface and implements a separate-machine mTLS receiver path. Included results were measured on the development host. UNO Q, physical CAN and actual Wi-Fi recovery acceptance must be run on your equipment. The dashboard remains loopback HTTP through SSH; mTLS applies to gateway-to-receiver event delivery. No control frames are transmitted by the gateway.

## 1. Install the unified interface on UNO Q

Download/extract RoadTrust_Mission_Control_v06.zip into laptop Downloads. Keep the working v05 folder and existing data. Stop the laptop CAN sender. On the **laptop**:

```bash
cd ~/Downloads
scp -r roadtrust-can-v06 arduino@10.147.70.253:/home/arduino/
ssh arduino@10.147.70.253
```

At **arduino@nadine**, run:

```bash
cd /home/arduino/roadtrust-can-v06
bash install_gateway_v06.sh
```

Use the board's current hotspot IP if it changed. On a **separate laptop terminal**, keep the tunnel running:

```bash
ssh -N -o ExitOnForwardFailure=yes -o ServerAliveInterval=15 -o ServerAliveCountMax=3 -L 8101:127.0.0.1:8101 arduino@10.147.70.253
```

Open http://127.0.0.1:8101 and hard-refresh. Confirm CONSOLE 0.6. No Node.js installation is needed on UNO Q. The original dashboard remains at /legacy for compatibility, but the main workflow no longer links to it. Active episode uses exact event identity; recurrence never reactivates older evidence. Historical does not establish a repaired physical fault.

To use replay while the board captures physical CAN, start a **separate laptop workspace**, from the extracted v06 directory:

```bash
python3 app.py --port 8102 --receiver-port 8768 --data-dir replay-data
```

Open http://127.0.0.1:8102. Replay & controls includes JSON upload, built-in cases/seeds, play/pause, 100 ms step, speed, progress, labels and loaded-trace evaluation. Replay never replaces live acquisition. Uploading resets detector state/chart but preserves queued events. Do not mix this workspace's generated evidence with board evidence.

## 2. Prepare a separate mTLS receiver on your laptop

Keep UNO Q and laptop on the same stable hotspot. Determine the laptop Wi-Fi IPv4:

```bash
ip -4 -br address
```

On the **laptop**, enter the actual Wi-Fi address (not Docker/loopback). Certificates include that address; regenerate in a NEW directory if the receiver address changes. Do not change clocks or disable verification to bypass certificate errors. These 30-day demo certificates are for the bench, not production PKI.

```bash
cd ~/Downloads/roadtrust-can-v06
read -r -p 'Laptop Wi-Fi IPv4: ' ROADTRUST_RECEIVER_IP
python3 setup_tls.py cert-authority-v06 --server-name "$ROADTRUST_RECEIVER_IP"
mkdir -m 700 receiver-certs gateway-certs
cp cert-authority-v06/ca.crt cert-authority-v06/server.crt cert-authority-v06/server.key receiver-certs/
cp cert-authority-v06/ca.crt cert-authority-v06/client.crt cert-authority-v06/client.key gateway-certs/
chmod 600 receiver-certs/*.key gateway-certs/*.key
ssh arduino@10.147.70.253 'mkdir -p /home/arduino/roadtrust-gateway-certs && chmod 700 /home/arduino/roadtrust-gateway-certs'
scp gateway-certs/ca.crt gateway-certs/client.crt gateway-certs/client.key arduino@10.147.70.253:/home/arduino/roadtrust-gateway-certs/
```

Only the gateway client key goes to UNO Q. Do NOT copy ca.key or server.key to the board. Keep the authority directory private on the provisioning laptop. The receiver trusts client certificates issued by this demo CA; per-device revocation/rotation is outside this prototype.

Start the **receiver on the laptop**, and leave its terminal open:

```bash
python3 receiver.py --bind 0.0.0.0 --port 8767 --tls-dir receiver-certs --data-dir receiver-data-v06
```

This network listener refuses plaintext configuration and requires client certificates. If a host firewall blocks it, permit TCP 8767 only from the UNO Q's address on this bench network. No firewall changes are made automatically.

From an **UNO Q SSH shell**, enter the receiver address and run:

```bash
cd /home/arduino/roadtrust-can-v06
read -r -p 'Laptop receiver IPv4: ' ROADTRUST_RECEIVER_IP
bash configure_remote_v06.sh "$ROADTRUST_RECEIVER_IP"
```

The script first probes authorised access, missing/foreign client certificates, and wrong server hostname. It aborts before switching if any check fails. Results: /home/arduino/roadtrust-tls-admission.json. Dashboard Diagnostics must show remote receiver, mutual TLS, its correct endpoint, and a recent counter-check timestamp with no receiver-health error. Old acknowledged local events are not re-uploaded or counted as remote receipts.

## 3. Physical acceptance and evidence capture

On the **laptop**, keep the receiver and SSH tunnel running in their own terminals. No other CAN sender may run during a counter comparison. This wrapper records before/after snapshots, one-second resource samples, sender totals and counter deltas. sudo is for the laptop transmitter adapter only.

```bash
cd ~/Downloads/roadtrust-can-v06
sudo python3 bench_acceptance.py --device /dev/ttyUSB0 --scenario normal --duration 40 --output acceptance-normal
sudo python3 bench_acceptance.py --device /dev/ttyUSB0 --scenario temperature --duration 30 --output acceptance-temperature
sudo python3 bench_acceptance.py --device /dev/ttyUSB0 --scenario normal --duration 10 --output acceptance-reset1
sudo python3 bench_acceptance.py --device /dev/ttyUSB0 --scenario rate --duration 20 --output acceptance-rate
sudo python3 bench_acceptance.py --device /dev/ttyUSB0 --scenario normal --duration 10 --output acceptance-reset2
sudo python3 bench_acceptance.py --device /dev/ttyUSB0 --scenario inconsistent --duration 20 --output acceptance-mismatch
sudo python3 bench_acceptance.py --device /dev/ttyUSB0 --scenario normal --duration 10 --output acceptance-reset3
sudo python3 bench_acceptance.py --device /dev/ttyUSB0 --scenario stale --duration 20 --output acceptance-stale
```

Outputs refuse to overwrite existing directories; use new names for repeats. A nonzero exit indicates acceptance failed; preserve the artifact instead of discarding it. Counts are aggregate sender/parsed/consumed comparisons, not proof of per-frame identity or guaranteed zero physical bus loss. Timestamp basis is host monotonic arrival. CPU is process CPU relative to one core; peak RSS is a process lifetime high-water mark. Processing step time is not CAN bus or network latency.

During each run: show overview, open relevant current-session alert, inspect values/ages/source/150-frame window, and Export evidence. Normal input restores freshness; sender stopping legitimately creates missing-input alerts. Alert persistence is 400 ms after the condition becomes active; missing-message detection also includes the freshness interval and polling.

## 4. Outage, service restart, receipts and deduplication

### Controlled receiver-endpoint outage (not Wi-Fi)

On the **laptop receiver terminal**, Ctrl+C stops ONLY receiver.py. Keep the board and tunnel running. Send a temperature scenario from another **laptop terminal**:

```bash
sudo python3 bench_sender_paced.py --device /dev/ttyUSB0 --scenario temperature --duration 30
```

Check that CAN detection continues, event delivery retries and the pending queue grows. From an **UNO Q shell**, capture the exact pending bodies/IDs before restart:

```bash
cd /home/arduino/roadtrust-can-v06
python3 delivery_checkpoint.py capture --checkpoint /home/arduino/roadtrust-pending-v06.json
sudo systemctl restart roadtrust
systemctl is-active roadtrust
```

The checkpoint intentionally refuses if no pending event exists. Preserve its JSON; use a new checkpoint name for repeats. Before restoring the receiver, confirm pending count remains nonzero after restart. New startup missing-input events can also queue; distinguish them from checkpoint IDs.

Restart the **laptop receiver** with the SAME receiver-data-v06 directory. Wait for pending count to drain; retry backoff can reach eight seconds. On **UNO Q**:

```bash
read -r -p 'Laptop receiver IPv4: ' ROADTRUST_RECEIVER_IP
python3 delivery_checkpoint.py verify --checkpoint /home/arduino/roadtrust-pending-v06.json --receiver "https://$ROADTRUST_RECEIVER_IP:8767/events" --tls-dir /home/arduino/roadtrust-gateway-certs --output /home/arduino/roadtrust-delivery-recovery-v06.json
```

Each checkpoint ID must be acknowledged by the gateway and have an authenticated receiver receipt with the same body SHA-256. Receiver rows use an event-ID primary key. A retry counter may rise; that is a duplicate ATTEMPT, distinct from duplicate stored records. Do not assert zero retries as a deduplication success criterion.

### Actual Wi-Fi interruption (separate acceptance)

First finish the endpoint test above. Record start/end times and keep the board powered. Start the gateway recorder on the **board**:

```bash
cd /home/arduino/roadtrust-can-v06
nohup python3 capture_run.py --duration 180 --output /home/arduino/roadtrust-wifi-run-v06.jsonl > /home/arduino/roadtrust-wifi-recorder.log 2>&1 < /dev/null &
```

Start a 120-second temperature sender on the laptop, then interrupt the bench hotspot for about 20 seconds and restore the SAME hotspot. CAN USB/wiring and power stay connected. The SSH tunnel/dashboard will disconnect; that is expected. The board-local recorder continues if the board process stays alive. Reconnect both devices, confirm their IPs and recreate the tunnel. If the receiver IP changed, the old SAN/endpoint no longer matches: this is a failed recovery trial, not a reason to disable TLS. Restore the original address or provision a new certificate and repeat with a clearly recorded new trial.

Inspect recorder samples: physical frame counters should continue during interruption, pending events should persist and grow when a new condition triggers, then drain after receiver recovery. Capture/export queue IDs after network restoration as early as practical; endpoint checkpoint test separately proves exact pending-ID survival across restart. If no new event triggers during the outage, zero pending growth does not validate buffering. Use the records to distinguish true outage evidence from the upload-pause simulation. Do not claim actual Wi-Fi recovery until these artifacts pass.

## 5. Frozen evaluation and missed-event analysis

The included validation_v06/campaign uses seeds 404,505,606, separate from development 11 and the previously inspected 101,202,303 suite. Synthetic variations are not independent vehicle validation. Rules were not changed to make the campaign score higher.

On the board or laptop, from v06, using new output names:

```bash
python3 evaluation_campaign.py freeze --manifest frozen-rules-my-run.json
python3 evaluation_campaign.py run --manifest frozen-rules-my-run.json --output campaign-my-run
```

The run refuses if core.py or the evaluation implementation differs from the frozen manifest. Outputs: configuration hashes, all per-journey matches/misses, summary CSV, missed-label JSON, host platform, process CPU/wall time and peak RSS. Repeat on UNO Q for board-specific software measurements. Config freeze is prospective, not proof of absence of prior tuning.

Measured local consistency result: B 6 TP/2 FP/3 FN; C 9/2/0; D 6/0/3. D's three misses are stale_inconsistent: each has 96.25% sampled uncertain-state overlap. D suspends consistency checks without fresh wheel support; it still reports missing wheel/input quality. This explains the limitation but does not remove those FNs. Relative to B recall is equal; relative to C recall drops 33.3 percentage points. All variants have zero consistency false alerts in globally unlabelled normal windows, so the proposed 20% FP/normal-hour reduction is UNDEMONSTRATED due to zero baseline. Two fewer unmatched consistency alerts is not the same metric as a 20% normal-hour reduction. Median/p95 latency must be described as trace-time onset delay; no physical latency claim.

## 6. Judge demonstration sequence

1. Show physical source, receiver location, mutual TLS and authenticated health/admission record.
2. Normal 40-second run: fresh signals, state changes, counter deltas and board resource samples.
3. Temperature: saved threshold alert and input ages; export event JSON.
4. Rate and mismatch: explain the timing/consistency rule and save evidence.
5. Stale wheel: uncertain state, four other fresh signals, continued timing checks; then normal recovery.
6. Stop receiver, create an event, capture pending IDs, restart gateway, restore receiver, verify receipt digests.
7. Show separately recorded Wi-Fi test only if completed successfully.
8. Show A–D evaluation, freeze hashes, D's misses and the zero-baseline limitation.

Collect exported JSON, acceptance reports, resource samples, TLS admission, delivery checkpoint/verification, Wi-Fi log and campaign results. Startup/shutdown alerts are not normal-driving false alarms unless included in your declared evaluation window. No attack attribution, real-vehicle mapping, field deployment, 5G link or pilot success is claimed by this bench.

## 7. Local regression and rollback

```bash
python3 -m unittest -q
python3 verify_telemetry.py --output telemetry-my-run.json
```

verify_telemetry uses two local processes, temporary certificates, TCP endpoint withdrawal, process restart and duplicate retry. It is not the two-machine hardware/Wi-Fi test.

To return to v05 on **UNO Q** (retains SQLite data):

```bash
sudo rm -f /etc/systemd/system/roadtrust.service.d/zz-remote-v06.conf
sudo rm -f /etc/systemd/system/roadtrust.service.d/ui-v06.conf
sudo systemctl daemon-reload
sudo systemctl restart roadtrust
```

This assumes the prior ui-v05.conf remains present. Remove only zz-remote-v06.conf to keep v06 with its local receiver. No automatic migration rewrites old evidence. Keep private keys and SQLite data outside shared evidence packages.
