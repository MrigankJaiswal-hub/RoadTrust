# RoadTrust physical CAN bench build

This is a software update for the already verified laptop / Waveshare USB-CAN-A / CAN wires / Waveshare USB-CAN-A / UNO Q bench. CAN signals are synthetic, physically transmitted. No real vehicle testing, attack attribution, acquisition-loss benchmark, or native MCU CAN implementation is claimed. The USB route uses the UNO Q Linux CPU and the external adapter; it does not use the STM32 CAN peripheral.

## Keep the existing hardware

Laptop adapter currently /dev/ttyUSB1; UNO Q adapter /dev/ttyUSB0. Recheck after reconnects. CAN-H to CAN-H, CAN-L to CAN-L, GND to GND; the two bus ends terminated. Keep this isolated from vehicles. UNO Q hub is hosted by UNO Q and powered through PD. Board SSH is over Wi-Fi.

The installed out-of-tree ch341 module matches 7.0.0-g122c2c22d838. A future kernel update requires a driver rebuilt for that kernel. Do not force-load the old module.

## Install as a separate directory

Extract the archive on your laptop into ~/Downloads. It contains roadtrust-can/. From a LAPTOP terminal:

```bash
scp -r ~/Downloads/roadtrust-can arduino@10.147.70.253:/home/arduino/
ssh arduino@10.147.70.253
```

On BOARD (arduino@nadine), stop the previous canusb receiver with Ctrl+C. Only one application should own the adapter. Run:

```bash
cd /home/arduino/roadtrust-can
sudo python3 app.py --can-device /dev/ttyUSB0 --port 8101 --receiver-port 8767 --data-dir /home/arduino/roadtrust-can-data
```

For initial acceptance only, sudo supplies serial access. It creates root-owned files in that dedicated data directory. Later use dialout membership and an unprivileged service; avoid running a privileged web process in a deployment. Existing roadtrust-demo and its data remain unchanged. Do not run two copies on the same ports.

In a second LAPTOP terminal:

```bash
ssh -N -L 8101:127.0.0.1:8101 arduino@10.147.70.253
```

Leave it open. Browse http://127.0.0.1:8101. This tunnel is encrypted SSH. Bundled event uploads remain LOCAL HTTP on the board unless --tls-dir is explicitly supplied; this is not a remote fleet receiver or end-to-end TLS demonstration. No direct network binding is enabled.

On LAPTOP, close any canusb sender/receiver using ttyUSB1, then run:

```bash
cd ~/Downloads/roadtrust-can
sudo python3 bench_sender.py --device /dev/ttyUSB1 --scenario normal --duration 40
```

No Python packages are required beyond Linux Python 3 standard library. Serial parameters are 2 Mbaud, 8N2; CAN bus configuration is standard Classical CAN at 500 kbit/s. These are different rates. Direct binary implementation follows the vendor demo: https://files.waveshare.com/wiki/USB-CAN-A/Demo/USB-CAN-A.zip and https://www.waveshare.com/wiki/USB-CAN-A . Only the variable-length standard data-frame format is supported, not CAN FD, extended IDs, RTR or other Waveshare models.

## Exact bench profile

All values use little-endian bytes, one nominal frame per ID per 100 ms.

| CAN ID | Signal | Payload | Scale |
|---|---|---|---|
| 0x100 | speed_kmh | uint16, 2 bytes | 0.01 km/h |
| 0x101 | wheel_kmh | uint16, 2 bytes | 0.01 km/h |
| 0x102 | accel_mps2 | int16, 2 bytes | 0.01 m/s² |
| 0x103 | brake | uint8, 1 byte | 0 / 1 |
| 0x104 | temperature_c | int16, 2 bytes | 0.01 °C |

0x123 / 11223344 is a transport acceptance frame only, not a decoded signal. Unknown IDs are counted separately and not fed to the detector. Invalid payload sizes for known IDs increment detector malformed counters. This mapping must never be assumed to match a real vehicle.

## Demo sequence

Run each sender command on the LAPTOP, after the preceding command finishes. The board app stays running.

```bash
sudo python3 bench_sender.py --device /dev/ttyUSB1 --scenario inconsistent --duration 10
sudo python3 bench_sender.py --device /dev/ttyUSB1 --scenario normal --duration 10
sudo python3 bench_sender.py --device /dev/ttyUSB1 --scenario temperature --duration 10
sudo python3 bench_sender.py --device /dev/ttyUSB1 --scenario rate --duration 10
sudo python3 bench_sender.py --device /dev/ttyUSB1 --scenario stale --duration 10
```

Mismatch: reported speed is 25 km/h above wheel speed. Temperature: 120 °C exceeds 105 °C bench limit. Rate: extra speed frame 20 ms after normal speed. Stale: wheel frame omitted. A normal interval between faults clears latched conditions. Gaps between sender commands deliberately create missing-signal alerts; do not score this manual demo as a labelled experiment.

On the dashboard select Pause uploads, transmit mismatch, show pending events and saved evidence, then Resume uploads and check receiver unique counts. This pauses application uploads; it does not disconnect Wi-Fi. Receiver and queue are on the same board.

### Acceptance checks

- Physical CAN badge, increasing CAN frames in Replay & diagnostics / Gateway health.
- Normal signals track sender journey; no generated frames are injected in physical mode.
- Mismatch produces a source=physical_can_bench alert with raw evidence.
- Stop sender: after freshness expiration state becomes uncertain; clock keeps advancing.
- Unplug receiver USB: acquisition error shown; detector continues periodic missing-input checks. Restart the app after reconnecting (automatic reconnect not implemented).
- Uploaded trace and playback controls disabled during physical acquisition; reserved-seed suite remains explicitly synthetic and does not score the physical stream.

Timestamp basis is host monotonic arrival time, not adapter hardware time or vehicle time. Serial/USB scheduling and buffering can affect timing alerts. Software queue drops and malformed serial bytes are reported; neither proves total physical bus loss. No physical precision/recall is claimed without an independently labelled capture. The parser has framing checks, not cryptographic CAN authentication.

## Tests

`python3 -m unittest discover -v` includes existing replay/detector tests and added fragmented parser, serial pseudo-terminal, physical pipeline/staleness, and receiver duplicate tests. Those software tests do not substitute for running the above physical acceptance checks on your board.

Use port 8101 on both ends of the tunnel as shown: the dashboard checks the browser origin. Forwarding to a different board port causes Origin rejected.
