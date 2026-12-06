# RoadTrust

Connected Vehicle Diagnostics & Security Gateway — IIITB COMET × Qualcomm Hackathon, Track 04.

## Demonstrated scope

A laptop sends a fictional five-signal profile over a physical CAN bench at 500 kbit/s. The receiving USB-CAN adapter connects to UNO Q Linux. Local rules expose input freshness and explicit uncertainty, retain events in SQLite, and retry delivery to a remote mutual-TLS receiver. A separate STM32/Bridge heartbeat monitor reports gateway API liveness. A filtered viewer supports remote observation.

The project demonstrates a synthetic bench, not validated vehicle diagnostics. Native CAN pins and GPU acceleration are not used. The current gateway uplink uses Wi-Fi; phone viewing over mobile data was demonstrated. External USB 5G integration remains proposed.

## Repository map

- `gateway/`: captured installed application and UI, including bench tools where present.
- `receiver/`: captured receiver source.
- `mcu/`: captured Arduino application and health publisher.
- `public-viewer/`: filtered read-only viewer and its tests.
- `docs/deployment-capture/`: historical installed service definitions; adapt paths and addresses before replication.
- `docs/release-provenance.json`: verified capture and import provenance.
- `evidence/`: curated evidence to be added separately.

## Reopen the existing installation

1. Verify UNO Q power, reachable IP, USB hub and receiver-adapter enumeration.
2. Check `roadtrust` and `roadtrust-health-publisher` services.
3. Open a loopback SSH forward for port 8101.
4. On the laptop run one `bench_sender_paced.py` process with the verified adapter path and `--scenario normal --duration 600`.
5. While the sender runs, confirm increasing frames, fresh input ages and separate receiver delivery state.
6. Stop the normal sender before running `--scenario temperature --duration 60`; inspect the new high-temperature event, acknowledgement and receipt match.
7. Run the laptop viewer on 8103 and its temporary HTTPS tunnel only when remote viewing is needed.

This is a capture of an installed project, not a clean-machine installer. The detailed report contains the full runbook. Certificates, private keys, runtime databases, containers and full machine backups are deliberately excluded. Historical service files are documentation, not scripts to install blindly. Do not run synthetic senders on a real vehicle.

## Evidence and limitations

Keep offline synthetic evaluation distinct from physical trials. Receipt equality establishes stored-body equality, not ECU truth. MCU heartbeat health is separate from CAN availability. Controlled receiver-service outages are not radio outages. No exhaustive prior-art or patent novelty claim is made.

Exact paid component costs remain unconfirmed. Full recovery from the captured release has not been rehearsed. No license is asserted by this importer; decide publication rights and third-party obligations before assigning one.
