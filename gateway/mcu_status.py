"""Read MCU liveness observations; never treat a cached old-boot row as healthy."""
import json
import math
import time
from pathlib import Path

STATUS = Path.home() / 'ArduinoApps/roadtrust-mcu-monitor/mcu-status.json'
BOOT = Path('/proc/sys/kernel/random/boot_id')


def read_monitor_status(session_id, path=STATUS, boot=None, now=None):
    result = {'state': 'unavailable', 'fresh': False, 'reason': 'No current MCU observation'}
    try:
        boot = BOOT.read_text().strip() if boot is None else boot
        now = time.monotonic() if now is None else now
        with path.open() as f:
            raw = json.loads(f.read(32769))
        age = now - float(raw['observed_monotonic'])
        if raw.get('boot_id') != boot:
            result.update(state='stale', reason='Waiting for an observation from this boot')
            return result
        if not math.isfinite(age) or not 0 <= age <= 3:
            result.update(state='stale', reason='Monitor observation is no longer fresh')
            return result
        if raw.get('session_id') != session_id:
            result.update(state='stale', reason='Waiting for the current gateway session')
            return result
        result.update(fresh=True, observation_age_s=round(age, 3),
                      heartbeat_sent=raw.get('heartbeat_sent') is True)
        m = raw.get('mcu')
        if not isinstance(m, dict):
            result['reason'] = 'MCU bridge status unavailable'
            return result
        result['mcu'] = {k: m.get(k) for k in
                         ('state', 'uptime_ms', 'age_ms', 'heartbeats', 'timeouts', 'timeout_ms')}
        snapshot_age = raw.get('snapshot_age_s')
        eligible = (raw.get('api_ok') is True and isinstance(snapshot_age, (int, float))
                    and math.isfinite(snapshot_age) and 0 <= snapshot_age <= 2.5)
        mcu_age, timeout = m.get('age_ms'), m.get('timeout_ms')
        valid_age = (isinstance(mcu_age, (int, float)) and isinstance(timeout, (int, float))
                     and math.isfinite(mcu_age) and math.isfinite(timeout)
                     and 0 <= mcu_age < timeout)
        if m.get('state') == 'timeout':
            result.update(state='timeout', reason='MCU heartbeat deadline exceeded')
        elif m.get('state') == 'healthy' and eligible and raw.get('heartbeat_sent') is True and valid_age:
            result.update(state='healthy', reason='MCU is receiving gateway API liveness heartbeats')
        else:
            result.update(state='waiting', reason='Waiting for a fresh gateway heartbeat and MCU confirmation')
        return result
    except (OSError, ValueError, TypeError, KeyError, AttributeError):
        return result
