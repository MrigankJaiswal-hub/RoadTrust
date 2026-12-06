#!/usr/bin/env python3
"""Run: python3 app.py --tls-dir certs (or localhost-only HTTP demonstration)."""
import argparse
import resource
import os
import queue
from can_io import Adapter
from recovery_can import RecoveringAdapter
from core import Frame, PROFILE
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import ssl
import threading
import time
import urllib.request
import urllib.error

from core import Detector, Store, SCENARIOS
from session import SessionMixin
from intelligence import EvidenceAssistant, explain_event
from workbench import Workbench
from experiments import builtin, CASES, csv_summary
from urllib.parse import urlparse, parse_qs

HERE = Path(__file__).resolve().parent

def client_context(certs):
    context = ssl.create_default_context(cafile=str(certs / 'ca.crt'))
    context.load_cert_chain(str(certs / 'client.crt'), str(certs / 'client.key'))
    return context

def server_context(certs):
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.minimum_version = ssl.TLSVersion.TLSv1_2
    context.load_cert_chain(str(certs / 'server.crt'), str(certs / 'server.key'))
    context.load_verify_locations(str(certs / 'ca.crt'))
    context.verify_mode = ssl.CERT_REQUIRED
    return context

def send_event(url, event, context=None):
    request = urllib.request.Request(url, data=json.dumps(event).encode(),
        headers={'Content-Type': 'application/json'}, method='POST')
    # Disable ambient proxies: telemetry uses the explicitly configured endpoint.
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}),
        urllib.request.HTTPSHandler(context=context))
    with opener.open(request, timeout=2) as response:
        body = json.loads(response.read(4096))
        if body.get('ack') != event['event_id']:
            raise ValueError('Receiver acknowledgement did not match event ID')
        return body

class QuietHandler(BaseHTTPRequestHandler):
    def log_message(self, *_):
        pass

    def reply(self, data, status=200):
        body = json.dumps(data, allow_nan=False).encode()
        self.send_response(status)
        self.send_header('Content-Type', 'application/json')
        self.send_header('Content-Length', str(len(body)))
        self.send_header('Cache-Control', 'no-store')
        self.end_headers()
        self.wfile.write(body)

    def read_json(self):
        size = int(self.headers.get('Content-Length', '0'))
        if not 0 < size <= 12_000_000:
            raise ValueError('Body size out of range')
        value = json.loads(self.rfile.read(size))
        if not isinstance(value, dict):
            raise ValueError('JSON object required')
        return value

def receiver_server(store, port, certs=None, bind='127.0.0.1'):
    if bind not in ('127.0.0.1', 'localhost') and not certs:
        raise ValueError('A network receiver requires mutual TLS')
    class Receiver(QuietHandler):
        def do_GET(self):
            parsed = urlparse(self.path)
            if parsed.path == '/receipt':
                event_id = parse_qs(parsed.query).get('id', [''])[0]
                if not event_id or len(event_id) > 128:
                    return self.reply({'error': 'Invalid event ID'}, 400)
                with store.lock:
                    row = store.db.execute('SELECT body FROM received WHERE id=?', (event_id,)).fetchone()
                import hashlib
                return self.reply({'event_id': event_id, 'stored': bool(row),
                    'body_sha256': hashlib.sha256(row[0].encode()).hexdigest() if row else None})
            if parsed.path != '/health':
                return self.reply({'error': 'Not found'}, 404)
            return self.reply({'receiver': store.stats(), 'transport': 'mutual TLS' if certs else 'local HTTP'})

        def do_POST(self):
            if self.path != '/events':
                return self.reply({'error': 'Not found'}, 404)
            try:
                event = self.read_json()
                if not isinstance(event.get('event_id'), str) or len(event['event_id']) > 128:
                    raise ValueError('Invalid event ID')
                if event.get('source') not in ('generated_can_bytes', 'replayed_trace', 'physical_can_bench'):
                    raise ValueError('Unsupported event source')
                inserted = store.receive(event)
                # receive() commits before returning. A retry receives the same ID.
                self.reply({'ack': event['event_id'], 'duplicate': not inserted})
            except (ValueError, KeyError, TypeError) as error:
                self.reply({'error': str(error)}, 400)
    server = ThreadingHTTPServer((bind, port), Receiver)
    if certs:
        server.socket = server_context(certs).wrap_socket(server.socket, server_side=True)
    return server

