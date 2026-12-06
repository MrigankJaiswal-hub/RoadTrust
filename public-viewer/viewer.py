#!/usr/bin/env python3
"""Read-only viewer. Only / and /api/state exist; no arbitrary proxy paths."""
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import urllib.request

OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))
class Handler(BaseHTTPRequestHandler):
    def reply(self, code, body, mime='application/json'):
        self.send_response(code)
        self.send_header('Content-Type', mime)
        self.send_header('Content-Length', str(len(body)))
        self.send_header('Cache-Control', 'no-store')
        self.send_header('X-Content-Type-Options', 'nosniff')
        self.end_headers()
        self.wfile.write(body)
    def do_GET(self):
        if self.path == '/':
            return self.reply(200, Path(__file__).with_name('index.html').read_bytes(), 'text/html; charset=utf-8')
        if self.path != '/api/state':
            return self.reply(404, b'{"error":"Not available in read-only viewer"}')
        try:
            with OPENER.open('http://127.0.0.1:8101/api/state', timeout=3) as response:
                raw = response.read(2_000_001)
            if len(raw)>2_000_000: raise ValueError('Snapshot too large')
            s=json.loads(raw)
            # Explicit public fields; no endpoint addresses, device paths, logs or event bodies.
            d=s.get('detectors',{}).get('D',{})
            c=s.get('can',{})
            m=s.get('mcu_monitor',{})
            result={
                'mode':s.get('mode'), 'session_id':s.get('session_id'),
                'connection':s.get('connection'), 'transport':s.get('transport'),
                'frames':c.get('frames'), 'can_status':c.get('status'),
                'queue_drops':c.get('queue_drops'),
                'pending':s.get('gateway',{}).get('pending'),
                'state':d.get('state'), 'active_rules':d.get('active_rules',[]),
                'signals':d.get('signals',{}), 'ages_ms':s.get('ages_ms',{}),
                'mcu_state':m.get('state'), 'mcu_fresh':m.get('fresh'),
            }
            self.reply(200,json.dumps(result,allow_nan=False).encode())
        except Exception:
            self.reply(503,b'{"error":"Live gateway unavailable"}')
    def do_POST(self): self.reply(405,b'{"error":"Read-only viewer"}')
    do_PUT=do_POST
    do_PATCH=do_POST
    do_DELETE=do_POST
    def log_message(self,*args): pass

if __name__=='__main__':
    print('Read-only viewer: http://127.0.0.1:8103',flush=True)
    ThreadingHTTPServer(('127.0.0.1',8103),Handler).serve_forever()
