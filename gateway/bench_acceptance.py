#!/usr/bin/env python3
"""Run the paced physical bench sender and compare gateway counter deltas.
Run on the laptop with its transmitter adapter, through an already open tunnel.
"""
import argparse,ast,json,re,subprocess,sys,time,urllib.request
from pathlib import Path
HERE=Path(__file__).resolve().parent

def state(url):
    opener=urllib.request.build_opener(urllib.request.ProxyHandler({}))
    with opener.open(url.rstrip('/')+'/api/state',timeout=5) as r:return json.load(r)
def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--url',default='http://127.0.0.1:8101')
    p.add_argument('--device',required=True)
    p.add_argument('--scenario',choices=['normal','temperature','inconsistent','stale','rate'],default='normal')
    p.add_argument('--duration',type=int,default=60)
    p.add_argument('--output',type=Path,required=True)
    a=p.parse_args()
    if not 1<=a.duration<=600:p.error('Duration must be 1–600 seconds')
    before=state(a.url)
    if before['mode']!='physical':p.error('Gateway is not in physical mode')
    a.output.mkdir(parents=True,exist_ok=False)
    cmd=[sys.executable,str(HERE/'bench_sender_paced.py'),'--device',a.device,'--scenario',a.scenario,'--duration',str(a.duration)]
    samples=[]
    with (a.output/'sender.log').open('w') as log:
        proc=subprocess.Popen(cmd,stdout=log,stderr=subprocess.STDOUT)
        try:
            while proc.poll() is None:
                try:samples.append({'captured_at_unix':time.time(),'state':{k:v for k,v in state(a.url).items() if k not in ('history','markers')}})
                except (OSError,ValueError) as e:samples.append({'captured_at_unix':time.time(),'error':str(e)})
                time.sleep(1)
        finally:
            if proc.poll() is None:proc.terminate();proc.wait()
    time.sleep(1)
    after=state(a.url);text=(a.output/'sender.log').read_text();match=re.search(r'Sent (\d+) frames;',text);sent=int(match.group(1)) if match else None
    per_id=re.search(r'Sent by ID: (\{.*\})',text)
    delta=lambda key:after.get('can',{}).get(key,0)-before.get('can',{}).get(key,0)
    consumed={v:after['detectors'][v]['frames_received']-before['detectors'][v]['frames_received'] for v in 'ABCD'}
    valid=before['session_id']==after['session_id']
    result={'scope':'Physical synthetic bench, one sender only. Aggregate count comparison; no per-frame sequence loss or vehicle validation claim.', 'scenario':a.scenario,'duration_s':a.duration,'sender_exit_code':proc.returncode,'sent':sent,'sent_by_id':ast.literal_eval(per_id.group(1)) if per_id else None,'same_session':valid,'parsed_delta':delta('frames'),'queue_drop_delta':delta('queue_drops'),'serial_invalid_delta':delta('serial_invalid'),'unknown_id_delta':delta('unknown_ids'),'frames_consumed_delta':consumed,'malformed_delta':{v:after['detectors'][v]['malformed']-before['detectors'][v]['malformed'] for v in 'ABCD'},'count_difference':sent-delta('frames') if sent is not None and valid else None,'sampling_errors':sum('error' in row for row in samples)}
    result['acceptance_pass']=valid and proc.returncode==0 and sent is not None and delta('frames')==sent and all(n==sent for n in consumed.values()) and all(result[k]==0 for k in ('queue_drop_delta','serial_invalid_delta','unknown_id_delta')) and all(n==0 for n in result['malformed_delta'].values()) and not result['sampling_errors']
    (a.output/'before.json').write_text(json.dumps(before,indent=2));(a.output/'after.json').write_text(json.dumps(after,indent=2));(a.output/'samples.jsonl').write_text(''.join(json.dumps(row)+'\n' for row in samples));(a.output/'acceptance.json').write_text(json.dumps(result,indent=2));print(json.dumps(result,indent=2))
    if not result['acceptance_pass']:sys.exit(1)
if __name__=='__main__':main()