class Runtime(SessionMixin):
    def __init__(self, data, receiver_port, certs=None, receiver_url=None):
        if receiver_url:
            parsed = urlparse(receiver_url)
            if parsed.scheme != 'https' or not parsed.hostname or parsed.path != '/events' or parsed.username or parsed.password or parsed.query or parsed.fragment or not certs:
                raise ValueError('Remote receiver requires --tls-dir and an https://HOST:PORT/events URL')
        self.remote_receiver = bool(receiver_url)
        self.remote_stats = None
        self.receiver_checked_at = None
        self.receiver_health_error = ''
        self.cpu_started = time.monotonic()
        self.cpu_last_wall = self.cpu_started
        self.cpu_last_process = time.process_time()
        self.cpu_percent = 0.0
        self.lock = threading.RLock()
        self.gateway = Store(data / 'gateway.sqlite3')
        self.receiver = Store(data / 'receiver.sqlite3')
        self.detectors = {v: Detector(v) for v in 'ABCD'}
        self.alert_counts = {v: 0 for v in 'ABCD'}
        self.link_enabled = True
        self.scenario = 'normal'
        self.scenario_until = 0
        self.t = 0.0
        self.last_error = ''
        self.last_upload = None
        self.transport = 'mutual TLS' if certs else 'LOCAL HTTP DEMO — no transport security'
        self.context = client_context(certs) if certs else None
        self.url = receiver_url or ('https' if certs else 'http') + '://127.0.0.1:%d/events' % receiver_port
        self.stop = threading.Event()
        self.processing_ms = 0
        self.init_session(data)
        self.assistant = EvidenceAssistant()
        self.workbench = Workbench(data / "diagnostic-checks.sqlite3")

    def set_scenario(self, name):
        if name not in SCENARIOS:
            raise ValueError('Unknown scenario')
        with self.lock:
            if self.mode != 'generated':
                raise ValueError('Switch to generated mode before injecting scenarios')
            self.scenario = name
            self.scenario_until = self.t + 8 if name != 'normal' else 0

    def check_receiver(self):
        if not self.remote_receiver:
            return
        try:
            opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), urllib.request.HTTPSHandler(context=self.context))
            with opener.open(self.url.rsplit('/events', 1)[0] + '/health', timeout=2) as response:
                result = json.loads(response.read(8192))['receiver']
            with self.lock:
                self.remote_stats = result
                self.receiver_checked_at = time.time()
                self.receiver_health_error = ''
        except (OSError, ValueError, KeyError, urllib.error.URLError) as error:
            with self.lock:
                self.receiver_health_error = str(error)[:200]

    def upload(self):
        delay = 0.5
        health_due = 0
        while not self.stop.is_set():
            with self.lock:
                enabled = self.link_enabled
            if not enabled:
                self.stop.wait(0.2)
                continue
            if time.monotonic() >= health_due:
                self.check_receiver()
                health_due = time.monotonic() + 5
            failed = False
            for event in self.gateway.pending():
                with self.lock:
                    if not self.link_enabled:
                        break
                try:
                    send_event(self.url, event, self.context)
                    self.gateway.ack(event['event_id'])
                    with self.lock:
                        self.last_error = ''
                        self.last_upload = time.time()
                        self.delivery_log.append({'time': time.time(), 'event_id': event['event_id'], 'status': 'acknowledged'})
                except (OSError, ValueError, urllib.error.URLError) as error:
                    with self.lock:
                        self.last_error = str(error)[:200]
                        self.delivery_log.append({'time': time.time(), 'event_id': event['event_id'], 'status': 'retry'})
                    failed = True
                    break
            delay = min(delay * 2, 8) if failed else 0.5
            self.stop.wait(delay)

    def verify_receipt(self, event_id):
        if not isinstance(event_id,str) or not event_id or len(event_id)>128:
            raise ValueError('Invalid event ID')
        import hashlib
        from urllib.parse import urlencode
        with self.gateway.lock:
            row=self.gateway.db.execute('SELECT body FROM queue WHERE id=?',(event_id,)).fetchone()
        if not row:raise ValueError('Selected event is not retained')
        expected=hashlib.sha256(row[0].encode()).hexdigest()
        result={'event_id':event_id,'gateway_body_sha256':expected,'receiver_body_sha256':None,
            'checked_at_unix':time.time(),'transport':self.transport,'status':'unavailable',
            'scope':'Stored-body equality against the configured receiver at check time. Not a digital signature or proof that CAN values are truthful.'}
        try:
            if self.remote_receiver:
                opener=urllib.request.build_opener(urllib.request.ProxyHandler({}),urllib.request.HTTPSHandler(context=self.context))
                url=self.url.rsplit('/events',1)[0]+'/receipt?'+urlencode({'id':event_id})
                with opener.open(url,timeout=2) as response:receipt=json.loads(response.read(8192))
            else:
                with self.receiver.lock:
                    body=self.receiver.db.execute('SELECT body FROM received WHERE id=?',(event_id,)).fetchone()
                receipt={'event_id':event_id,'stored':bool(body),'body_sha256':hashlib.sha256(body[0].encode()).hexdigest() if body else None}
            if receipt.get('event_id')!=event_id or type(receipt.get('stored')) is not bool:raise ValueError('Receipt identity mismatch')
            got=receipt.get('body_sha256')
            if receipt['stored'] and (not isinstance(got,str) or len(got)!=64 or any(x not in '0123456789abcdef' for x in got)):raise ValueError('Invalid receipt hash')
            result.update(receiver_body_sha256=got,status='missing' if not receipt['stored'] else 'matched' if expected==got else 'mismatch')
        except (OSError,ValueError,KeyError,TypeError,urllib.error.URLError):
            result['error']='Configured receiver could not provide a valid receipt. Retry when reachable.'
        return result

    def snapshot(self):
        with self.lock:
            queue = self.gateway.stats()
            connection = 'offline' if not self.link_enabled else ('recovering' if queue['pending'] else 'connected')
            if self.remote_receiver and self.receiver_checked_at is None and self.link_enabled:
                connection = 'checking'
            if (self.last_error or self.receiver_health_error) and self.link_enabled:
                connection = 'retrying'
            now = time.monotonic()
            elapsed = now - self.cpu_last_wall
            if elapsed >= 1:
                cpu = time.process_time()
                self.cpu_percent = round(100 * (cpu - self.cpu_last_process) / elapsed, 2)
                self.cpu_last_wall, self.cpu_last_process = now, cpu
            usage = resource.getrusage(resource.RUSAGE_SELF)
            resources = {'cpu_percent_one_core': self.cpu_percent, 'peak_rss_kib': usage.ru_maxrss,
                'uptime_s': round(now - self.cpu_started, 1), 'pid': os.getpid(),
                'can_backlog_frames': self.can_queue.qsize() if self.can_input is not None else 0,
                'can_backlog_high_water': getattr(self, 'backlog_high_water', 0)}
            receiver_stats = self.remote_stats if self.remote_receiver else self.receiver.stats()
            return self.extend_snapshot({'source' : 'Generated bench signals',
                'scenario': self.scenario, 'connection': connection, 'transport': self.transport,
                'gateway': queue, 'receiver': receiver_stats or {}, 'resources': resources,
                'receiver_endpoint': self.url, 'receiver_location': 'remote' if self.remote_receiver else 'local',
                'receiver_checked_at': self.receiver_checked_at, 'receiver_health_error': self.receiver_health_error,
                'detectors': {v: d.snapshot() for v, d in self.detectors.items()},
                'alert_counts': dict(self.alert_counts), 'processing_ms': self.processing_ms,
                'last_error': self.last_error, 'last_upload': self.last_upload,
                'events': self.gateway.recent(100)})

