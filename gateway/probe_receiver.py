#!/usr/bin/env python3
"""Read-only certificate admission checks against an explicitly selected receiver."""
import argparse,json,socket,ssl,tempfile,time,urllib.request,urllib.error
from pathlib import Path
from urllib.parse import urlparse
from app import client_context
from setup_tls import generate_certs

def probe(url,certs):
    parsed=urlparse(url)
    if parsed.scheme!='https' or parsed.path!='/events' or not parsed.hostname:raise ValueError('Use https://HOST:PORT/events')
    def get(context):
        opener=urllib.request.build_opener(urllib.request.ProxyHandler({}),urllib.request.HTTPSHandler(context=context))
        with opener.open(url[:-7]+'/health',timeout=5) as r:return json.load(r)
    good=get(client_context(certs));checks={'authorised_client':True}
    with tempfile.TemporaryDirectory() as tmp:
        foreign=generate_certs(Path(tmp)/'foreign')
        for name,client in [('no_certificate',None),('foreign_certificate',foreign)]:
            context=ssl.create_default_context(cafile=str(certs/'ca.crt'))
            if client:context.load_cert_chain(str(client/'client.crt'),str(client/'client.key'))
            try:get(context);checks[name+'_rejected']=False
            except (OSError,urllib.error.URLError):checks[name+'_rejected']=True
        try:
            with socket.create_connection((parsed.hostname,parsed.port or 443),timeout=5) as sock:
                with client_context(certs).wrap_socket(sock,server_hostname='wrong-roadtrust.invalid'):pass
            checks['wrong_hostname_rejected']=False
        except ssl.SSLCertVerificationError:checks['wrong_hostname_rejected']=True
    return {'created_at_unix':time.time(),'endpoint':url,'checks':checks,'receiver':good,'passed':all(checks.values()),'scope':'Read-only live TLS admission checks. Does not prove outage recovery or CAN capture.'}
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--url',required=True);p.add_argument('--tls-dir',type=Path,required=True);p.add_argument('--output',type=Path,required=True);a=p.parse_args()
    result=probe(a.url,a.tls_dir);a.output.write_text(json.dumps(result,indent=2));print(json.dumps(result,indent=2));raise SystemExit(0 if result['passed'] else 1)
