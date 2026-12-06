import json
from pathlib import Path
import shutil
import ssl
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
import time

from core import Detector, Frame, Store, encode, generate
from app import Runtime, dashboard_server, client_context, receiver_server, send_event
from setup_tls import generate_certs

class DetectorTests(unittest.TestCase):
    def run_scenario(self, variant, scenario, start=6, end=14):
        detector = Detector(variant)
        events = []
        for i in range(201):
            t = round(i * 0.1, 3)
            frames = generate(t, scenario if start <= t < end else 'normal')
            events.extend(detector.step(frames, t + 0.021))
        return detector, events

    def test_normal_synthetic_journey_has_no_alerts_after_startup(self):
        for variant in 'ABCD':
            _, events = self.run_scenario(variant, 'normal')
            self.assertEqual(events, [], variant)

    def test_consistency_event_contains_evidence_and_onset(self):
        _, events = self.run_scenario('D', 'inconsistent')
        event = next(e for e in events if e['rule'] == 'speed_inconsistency')
        self.assertTrue(event['state_inputs_reliable'])
        self.assertGreaterEqual(event['sim_time'] - event['condition_onset'], 0.39)
        self.assertTrue(event['evidence_frames'])
        self.assertIn('wheel_kmh', event['signals'])

    def test_stale_input_sets_uncertain_and_fallback_keeps_timing(self):
        detector = Detector('D')
        events = []
        for i in range(100):
            t = round(i * 0.1, 3)
            scenario = 'stale' if t >= 6 else 'normal'
            events.extend(detector.step(generate(t, scenario), t + 0.021))
        self.assertEqual(detector.state, 'uncertain')
        self.assertIn('state_inputs_unreliable', {e['rule'] for e in events})
        self.assertIn('missing_wheel_kmh', {e['rule'] for e in events})
        self.assertNotIn('speed_inconsistency', {e['rule'] for e in events})

    def test_all_variants_detect_rate_deviation(self):
        for variant in 'ABCD':
            _, events = self.run_scenario(variant, 'rate')
            self.assertIn('rate_speed_kmh', {e['rule'] for e in events})

    def test_selected_fault_and_timing_only_baseline(self):
        for variant in 'BCD':
            _, events = self.run_scenario(variant, 'temperature')
            self.assertIn('high_temperature', {e['rule'] for e in events})
        _, events = self.run_scenario('A', 'temperature')
        self.assertNotIn('high_temperature', {e['rule'] for e in events})

    def test_missing_checks_continue_when_no_frames_arrive(self):
        detector = Detector()
        for i in range(10):
            detector.step(generate(i / 10), i / 10 + 0.021)
        events = []
        for i in range(10, 30):
            events.extend(detector.step([], i / 10 + 0.021))
        self.assertIn('missing_speed_kmh', {e['rule'] for e in events})

    def test_malformed_frames_do_not_crash_decoder(self):
        detector = Detector()
        detector.ingest(Frame(0.1, 0x100, b''))
        detector.ingest(Frame(0.1, 0x999, b'12'))
        self.assertEqual(detector.malformed, 2)

    def test_hysteresis_retains_stationary_near_exit_threshold(self):
        detector = Detector()
        for i in range(10):
            detector.step(generate(i / 10), i / 10 + 0.021)
        for i in range(10, 20):
            t = i / 10
            frames = [f for f in generate(t) if f.arbitration_id not in (0x100, 0x101)]
            frames += [encode('speed_kmh', 0.7, t), encode('wheel_kmh', 0.7, t)]
            detector.step(frames, t + 0.021)
        self.assertEqual(detector.state, 'stationary')

