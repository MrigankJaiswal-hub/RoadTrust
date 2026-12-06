#!/usr/bin/env python3
"""Standalone RoadTrust receiver. Network binding requires mutual TLS."""
import argparse
from pathlib import Path
from app import receiver_server
from core import Store

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--bind', default='127.0.0.1')
    p.add_argument('--port', type=int, default=8767)
    p.add_argument('--tls-dir', type=Path, required=True)
    p.add_argument('--data-dir', type=Path, required=True)
    a = p.parse_args()
    a.data_dir.mkdir(parents=True, exist_ok=True)
    store = Store(a.data_dir / 'receiver.sqlite3')
    server = receiver_server(store, a.port, a.tls_dir, a.bind)
    print('Mutual TLS receiver listening on %s:%d; ACK after SQLite commit' % (a.bind, server.server_port), flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
        store.close()
if __name__ == '__main__':
    main()
