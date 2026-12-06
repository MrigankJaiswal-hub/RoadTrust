#!/usr/bin/env python3
"""Send synthetic RoadTrust bench frames over physical CAN; never use on a vehicle."""
import argparse
import time
from can_io import Adapter
from core import generate, SCENARIOS

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--device', required=True)
    p.add_argument('--scenario', choices=SCENARIOS, default='normal')
    p.add_argument('--duration', type=float, default=30)
    a = p.parse_args()
    if not 0 < a.duration <= 3600:
        p.error('duration must be between 0 and 3600 seconds')
    adapter = Adapter(a.device)
    count = 0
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
                count += 1
            tick += 1
    except KeyboardInterrupt:
        pass
    finally:
        adapter.close()
        print('Sent %d frames; transmission count is not proof of bus delivery.' % count)

if __name__ == '__main__':
    main()
