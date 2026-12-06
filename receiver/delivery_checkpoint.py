#!/usr/bin/env python3
"""Capture pending IDs before restart, then verify authenticated receiver receipts."""
import argparse,hashlib,json,time,urllib.request,urllib.parse
from pathlib import Path
from app import client_context

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('action',choices=['capture','verify']);p.add_argument('--gateway',default='http://127.0.0.1:8101');p.add_argument('--checkpoint',type=Path,required=True);p.add_argument('--receiver');p.add_argument('--tls-dir',type=Path);p.add_argument('--output',type=Path,default=Path('delivery-recovery.json'));a=p.parse_args()
    def get(url,context=None):
        opener=urllib.request.build_opener(urllib.request.ProxyHandler({}),urllib.request.HTTPSHandler(context=context))
        with opener.open(url,timeout=5) as r:return r.read()
    if a.action=='capture':
        rows=[json.loads(line) for line in get(a.gateway+'/api/export/events').decode().splitlines() if line]
        pending=[dict(e) for e in rows if not e['acknowledged']]
        for e in pending:e.pop('acknowledged',None)
        if not pending:raise SystemExit('No pending records: checkpoint refused. Create an event during receiver outage first.')
        with a.checkpoint.open('x') as f:json.dump({'captured_at_unix':time.time(),'pending_events':pending},f,indent=2)
        print('Captured',len(pending),'pending event IDs');return
    if not a.receiver or not a.tls_dir or not a.receiver.startswith('https://') or not a.receiver.endswith('/events'):p.error('verify requires --receiver https://HOST:PORT/events and --tls-dir')
    saved=json.loads(a.checkpoint.read_text());ctx=client_context(a.tls_dir);results=[]
    for e in saved['pending_events']:
        receipt=json.loads(get(a.receiver[:-7]+'/receipt?id='+urllib.parse.quote(e['event_id']),ctx))
        expected=hashlib.sha256(json.dumps(e,separators=(',',':'),allow_nan=False).encode()).hexdigest()
        event=json.loads(get(a.gateway+'/api/event?id='+urllib.parse.quote(e['event_id'])))
        results.append({'event_id':e['event_id'],'gateway_acknowledged':event['acknowledged'],'receiver_stored':receipt['stored'],'content_matches':receipt['body_sha256']==expected})
    result={'verified_at_unix':time.time(),'checkpoint':str(a.checkpoint),'receiver':a.receiver,'events':results,'passed':all(r['gateway_acknowledged'] and r['receiver_stored'] and r['content_matches'] for r in results),'scope':'Verifies receipt and body digest for checkpoint IDs only. Network interruption must be documented separately.'}
    a.output.write_text(json.dumps(result,indent=2));print(json.dumps(result,indent=2));raise SystemExit(0 if result['passed'] else 1)
if __name__=='__main__':main()
