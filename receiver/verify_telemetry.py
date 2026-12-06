#!/usr/bin/env python3
"""Measured separate-process mTLS, outage and restart verification on this host.
This withdraws a TCP receiver endpoint; it does not disconnect Wi-Fi.
"""
import argparse,json,socket,ssl,subprocess,sys,tempfile,time,urllib.request,urllib.error,uuid
from pathlib import Path
from app import client_context,send_event
from core import Store
from setup_tls import generate_certs
from probe_receiver import probe
HERE=Path(__file__).resolve().parent

def port():
    with socket.socket() as s:s.bind(('127.0.0.1',0));return s.getsockname()[1]
def wait_for(fn,timeout=15):
    end=time.monotonic()+timeout;last=None
    while time.monotonic()<end:
        try:
            value=fn()
            if value:return value
        except (OSError,ValueError,urllib.error.URLError) as e:last=e
        time.sleep(.1)
    raise AssertionError('Timed out: '+str(last))
def request(url,body=None):
    req=urllib.request.Request(url,data=json.dumps(body).encode() if body is not None else None,headers={'Content-Type':'application/json','X-RoadTrust-Control':'local-demo'})
    with urllib.request.urlopen(req,timeout=3) as r:return json.load(r)
def run_verification():
    checks=[];processes=[]
    with tempfile.TemporaryDirectory(prefix='roadtrust-verification-') as tmp:
        root=Path(tmp);certs=generate_certs(root/'certs');foreign=generate_certs(root/'foreign')
        rp,ap=port(),port();url=f'https://127.0.0.1:{rp}/events';base=f'http://127.0.0.1:{ap}'
        gatewaydata=root/'gateway';gatewaydata.mkdir();receiverdata=root/'receiver';receiverdata.mkdir()
        def spawn(args):
            proc=subprocess.Popen([sys.executable,*args],cwd=HERE,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL);processes.append(proc);return proc
        def stop(proc):
            proc.terminate();proc.wait(timeout=8)
        def receiver():return spawn(['receiver.py','--port',str(rp),'--tls-dir',str(certs),'--data-dir',str(receiverdata)])
        def gateway():return spawn(['app.py','--port',str(ap),'--receiver-url',url,'--tls-dir',str(certs),'--data-dir',str(gatewaydata)])
        ctx=client_context(certs)
        def tls_request(context):
            with urllib.request.urlopen(url.replace('/events','/health'),context=context,timeout=2) as r:return json.load(r)
        try:
            r=receiver();wait_for(lambda:tls_request(ctx));checks.append({'name':'authorised_client','passed':True})
            assert probe(url,certs)['passed'];checks.append({'name':'deployment_admission_probe','passed':True})
            for name,context in [('missing_client_certificate',ssl.create_default_context(cafile=str(certs/'ca.crt'))),('foreign_ca_client',None)]:
                if context is None:
                    context=ssl.create_default_context(cafile=str(certs/'ca.crt'));context.load_cert_chain(str(foreign/'client.crt'),str(foreign/'client.key'))
                rejected=False
                try:tls_request(context)
                except (OSError,urllib.error.URLError):rejected=True
                assert rejected,name+' was accepted';checks.append({'name':name+'_rejected','passed':True})
            rejected=False
            try:
                with socket.create_connection(('127.0.0.1',rp),timeout=2) as sock:
                    with ctx.wrap_socket(sock,server_hostname='wrong-roadtrust.invalid'):pass
            except ssl.SSLCertVerificationError:rejected=True
            assert rejected;checks.append({'name':'wrong_server_hostname_rejected','passed':True})
            g=gateway();wait_for(lambda:request(base+'/api/state'));request(base+'/api/playback',{'action':'pause'})
            wait_for(lambda:request(base+'/api/state')['gateway']['pending']==0)
            stop(r)
            request(base+'/api/scenario',{'name':'temperature'});request(base+'/api/playback',{'action':'play'})
            def pending_temperature():
                state=request(base+'/api/state')
                return next((e for e in state['events'] if e['rule']=='high_temperature' and not e['acknowledged']),None)
            event=wait_for(pending_temperature)
            request(base+'/api/playback',{'action':'pause'})
            state=request(base+'/api/state');assert state['gateway']['pending']>0
            checks.append({'name':'endpoint_outage_queues_event_while_api_runs','passed':True,'event_id':event['event_id'],'pending':state['gateway']['pending']})
            saved=request(base+'/api/event?id='+event['event_id']);saved.pop('acknowledged',None)
            subprocess.run([sys.executable, str(HERE/'delivery_checkpoint.py'), 'capture', '--gateway',base,
                '--checkpoint',str(root/'checkpoint.json')],check=True,stdout=subprocess.DEVNULL)
            stop(g)
            disk=Store(gatewaydata/'gateway.sqlite3');before={e['event_id'] for e in disk.pending(1000)};disk.close();assert event['event_id'] in before
            g=gateway();wait_for(lambda:request(base+'/api/state'));request(base+'/api/playback',{'action':'pause'})
            assert not request(base+'/api/event?id='+event['event_id'])['acknowledged']
            checks.append({'name':'gateway_process_restart_preserves_pending_ids','passed':True,'retained_pending_ids':sorted(before)})
            r=receiver();wait_for(lambda:tls_request(ctx));start=time.monotonic()
            wait_for(lambda:request(base+'/api/event?id='+event['event_id'])['acknowledged'],25)
            wait_for(lambda:request(base+'/api/state')['gateway']['pending']==0,25)
            disk=Store(receiverdata/'receiver.sqlite3');assert disk.db.execute('SELECT count(*) FROM received WHERE id=?',(event['event_id'],)).fetchone()[0]==1;disk.close()
            subprocess.run([sys.executable, str(HERE/'delivery_checkpoint.py'), 'verify', '--gateway',base,
                '--checkpoint',str(root/'checkpoint.json'),'--receiver',url,'--tls-dir',str(certs),
                '--output',str(root/'receipts.json')],check=True,stdout=subprocess.DEVNULL)
            checks.append({'name':'authenticated_checkpoint_receipts_and_content_digests','passed':True})
            ack=send_event(url,saved,ctx);assert ack['duplicate'] is True
            disk=Store(receiverdata/'receiver.sqlite3');count=disk.db.execute('SELECT count(*) FROM received WHERE id=?',(event['event_id'],)).fetchone()[0];stats=disk.stats();disk.close();assert count==1
            checks.append({'name':'recovery_and_ack_loss_retry_deduplication','passed':True,'recovery_observed_s':round(time.monotonic()-start,3),'unique_rows_for_test_event':count,'duplicate_attempts_recorded':stats['duplicates']})
            changed=dict(saved,reason='different content');rejected=False
            try:send_event(url,changed,ctx)
            except urllib.error.HTTPError as e:rejected=e.code==400
            assert rejected;checks.append({'name':'event_id_content_conflict_rejected','passed':True})
        finally:
            for proc in processes:
                if proc.poll() is None:stop(proc)
    return {'schema_version':1,'created_at_unix':time.time(),'scope':'Two local processes over loopback TCP with generated inputs; no UNO Q, physical CAN, separate-machine or Wi-Fi validation claim. Certificates temporary and excluded.','checks':checks,'passed':all(c['passed'] for c in checks)}
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--output',type=Path,default=Path('telemetry-verification.json'));a=p.parse_args()
    result=run_verification();a.output.parent.mkdir(parents=True,exist_ok=True);a.output.write_text(json.dumps(result,indent=2));print(json.dumps(result,indent=2))
