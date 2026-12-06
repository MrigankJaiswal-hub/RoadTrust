import fcntl
import json
import os
import time
import urllib.request
from pathlib import Path

app = Path.home() / "ArduinoApps/roadtrust-mcu-monitor"
lock = (app / ".publisher.lock").open("w")
try:
    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
except BlockingIOError:
    raise SystemExit("A health publisher is already running")

boot_id = Path("/proc/sys/kernel/random/boot_id").read_text().strip()

opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))

while True:
    row = {"api_ok": False, "session_id": None, "boot_id": boot_id}
    try:
        with opener.open(
            "http://127.0.0.1:8101/api/state", timeout=1
        ) as response:
            state = json.loads(response.read(2_000_000))
        if not isinstance(state, dict) or not state.get("session_id"):
            raise ValueError("Invalid gateway state")
        row.update(
            api_ok=True,
            session_id=state["session_id"],
            can=state.get("can", {}).get("status"),
            frames=state.get("can", {}).get("frames"),
            delivery=state.get("connection"),
        )
    except Exception as error:
        row["error"] = str(error)[:200]

    row["checked_monotonic"] = time.monotonic()
    row["checked_unix"] = time.time()
    temp = app / "gateway-health.json.tmp"
    temp.write_text(json.dumps(row))
    os.replace(temp, app / "gateway-health.json")
    time.sleep(0.5)
