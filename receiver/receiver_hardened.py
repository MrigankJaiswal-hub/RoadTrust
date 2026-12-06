#!/usr/bin/env python3
"""Bounded mutual-TLS bench receiver; uses the existing RoadTrust Store."""
import argparse
import hashlib
import json
import socket
import ssl
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit, parse_qs
from core import Store

class Server(ThreadingHTTPServer):
    daemon_threads = True
    block_on_close = True
    request_queue_size = 16

    def __init__(self, address, store, context, workers=8, deadline=8, max_body=1_000_000):
        self.store, self.context = store, context
        self.deadline, self.max_body = deadline, max_body
        self.slots = threading.BoundedSemaphore(workers)
        self.active = set()
        self.guard = threading.Lock()
        super().__init__(address, Handler)

    def process_request(self, request, address):
        if not self.slots.acquire(blocking=False):
            request.close()
            return
        try:
            super().process_request(request, address)
        except BaseException:
            self.slots.release()
            request.close()
            raise

    def process_request_thread(self, request, address):
        holder = [request]
        lock = threading.Lock()
        expired = threading.Event()
        def expire():
            expired.set()
            with lock:
                try:
                    holder[0].shutdown(socket.SHUT_RDWR)
                except OSError:
                    pass
        timer = threading.Timer(self.deadline, expire)
        timer.daemon = True
        with self.guard:
            self.active.add(request)
        timer.start()
        connection = request
        try:
            request.settimeout(min(3, self.deadline))
            with lock:
                connection = self.context.wrap_socket(request, server_side=True,
                    do_handshake_on_connect=False)
                holder[0] = connection
            if expired.is_set():
                return
            connection.do_handshake()
            connection.settimeout(min(3, self.deadline))
            self.finish_request(connection, address)
        except (OSError, ValueError):
            pass
        finally:
            timer.cancel()
            try:
                connection.shutdown(socket.SHUT_WR)
            except OSError:
                pass
            connection.close()
            with self.guard:
                self.active.discard(request)
            self.slots.release()

class Handler(BaseHTTPRequestHandler):
    protocol_version = 'HTTP/1.0'
    server_version = 'RoadTrust'
    sys_version = ''
    def log_message(self, *args):
        pass

    def reply(self, data, status=200):
        body = json.dumps(data, allow_nan=False).encode()
        self.close_connection = True
        self.send_response(status)
        self.send_header('Content-Type', 'application/json')
        self.send_header('Content-Length', str(len(body)))
        self.send_header('Connection', 'close')
        self.send_header('Cache-Control', 'no-store')
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        parsed = urlsplit(self.path)
        if parsed.path == '/health':
            return self.reply({'receiver': self.server.store.stats(), 'transport': 'mutual TLS',
                'security': {'max_body_bytes': self.server.max_body,
                             'connection_deadline_s': self.server.deadline}})
        if parsed.path == '/receipt':
            eid = parse_qs(parsed.query).get('id', [''])[0]
            if not 0 < len(eid) <= 128:
                return self.reply({'error': 'Invalid event ID'}, 400)
            with self.server.store.lock:
                row = self.server.store.db.execute('SELECT body FROM received WHERE id=?', (eid,)).fetchone()
            return self.reply({'event_id': eid, 'stored': bool(row),
                'body_sha256': hashlib.sha256(row[0].encode()).hexdigest() if row else None})
        return self.reply({'error': 'Not found'}, 404)

    def do_POST(self):
        if self.path != '/events':
            return self.reply({'error': 'Not found'}, 404)
        if self.headers.get_all('Transfer-Encoding'):
            return self.reply({'error': 'Transfer encoding unsupported'}, 400)
        lengths = self.headers.get_all('Content-Length', [])
        if len(lengths) != 1 or not lengths[0].isascii() or not lengths[0].isdigit():
            return self.reply({'error': 'One numeric Content-Length required'}, 400)
        size = int(lengths[0]) if len(lengths[0]) < 10 else self.server.max_body + 1
        if not 0 < size <= self.server.max_body:
            return self.reply({'error': 'Body size out of range'}, 413)
        if self.headers.get_content_type() != 'application/json':
            return self.reply({'error': 'application/json required'}, 415)
        try:
            body = self.rfile.read(size)
            if len(body) != size:
                raise ValueError('Truncated body')
            def reject_constant(value):
                raise ValueError('Non-finite JSON number')
            event = json.loads(body, parse_constant=reject_constant)
            if not isinstance(event, dict):
                raise ValueError('JSON object required')
            eid = event.get('event_id')
            if not isinstance(eid, str) or not 0 < len(eid) <= 128:
                raise ValueError('Invalid event ID')
            if event.get('source') not in ('generated_can_bytes', 'replayed_trace', 'physical_can_bench'):
                raise ValueError('Unsupported event source')
            inserted = self.server.store.receive(event)
            self.reply({'ack': eid, 'duplicate': not inserted})
        except (ValueError, TypeError, KeyError, RecursionError):
            self.reply({'error': 'Invalid or conflicting event'}, 400)

def make_context(certs):
    c = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    c.minimum_version = ssl.TLSVersion.TLSv1_2
    c.load_cert_chain(str(certs / 'server.crt'), str(certs / 'server.key'))
    c.load_verify_locations(str(certs / 'ca.crt'))
    c.verify_mode = ssl.CERT_REQUIRED
    return c

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--bind', default='127.0.0.1')
    p.add_argument('--port', type=int, default=8767)
    p.add_argument('--tls-dir', type=Path, required=True)
    p.add_argument('--data-dir', type=Path, required=True)
    p.add_argument('--workers', type=int, default=8)
    p.add_argument('--deadline', type=float, default=8)
    p.add_argument('--max-body', type=int, default=1_000_000)
    a = p.parse_args()
    if not 1 <= a.workers <= 64 or not 1 <= a.deadline <= 60 or not 1024 <= a.max_body <= 12_000_000:
        p.error('Invalid resource bounds')
    a.data_dir.mkdir(parents=True, exist_ok=True)
    store = Store(a.data_dir / 'receiver.sqlite3')
    server = Server((a.bind, a.port), store, make_context(a.tls_dir), a.workers, a.deadline, a.max_body)
    print('Bounded mutual TLS receiver ready; ACK after commit', flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
        # Daemon workers may still be unwinding; process exit closes the DB.

if __name__ == '__main__':
    main()