class PersistenceTests(unittest.TestCase):
    def event(self, event_id):
        return {'event_id': event_id, 'source': 'generated_can_bytes', 'rule': 'test'}

    def test_pending_id_survives_restart_and_lost_ack_is_deduplicated(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'queue.db'
            gateway = Store(path)
            gateway.add(self.event('persistent-id'))
            gateway.close()
            gateway = Store(path)
            receiver = Store(Path(tmp) / 'receiver.db')
            event = gateway.pending()[0]
            self.assertEqual(event['event_id'], 'persistent-id')
            self.assertTrue(receiver.receive(event))
            # Model receiver commit followed by a lost network acknowledgement.
            self.assertFalse(receiver.receive(event))
            gateway.ack(event['event_id'])
            self.assertEqual(gateway.stats()['pending'], 0)
            self.assertEqual(receiver.stats()['received_unique'], 1)
            self.assertEqual(receiver.stats()['duplicates'], 1)
            gateway.close()
            receiver.close()

    def test_queue_limit_counts_loss_without_silent_overwrite(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = Store(Path(tmp) / 'q.db', max_pending=1)
            self.assertTrue(store.add(self.event('first')))
            self.assertFalse(store.add(self.event('second')))
            self.assertEqual(store.pending()[0]['event_id'], 'first')
            self.assertEqual(store.stats()['discarded'], 1)
            store.close()

class LiveDemoTests(unittest.TestCase):
    def test_live_dashboard_outage_recovery_and_uncertain_state(self):
        with tempfile.TemporaryDirectory() as tmp:
            runtime = Runtime(Path(tmp), 0)
            receiver = receiver_server(runtime.receiver, 0)
            runtime.url = 'http://127.0.0.1:%d/events' % receiver.server_address[1]
            dashboard = dashboard_server(runtime, 0)
            base = 'http://127.0.0.1:%d' % dashboard.server_address[1]
            threads = []
            for target in (receiver.serve_forever, dashboard.serve_forever, runtime.tick, runtime.upload):
                thread = threading.Thread(target=target, daemon=True)
                thread.start()
                threads.append(thread)
            opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
            def get_state():
                with opener.open(base + '/api/state') as response:
                    return json.load(response)
            def post(path, body):
                request = urllib.request.Request(base + path, data=json.dumps(body).encode(),
                    headers={'Content-Type':'application/json','X-RoadTrust-Control':'local-demo'}, method='POST')
                with opener.open(request) as response:
                    return json.load(response)
            def until(predicate):
                end = time.monotonic() + 5
                while time.monotonic() < end:
                    state = get_state()
                    if predicate(state):
                        return state
                    time.sleep(0.05)
                self.fail('Timed out waiting for live state')
            try:
                with opener.open(base) as response:
                    self.assertIn(b'RoadTrust', response.read())
                post('/api/link', {'enabled': False})
                post('/api/scenario', {'name': 'temperature'})
                a = until(lambda s: s['gateway']['pending'] > 0)
                self.assertEqual(a['connection'], 'offline')
                post('/api/link', {'enabled': True})
                b = until(lambda s: s['gateway']['pending'] == 0)
                self.assertGreater(b['receiver']['received_unique'], 0)
                post('/api/scenario', {'name': 'stale'})
                until(lambda s: s['detectors']['D']['state'] == 'uncertain')
            finally:
                runtime.stop.set()
                for server in (dashboard, receiver):
                    server.shutdown()
                    server.server_close()
                for thread in threads:
                    thread.join(timeout=3)
                runtime.gateway.close()
                runtime.receiver.close()

    def test_receiver_rejects_id_collision_with_changed_body(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = Store(Path(tmp) / 'r.db')
            store.receive({'event_id': 'same', 'source': 'generated_can_bytes', 'rule': 'test'})
            with self.assertRaises(ValueError):
                store.receive({'event_id': 'same', 'source': 'generated_can_bytes', 'rule': 'changed'})
            store.close()

@unittest.skipUnless(shutil.which('openssl'), 'OpenSSL required for real TLS tests')
class MutualTLSTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.certs = generate_certs(Path(cls.tmp.name) / 'certs')
        cls.store = Store(Path(cls.tmp.name) / 'receiver.db')
        cls.server = receiver_server(cls.store, 0, cls.certs)
        cls.port = cls.server.server_address[1]
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()
        cls.url = 'https://127.0.0.1:%d/events' % cls.port

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.store.close()
        cls.tmp.cleanup()

    def event(self, name):
        return {'event_id': name, 'source': 'generated_can_bytes'}

    def test_valid_client_gets_ack_and_retry_deduplicates(self):
        context = client_context(self.certs)
        result = send_event(self.url, self.event('tls-valid'), context)
        self.assertEqual(result['ack'], 'tls-valid')
        result = send_event(self.url, self.event('tls-valid'), context)
        self.assertTrue(result['duplicate'])

    def test_missing_client_certificate_is_rejected(self):
        context = ssl.create_default_context(cafile=str(self.certs / 'ca.crt'))
        with self.assertRaises((OSError, urllib.error.URLError)):
            send_event(self.url, self.event('no-certificate'), context)

    def test_untrusted_server_certificate_is_rejected(self):
        context = ssl.create_default_context()
        context.load_cert_chain(str(self.certs / 'client.crt'), str(self.certs / 'client.key'))
        with self.assertRaises((OSError, urllib.error.URLError)):
            send_event(self.url, self.event('untrusted-server'), context)

if __name__ == '__main__':
    unittest.main(verbosity=2)
