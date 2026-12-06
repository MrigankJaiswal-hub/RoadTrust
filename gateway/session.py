"""Replay clock, bounded live history and experiment integration."""
from collections import deque
import math
import json
from pathlib import Path
import threading
import time
import uuid

from core import Detector, Frame, generate
from intelligence import CoverageMonitor, explain_event
from experiments import builtin, validate_trace, trace_hash, run_experiment, CASES

class SessionMixin:
    def init_session(self, data):
        self.data = data
        self.can_input = None
        self.mode = 'generated'
        self.playing = True
        self.speed = 1.0
        self.trace = None
        self.trace_cursor = 0
        self.run_id = str(uuid.uuid4())
        self.active_event_ids = {}
        self.coverage = CoverageMonitor()
        self.history = deque(maxlen=600)
        self.markers = deque(maxlen=100)
        self.delivery_log = deque(maxlen=100)
        self.experiment_lock = threading.Lock()
        self.result = None
        path = data / 'last_experiment.json'
        if path.exists():
            try:
                self.result = json.loads(path.read_text())
            except (ValueError, OSError):
                pass

    def load_trace(self, trace):
        if self.can_input is not None:
            raise ValueError('Stop physical mode before loading replay')
        trace = validate_trace(trace)
        with self.lock:
            self.reset_session('replay')
            self.trace = trace
            self.t = -0.1
            self.playing = False
            self.scenario = trace['trace_id']
            return {'trace_id': trace['trace_id'], 'trace_sha256': trace_hash(trace),
                'frames': len(trace['frames']), 'labels': len(trace['labels'])}

    def reset_session(self, mode='generated'):
        self.mode = mode
        self.detectors = {v: Detector(v) for v in 'ABCD'}
        self.alert_counts = {v: 0 for v in 'ABCD'}
        self.t = 0.0
        self.scenario = 'normal'
        self.scenario_until = 0
        self.trace = None
        self.trace_cursor = 0
        self.history.clear()
        self.markers.clear()
        self.run_id = str(uuid.uuid4())
        self.active_event_ids = {}
        self.coverage = CoverageMonitor()
        self.playing = mode == 'generated'

    def playback(self, action, speed=None):
        if self.mode == 'physical':
            raise ValueError('Physical acquisition cannot be paused or replayed')
        with self.lock:
            if action == 'pause':
                self.playing = False
            elif action == 'play':
                if self.mode == 'replay' and self.t >= math.nextafter(self.trace['duration_s'], 0):
                    raise ValueError('Replay finished. Reload the trace to restart.')
                self.playing = True
            elif action == 'step':
                if self.playing:
                    raise ValueError('Pause playback before stepping')
                self.advance()
            elif action == 'speed':
                if speed not in (0.25, 0.5, 1, 2, 4):
                    raise ValueError('Speed must be 0.25, 0.5, 1, 2 or 4')
                self.speed = speed
            else:
                raise ValueError('Unknown playback action')

    def advance(self):
        # Called with runtime lock held. Replay always advances 100 ms of trace time.
        t = round(self.t + 0.1, 6)
        if self.mode == 'physical':
            t = time.monotonic() - self.can_started
            frames = []
            for _ in range(2000):
                try:
                    frames.append(self.can_queue.get_nowait())
                except __import__('queue').Empty:
                    break
            clock = t
        elif self.mode == 'replay':
            end = math.nextafter(self.trace['duration_s'], 0)
            if self.t >= end:
                self.playing = False
                return
            t = min(t, end)
            frames = []
            rows = self.trace['frames']
            while self.trace_cursor < len(rows) and rows[self.trace_cursor]['timestamp'] <= t:
                row = rows[self.trace_cursor]
                frames.append(Frame(row['timestamp'], row['arbitration_id'], bytes.fromhex(row['data_hex'])))
                self.trace_cursor += 1
            clock = t
        else:
            if self.scenario_until and t >= self.scenario_until:
                self.scenario, self.scenario_until = 'normal', 0
            frames = generate(t, self.scenario)
            clock = t + 0.021
        self.t = t
        for variant, detector in self.detectors.items():
            events = detector.step(frames, clock)
            self.alert_counts[variant] += len(events)
            if variant == 'D':
                self.coverage.sample(detector, t)
                self.active_event_ids = {rule: eid for rule, eid in self.active_event_ids.items() if rule in detector.conditions}
                for event in events:
                    self.active_event_ids[event['rule']] = event['event_id']
                    event['source'] = ('physical_can_bench' if self.mode == 'physical' else
                        'replayed_trace' if self.mode == 'replay' else 'generated_can_bytes')
                    event['created_at_unix'] = time.time()
                    event['session_id'] = self.run_id
                    event['trace_id'] = self.trace['trace_id'] if self.trace else None
                    event['trace_sha256'] = trace_hash(self.trace) if self.trace else None
                    event['coverage_at_alert'] = self.coverage.snapshot()['checks']
                    event['decision_timeline'] = explain_event(event)['timeline']
                    kept = self.gateway.add(event)
                    self.markers.append({'t': event['sim_time'], 'rule': event['rule'], 'event_id': event['event_id']})
                    self.delivery_log.append({'time': time.time(), 'event_id': event['event_id'],
                        'status': 'persisted' if kept else 'discarded_capacity'})
        detector = self.detectors['D']
        ages = {name: round(max(0, clock - stamp) * 1000) for name, stamp in detector.last.items()}
        self.history.append({'t': round(t, 3), 'signals': dict(detector.values),
            'ages_ms': ages, 'state': detector.state})
        if self.mode == 'replay' and t >= math.nextafter(self.trace['duration_s'], 0):
            self.playing = False

    def tick(self):
        while not self.stop.is_set():
            started = time.perf_counter()
            with self.lock:
                if self.playing:
                    self.advance()
                    self.processing_ms = round((time.perf_counter() - started) * 1000, 3)
                speed = self.speed
            self.stop.wait(max(.01, .1 / speed - (time.perf_counter() - started)))

    def extend_snapshot(self, result):
        detector = self.detectors['D']
        result.update({'coverage': self.coverage.snapshot(), 'mode': self.mode, 'playing': self.playing, 'speed': self.speed,
            'session_id': self.run_id, 'active_event_ids': dict(self.active_event_ids), 'history': list(self.history), 'markers': list(self.markers),
            'ages_ms': {name: round(max(0, detector.now - stamp) * 1000) for name, stamp in detector.last.items()},
            'delivery_log': list(self.delivery_log), 'experiment_ready': self.result is not None,
            'trace_progress': {'frames_consumed': self.trace_cursor, 'total_frames': len(self.trace['frames']) if self.trace else 0},
            'trace': {k: v for k, v in self.trace.items() if k != 'frames'} if self.trace else None})
        if self.can_input is not None:
            result['can'] = dict(self.can_health)
            result['can']['serial_invalid'] = self.can_input.parser.invalid
            last_rx = result['can'].pop('last_rx_monotonic', None)
            result['can']['last_rx_age_ms'] = round(max(0, time.monotonic() - last_rx) * 1000) if last_rx is not None else None
            if not result['can'].get('error') and last_rx is not None:
                result['can']['status'] = 'receiving' if result['can']['last_rx_age_ms'] <= 350 else 'stale'
        result['source'] = 'Replayed trace (uploader-declared origin)' if self.mode == 'replay' else 'Generated bench signals'
        if self.mode == 'physical':
            result['source'] = 'Physical CAN / synthetic bench profile'
        return result

    def experiment(self, suite=False):
        if not self.experiment_lock.acquire(blocking=False):
            raise ValueError('An experiment is already running')
        try:
            if suite:
                traces = [builtin(c, seed) for seed in (101, 202, 303) for c in CASES]
            else:
                with self.lock:
                    if self.trace is None:
                        raise ValueError('Load a labelled trace first, or run the reserved-seed suite')
                    traces = [self.trace]
            result = run_experiment(traces)
            temporary = self.data / 'last_experiment.tmp'
            temporary.write_text(json.dumps(result, allow_nan=False))
            temporary.replace(self.data / 'last_experiment.json')
            with self.lock:
                self.result = result
            return result
        finally:
            self.experiment_lock.release()
