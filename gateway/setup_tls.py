#!/usr/bin/env python3
"""Generate short-lived LOCAL DEMO certificates. Requires the openssl executable."""
import argparse
import ipaddress
import re
from pathlib import Path
import shutil
import subprocess
import tempfile

def generate_certs(destination, server_names=None):
    sans = ['DNS:localhost', 'IP:127.0.0.1']
    for value in server_names or []:
        try:
            sans.append('IP:' + str(ipaddress.ip_address(value)))
        except ValueError:
            if not re.fullmatch(r'[A-Za-z0-9](?:[A-Za-z0-9.-]{0,251}[A-Za-z0-9])?', value):
                raise ValueError('Invalid server DNS name or IP')
            sans.append('DNS:' + value)
    destination = Path(destination).resolve()
    openssl = shutil.which('openssl')
    if not openssl:
        raise RuntimeError('OpenSSL was not found. Install it or use the labelled localhost HTTP demo.')
    if destination.exists() and any(destination.iterdir()):
        raise RuntimeError('Certificate directory is not empty; existing keys will not be overwritten.')
    destination.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=destination.parent) as tmp:
        d = Path(tmp)
        def run(*args):
            subprocess.run([openssl, *args], cwd=d, check=True,
                stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
        run('req', '-x509', '-newkey', 'rsa:2048', '-nodes', '-sha256', '-days', '30',
            '-keyout', 'ca.key', '-out', 'ca.crt', '-subj', '/CN=RoadTrust Local Demo CA',
            '-addext', 'basicConstraints=critical,CA:TRUE',
            '-addext', 'keyUsage=critical,keyCertSign,cRLSign')
        for name, usage in [('server', 'serverAuth'), ('client', 'clientAuth')]:
            run('req', '-new', '-newkey', 'rsa:2048', '-nodes', '-sha256',
                '-keyout', name + '.key', '-out', name + '.csr',
                '-subj', '/CN=RoadTrust Demo ' + name)
            ext = 'basicConstraints=critical,CA:FALSE\nkeyUsage=critical,digitalSignature,keyEncipherment\nextendedKeyUsage=' + usage + '\n'
            if name == 'server':
                ext += 'subjectAltName=' + ','.join(sans) + '\n'
            (d / (name + '.ext')).write_text(ext)
            run('x509', '-req', '-in', name + '.csr', '-CA', 'ca.crt', '-CAkey', 'ca.key',
                '-CAcreateserial', '-out', name + '.crt', '-days', '30', '-sha256',
                '-extfile', name + '.ext')
        destination.mkdir(exist_ok=True)
        for name in ('ca.key', 'ca.crt', 'server.key', 'server.crt', 'client.key', 'client.crt'):
            shutil.copyfile(d / name, destination / name)
            (destination / name).chmod(0o600 if name.endswith('.key') else 0o644)
    return destination

if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--server-name', action='append', default=[], help='Receiver IP or DNS SAN; repeatable')
    parser.add_argument('destination', nargs='?', default='certs')
    args = parser.parse_args()
    try:
        print('Local demo certificates created in ' + str(generate_certs(args.destination, args.server_name)))
        print('Keys stay local. Do not distribute them or use these demo certificates in production.')
    except (ValueError, RuntimeError, subprocess.CalledProcessError) as error:
        parser.exit(1, str(error) + '\n')
