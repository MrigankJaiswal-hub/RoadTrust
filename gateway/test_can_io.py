import unittest
import time
import queue
from pathlib import Path
from tempfile import TemporaryDirectory
from can_io import Parser, Adapter
import os
import pty
import select
from core import Frame, generate
from app import Runtime, receiver_server, send_event
import threading

class PhysicalTests(unittest.TestCase):
    def test_serial_transport_with_pseudo_terminal(self):
        master, slave = pty.openpty()
        adapter = Adapter(os.ttyname(slave))
        try:
            self.assertTrue(select.select([master], [], [], 1)[0])
            command = os.read(master, 100)
            self.assertEqual(command.hex(), 'aa55120301000000000000000000010000000017')
            os.write(master, bytes.fromhex('aac423011122334455'))
            self.assertEqual(adapter.receive(1), [(0x123, bytes.fromhex('11223344'))])
            adapter.send(0x123, bytes.fromhex('11223344'))
            self.assertEqual(os.read(master, 100).hex(), 'aac423011122334455')
        finally:
            adapter.close()
            os.close(master)
            os.close(slave)

    def test_fragmented_wire_order_and_resync(self):
        p = Parser()
        self.assertEqual(p.feed(bytes.fromhex('99aac423')), [])
        self.assertEqual(p.feed(bytes.fromhex('011122334455')), [(0x123, b'\x11\x22\x33\x44')])
        self.assertEqual(p.invalid, 1)
        self.assertEqual(p.feed(bytes.fromhex('aac0000055aac101000155')), [(0,b''),(1,b'\x01')])

    def test_invalid_frame_and_command(self):
        p = Parser()
        self.assertEqual(p.feed(bytes.fromhex('aac900000055aac80100')), [])
        self.assertGreater(p.invalid, 0)
        p = Parser()
        command = bytearray.fromhex('aa551203010000000000000000000100000000')
        command.append(sum(command[2:]) & 255)
        self.assertEqual(len(command), 20)
        self.assertEqual(p.feed(command), [])
        self.assertEqual(p.commands, 1)
        self.assertEqual(p.invalid, 0)

    def test_physical_alert_staleness_and_delivery(self):
        with TemporaryDirectory() as d:
            r = Runtime(Path(d), 0)
            r.reset_session('physical')
            r.can_queue = queue.Queue()
            start = time.monotonic()
            for i in range(20):
                t = i * .1
                r.can_started = time.monotonic() - t
                for f in generate(t, 'inconsistent'):
                    r.can_queue.put(f)
                r.advance()
            events = r.gateway.recent(100)
            self.assertTrue(any(e['rule']=='speed_inconsistency' for e in events))
            self.assertTrue(all(e['source']=='physical_can_bench' for e in events))
            r.can_started = time.monotonic() - 3
            r.advance()
            self.assertEqual(r.detectors['D'].state, 'uncertain')
            server = receiver_server(r.receiver, 0)
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                url = 'http://127.0.0.1:%d/events' % server.server_port
                self.assertFalse(send_event(url, events[0])['duplicate'])
                self.assertTrue(send_event(url, events[0])['duplicate'])
            finally:
                server.shutdown()
                server.server_close()

if __name__ == '__main__':
    unittest.main()
