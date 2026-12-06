#!/usr/bin/env python3
"""Send synthetic RoadTrust bench frames over physical CAN; never use on a vehicle."""
import argparse
import time
import termios
from collections import Counter
from can_io import Adapter
from core import generate, SCENARIOS

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--device', required=True)
    p.add_argument('--scenario', choices=SCENARIOS, default='normal')
    p.add_argument('--duration', type=float, default=30)
    p.add_argument('--frame-gap-ms', type=float, default=5.0,
                   help='Serial pacing after each frame (default 5 ms)')
    a = p.parse_args()
    if not 1 <= a.frame_gap_ms <= 10:
        p.error('frame-gap-ms must be between 1 and 10')
    if not 0 < a.duration <= 3600:
        p.error('duration must be between 0 and 3600 seconds')
    adapter = Adapter(a.device)
    time.sleep(.1)  # Allow the adapter to apply its configuration before data.
    count = 0
    by_id = Counter()
    started = time.monotonic()
    print('Synthetic bench frames on PHYSICAL CAN, 500 kbit/s; Ctrl+C to stop', flush=True)
    try:
        tick = 0
        while tick * .1 < a.duration:
            t = tick * .1
            for frame in generate(t, a.scenario):
                delay = started + frame.timestamp - time.monotonic()
                if delay > 0:
                    time.sleep(delay)
                adapter.send(frame.arbitration_id, frame.data)
                termios.tcdrain(adapter.fd)
                time.sleep(a.frame_gap_ms / 1000)
                count += 1
                by_id[hex(frame.arbitration_id)] += 1
            tick += 1
    except KeyboardInterrupt:
        pass
    finally:
        adapter.close()
        print('Sent %d frames; transmission count is not proof of bus delivery.' % count)
        print('Sent by ID:', dict(by_id))

if __name__ == '__main__':
    main()
