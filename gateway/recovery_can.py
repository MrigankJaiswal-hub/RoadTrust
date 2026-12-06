"""Retry the configured bench adapter without resetting gateway evidence/session."""
import glob,os,time
from types import SimpleNamespace
from can_io import Adapter

class RecoveringAdapter:
    def __init__(self,device,health,stop,factory=Adapter):
        self.device=device
        # Retain a known stable identity; never choose an arbitrary second adapter.
        for path in sorted(glob.glob('/dev/serial/by-id/*')):
            if os.path.realpath(path)==os.path.realpath(device):
                self.device=path;break
        self.health=health;self.stop=stop;self.factory=factory
        self.adapter=None;self.parser=SimpleNamespace(invalid=0)
        self.next_try=0;self.delay=1;self.closed=False
        health.update(resolved_device=self.device,reconnect_attempts=0,reconnections=0,status='reconnecting')
        self.connected_once=False

    def receive(self,timeout=.05):
        if self.closed or self.stop.is_set():return []
        if self.adapter is None:
            remaining=self.next_try-time.monotonic()
            if remaining>0:
                self.stop.wait(min(remaining,.25));return []
            self.health['reconnect_attempts']+=1
            try:
                self.adapter=self.factory(self.device)
                if self.connected_once:self.health['reconnections']+=1
                self.connected_once=True
                self.health.update(status='waiting',error='',retry_in_s=0)
            except (OSError,ValueError) as error:
                self.failed(error);return []
        try:
            packets=self.adapter.receive(timeout)
            self.parser.invalid=self.invalid_before+self.adapter.parser.invalid if hasattr(self,'invalid_before') else self.adapter.parser.invalid
            if packets:self.delay=1
            return packets
        except (OSError,ValueError) as error:
            self.invalid_before=self.parser.invalid
            self.failed(error);return []

    def failed(self,error):
        if self.adapter is not None:
            try:self.adapter.close()
            except OSError:pass
        self.adapter=None
        self.health.update(status='reconnecting',error=str(error),retry_in_s=self.delay)
        self.next_try=time.monotonic()+self.delay;self.delay=min(self.delay*2,10)

    def close(self):
        self.closed=True
        if self.adapter is not None:
            try:self.adapter.close()
            except OSError:pass
            self.adapter=None
