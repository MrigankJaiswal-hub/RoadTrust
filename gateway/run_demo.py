#!/usr/bin/env python3
"""Run the laptop-only demo from any working directory. No hardware mode."""
from pathlib import Path
import os,socket,sys
root=Path(__file__).resolve().parent
for offset in range(10):
    dashboard_port,receiver_port=8104+offset,8770+offset
    probes=[]
    try:
        for port in (dashboard_port,receiver_port):
            sock=socket.socket();probes.append(sock);sock.bind(('127.0.0.1',port))
    except OSError:continue
    finally:
        for sock in probes:sock.close()
    print('Open http://127.0.0.1:%d — leave this terminal running.'%dashboard_port,flush=True)
    os.execv(sys.executable,[sys.executable,str(root/'app.py'),'--port',str(dashboard_port),'--receiver-port',str(receiver_port),'--data-dir',str(root/'replay-data-v08')])
sys.exit('No free demo port pair found. Stop an old local demo and retry.')
