#!/usr/bin/env python3
"""Capture timestamped gateway snapshots for a hardware or outage acceptance run."""
import argparse,json,time,urllib.request
from pathlib import Path

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--url',default='http://127.0.0.1:8101')
    p.add_argument('--duration',type=float,default=180)
    p.add_argument('--output',type=Path,required=True)
    a=p.parse_args()
    if not 1<=a.duration<=3600:p.error('Duration must be 1–3600 seconds')
    a.output.parent.mkdir(parents=True,exist_ok=True)
    end=time.monotonic()+a.duration
    with a.output.open('x') as f:
        while time.monotonic()<end:
            row={'captured_at_unix':time.time()}
            try:
                opener=urllib.request.build_opener(urllib.request.ProxyHandler({}))
                with opener.open(a.url.rstrip('/')+'/api/state',timeout=3) as r:state=json.load(r)
                # Avoid copying 60 seconds of history on every sample.
                row['state']={k:v for k,v in state.items() if k not in ('history','markers')}
            except (OSError,ValueError) as e:row['error']=str(e)
            f.write(json.dumps(row,allow_nan=False)+'\n');f.flush();time.sleep(1)
    print(a.output)
if __name__=='__main__':main()