def dashboard_server(runtime, port):
    class Dashboard(QuietHandler):
        def download(self, body, mime, filename):
            if isinstance(body, str):
                body = body.encode()
            self.send_response(200)
            self.send_header('Content-Type', mime)
            self.send_header('Content-Disposition', 'attachment; filename="' + filename + '"')
            self.send_header('Content-Length', str(len(body)))
            self.send_header('Cache-Control', 'no-store')
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            parsed = urlparse(self.path)
            query = parse_qs(parsed.query)
            route = parsed.path
            if route in ('/styles.css', '/console.js'):
                body = (HERE / route[1:]).read_bytes()
                self.send_response(200)
                self.send_header('Content-Type', 'text/css' if route.endswith('.css') else 'text/javascript')
                self.send_header('Content-Length', str(len(body)))
                self.send_header('X-Content-Type-Options', 'nosniff')
                self.end_headers()
                return self.wfile.write(body)
            if route == '/workbench':
                body = (HERE / 'workbench.html').read_bytes()
                self.send_response(200)
                self.send_header('Content-Type', 'text/html; charset=utf-8')
                self.send_header('Content-Length', str(len(body)))
                self.send_header('Cache-Control', 'no-store')
                self.end_headers()
                return self.wfile.write(body)
            if route == '/api/diagnostic/workbench':
                eid = query.get('id', [''])[0]
                try:
                    return self.reply(runtime.workbench.get(runtime.gateway.event(eid), eid))
                except ValueError as e:
                    return self.reply({'error': str(e)}, 404)
            if route == '/api/assistant/status':
                return self.reply(runtime.assistant.status())
            if route == '/api/event/explanation':
                event = runtime.gateway.event(query.get('id', [''])[0])
                return self.reply(explain_event(event) if event else {'error':'Event not retained'}, 200 if event else 404)
            if route == '/api/event':
                event = runtime.gateway.event(query.get('id', [''])[0])
                return self.reply(event if event else {'error': 'Event not retained'}, 200 if event else 404)
            if route == '/api/traces':
                return self.reply({'cases': list(CASES), 'evaluation_seeds': [101, 202, 303], 'development_seed': 11})
            if route == '/api/trace/example':
                return self.download(json.dumps(builtin(), indent=2), 'application/json', 'roadtrust_labelled_trace.json')
            if route == '/api/export/events':
                return self.download('\n'.join(json.dumps(e) for e in runtime.gateway.export_events()),
                    'application/x-ndjson', 'roadtrust_events.jsonl')
            if route in ('/api/experiment/latest', '/api/export/results.json', '/api/export/results.csv'):
                with runtime.lock:
                    result = runtime.result
                if result is None:
                    return self.reply({'error': 'No experiment result yet'}, 404)
                if route.endswith('.csv'):
                    return self.download(csv_summary(result), 'text/csv', 'roadtrust_evaluation.csv')
                if route.endswith('.json'):
                    return self.download(json.dumps(result, indent=2), 'application/json', 'roadtrust_evaluation.json')
                return self.reply(result)
            if self.path == '/api/state':
                from mcu_status import read_monitor_status
                snapshot = runtime.snapshot()
                snapshot['mcu_monitor'] = read_monitor_status(snapshot.get('session_id'))
                return self.reply(snapshot)
            ui_root = HERE / 'ui' / 'out'
            if route.startswith(('/_next/', '/assets/')):
                target = (ui_root / route.lstrip('/')).resolve()
                if not target.is_relative_to(ui_root.resolve()) or not target.is_file():
                    return self.reply({'error': 'Not found'}, 404)
                import mimetypes
                body = target.read_bytes()
                self.send_response(200)
                self.send_header('Content-Type', mimetypes.guess_type(target.name)[0] or 'application/octet-stream')
                self.send_header('Content-Length', str(len(body)))
                self.send_header('X-Content-Type-Options', 'nosniff')
                self.end_headers()
                return self.wfile.write(body)
            if route in ('/', '/legacy'):
                page = ui_root / 'index.html' if route == '/' and (ui_root / 'index.html').exists() else HERE / 'dashboard.html'
                body = page.read_bytes()
                self.send_response(200)
                self.send_header('Content-Type', 'text/html; charset=utf-8')
                self.send_header('Content-Length', str(len(body)))
                self.send_header('Cache-Control', 'no-store')
                self.send_header('X-Content-Type-Options', 'nosniff')
                self.end_headers()
                self.wfile.write(body)
                return
            self.reply({'error': 'Not found'}, 404)

        def do_POST(self):
            # Local control plane only. Reject cross-origin browser requests.
            actual_port = self.server.server_address[1]
            expected_hosts = {'127.0.0.1:%d' % actual_port, 'localhost:%d' % actual_port}
            origin = self.headers.get('Origin')
            if self.headers.get('Host') not in expected_hosts or (origin and origin not in {'http://' + h for h in expected_hosts}):
                return self.reply({'error': 'Origin rejected'}, 403)
            if self.headers.get('X-RoadTrust-Control') != 'local-demo':
                return self.reply({'error': 'Control header required'}, 403)
            try:
                body = self.read_json()
                if self.path == '/api/diagnostic/workbench':
                    return self.reply(runtime.workbench.record(runtime.gateway.event(body.get('event_id')), body))
                if self.path == '/api/event/receipt':
                    return self.reply(runtime.verify_receipt(body.get('event_id')))
                elif self.path == '/api/assistant/ask':
                    event_id = body.get('event_id')
                    if event_id is not None and (not isinstance(event_id,str) or len(event_id)>128):
                        raise ValueError('Invalid event ID')
                    event = runtime.gateway.event(event_id) if event_id else None
                    if event_id and not event:
                        raise ValueError('Selected event is not retained')
                    snapshot = runtime.snapshot()
                    return self.reply(runtime.assistant.ask(body,snapshot,event))
                elif self.path == '/api/scenario':
                    runtime.set_scenario(body['name'])
                elif self.path == '/api/mode':
                    if runtime.can_input is not None:
                        raise ValueError('Restart without --can-device to use generated mode')
                    if body.get('mode') != 'generated':
                        raise ValueError('Physical CAN is unavailable. Load a file to enter replay mode.')
                    with runtime.lock:
                        runtime.reset_session('generated')
                elif self.path == '/api/trace/load':
                    return self.reply(runtime.load_trace(builtin(body.get('case', 'inconsistent'),
                        body.get('seed', 101), body.get('split', 'evaluation'))))
                elif self.path == '/api/trace/upload':
                    return self.reply(runtime.load_trace(body.get('trace')))
                elif self.path == '/api/playback':
                    runtime.playback(body.get('action'), body.get('speed'))
                elif self.path == '/api/experiment':
                    if body.get('scope') not in ('selected', 'suite'):
                        raise ValueError('Experiment scope must be selected or suite')
                    return self.reply(runtime.experiment(body['scope'] == 'suite'))
                elif self.path == '/api/link':
                    if type(body.get('enabled')) is not bool:
                        raise ValueError('Boolean enabled required')
                    with runtime.lock:
                        runtime.link_enabled = body['enabled']
                else:
                    return self.reply({'error': 'Not found'}, 404)
                self.reply({'ok': True})
            except (ValueError, KeyError, TypeError) as error:
                self.reply({'error': str(error)}, 400)
    return ThreadingHTTPServer(('127.0.0.1', port), Dashboard)

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--can-device', help='Waveshare USB-CAN-A serial path; 500 kbit/s bench only')
    parser.add_argument('--port', type=int, default=8000)
    parser.add_argument('--receiver-url', help='HTTPS /events endpoint on a separate receiver; requires --tls-dir')
    parser.add_argument('--receiver-port', type=int, default=8766)
    parser.add_argument('--data-dir', type=Path, default=HERE / 'data')
    parser.add_argument('--tls-dir', type=Path)
    args = parser.parse_args()
    args.data_dir.mkdir(parents=True, exist_ok=True)
    try:
        runtime = Runtime(args.data_dir, args.receiver_port, args.tls_dir, args.receiver_url)
    except (ValueError, OSError) as error:
        parser.error(str(error))
    if args.can_device:
        runtime.can_input = RecoveringAdapter(args.can_device, {}, runtime.stop)
        runtime.reset_session('physical')
        runtime.playing = True
        runtime.can_started = time.monotonic()
        runtime.can_queue = queue.Queue(maxsize=10000)
        runtime.can_health = {'device': args.can_device, 'bitrate': 500000, 'frames': 0,
            'unknown_ids': 0, 'queue_drops': 0, 'error': '', 'status': 'waiting',
            'timestamp_basis': 'host monotonic arrival; not hardware bus timestamps'}
        runtime.can_health.update(runtime.can_input.health)
        runtime.can_input.health = runtime.can_health
        def acquire():
            while not runtime.stop.is_set():
                try:
                    packets = runtime.can_input.receive()
                    with runtime.lock:
                        for can_id, payload in packets:
                            runtime.can_health['frames'] += 1
                            runtime.can_health['status'] = 'receiving'
                            runtime.can_health['last_rx_unix'] = time.time()
                            runtime.can_health['last_rx_monotonic'] = time.monotonic()
                            if can_id not in PROFILE:
                                runtime.can_health['unknown_ids'] += 1
                                continue
                            try:
                                runtime.can_queue.put_nowait(Frame(time.monotonic() - runtime.can_started, can_id, payload))
                                runtime.backlog_high_water = max(getattr(runtime, 'backlog_high_water', 0), runtime.can_queue.qsize())
                            except queue.Full:
                                runtime.can_health['queue_drops'] += 1
                except (OSError, ValueError) as error:
                    with runtime.lock:
                        runtime.can_health['status'] = 'error'
                        runtime.can_health['error'] = str(error)
                    return
        threading.Thread(target=acquire, daemon=True).start()
    receiver = None if args.receiver_url else receiver_server(runtime.receiver, args.receiver_port, args.tls_dir)
    dashboard = dashboard_server(runtime, args.port)
    for target in ([receiver.serve_forever] if receiver else []) + [runtime.tick, runtime.upload]:
        threading.Thread(target=target, daemon=True).start()
    print('RoadTrust Mission Control 0.8: http://127.0.0.1:%d' % args.port, flush=True)
    print(('PHYSICAL CAN / SYNTHETIC BENCH PROFILE' if args.can_device else 'GENERATED / LABELLED TRACE REPLAY') + '. Transport: ' + runtime.transport, flush=True)
    print('Outage button pauses gateway uploads. It does not disconnect your laptop Wi-Fi.', flush=True)
    try:
        dashboard.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        runtime.stop.set()
        if runtime.can_input is not None:
            runtime.can_input.close()
        if receiver:
            receiver.shutdown()
            receiver.server_close()
        dashboard.server_close()

if __name__ == '__main__':
    main()
