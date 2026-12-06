from arduino.app_utils import App, Bridge
import json
import os
import time
from pathlib import Path

root = Path("/app")
boot_id = Path("/proc/sys/kernel/random/boot_id").read_text().strip()

def loop():
    row = {
        "test": "gateway_api_liveness",
        "boot_id": boot_id,
        "unix_time": time.time(),
        "heartbeat_sent": False,
    }
    try:
        health = json.loads(
            (root / "gateway-health.json").read_text()
        )
        age = time.monotonic() - health["checked_monotonic"]
        eligible = (
            health.get("boot_id") == boot_id
            and health.get("api_ok") is True
            and 0 <= age <= 2.5
        )
        row.update(
            snapshot_age_s=round(age, 3),
            api_ok=health.get("api_ok"),
            session_id=health.get("session_id"),
            can=health.get("can"),
            delivery=health.get("delivery"),
        )
        if eligible:
            Bridge.call("roadtrust_heartbeat")
            row["heartbeat_sent"] = True
    except Exception as error:
        row["health_error"] = str(error)[:200]

    try:
        status = Bridge.call("roadtrust_monitor_status")
        row["mcu"] = (
            json.loads(status) if isinstance(status, str) else status
        )
    except Exception as error:
        row["bridge_error"] = str(error)[:200]

    row["observed_monotonic"] = time.monotonic()
    temp = root / "mcu-status.json.tmp"
    temp.write_text(json.dumps(row))
    os.replace(temp, root / "mcu-status.json")
    print(json.dumps(row), flush=True)
    time.sleep(0.5)

App.run(user_loop=loop)
