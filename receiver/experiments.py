"""Labelled bench traces and explicit event-level evaluation. No vehicle mappings."""
import csv
import hashlib
import io
import json
import math
from pathlib import Path
import random
import statistics
import time

from core import Detector, Frame, PROFILE, generate, encode

PROFILE_ID = 'roadtrust-bench-v0.1'
CASES = ('normal', 'temperature', 'rate', 'inconsistent', 'stationary_mismatch', 'stale', 'stale_inconsistent', 'contradictory')
FAMILIES = {'high_temperature': 'diagnostic', 'speed_inconsistency': 'consistency',
            'state_inputs_unreliable': 'quality'}
for _, (name, _, _) in PROFILE.items():
    FAMILIES['missing_' + name] = 'timing'
    FAMILIES['rate_' + name] = 'timing'

def finite(value):
    return type(value) in (int, float) and math.isfinite(value)

def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':'), allow_nan=False).encode()

def digest(value):
    return hashlib.sha256(canonical(value)).hexdigest()

def builtin(case='inconsistent', seed=101, split='evaluation'):
    if case not in CASES or type(seed) is not int or not 0 <= seed <= 1_000_000:
        raise ValueError('Invalid case or seed')
    rng = random.Random(seed)
    phase = rng.choice([0, 3, 7, 12])
    # Different anomaly windows across complete journeys. Thresholds remain fixed.
    start = rng.choice([12, 13, 14])
    stop = start + 8
    if case == 'stationary_mismatch':
        # Controlled sensitivity check: a 3 km/h disagreement below B's 5 km/h
        # rule, while independent supporting signals describe stationarity.
        phase = (40 - start) % 40
        stop = start + 3
    frames, labels = [], []
    duration = 60.0
    for i in range(600):
        t = round(i * 0.1, 6)
        active = start <= t < stop
        selected = case if active else 'normal'
        simple = selected if selected in ('normal', 'temperature', 'rate', 'inconsistent', 'stale') else 'normal'
        base = generate(t + phase, simple)
        batch = [Frame(round(f.timestamp - phase, 6), f.arbitration_id, f.data) for f in base]
        if selected == 'stationary_mismatch':
            batch = [f for f in batch if f.arbitration_id != 0x100]
            batch.append(encode('speed_kmh', 3, t))
        if selected == 'stale_inconsistent':
            batch = [f for f in batch if f.arbitration_id not in (0x100, 0x101)]
            original = next(f for f in base if f.arbitration_id == 0x100)
            value = int.from_bytes(original.data, 'little') * 0.01
            batch.append(encode('speed_kmh', value + 25, t))
        if selected == 'contradictory':
            batch = [f for f in batch if f.arbitration_id not in (0x102, 0x103)]
            batch += [encode('accel_mps2', 1.0, t), encode('brake', 1, t)]
        for f in sorted(batch, key=lambda f: f.timestamp):
            frames.append({'timestamp': f.timestamp, 'arbitration_id': f.arbitration_id, 'data_hex': f.data.hex()})
    rules = {
        'normal': [], 'temperature': ['high_temperature'], 'rate': ['rate_speed_kmh'],
        'inconsistent': ['speed_inconsistency'],
        'stationary_mismatch': ['speed_inconsistency'],
        'stale': ['missing_wheel_kmh', 'state_inputs_unreliable'],
        'stale_inconsistent': ['missing_wheel_kmh', 'state_inputs_unreliable', 'speed_inconsistency'],
        'contradictory': ['state_inputs_unreliable'],
    }[case]
    for rule in rules:
        # Staleness ends at the first resumed frame. Other conditions are injected directly.
        labels.append({'rule': rule, 'start': start, 'end': stop})
    return validate_trace({'schema_version': 1, 'profile': PROFILE_ID,
        'trace_id': '%s-seed-%d' % (case, seed), 'source': 'generated',
        'split': split, 'seed': seed, 'duration_s': duration, 'frames': frames,
        'labels': labels, 'notes': 'Fictional bench signals. Reserved seed is not evidence of real-world generalisation.'})

def validate_trace(value):
    if not isinstance(value, dict) or value.get('profile') != PROFILE_ID:
        raise ValueError('Trace must declare profile ' + PROFILE_ID)
    if value.get('schema_version') != 1:
        raise ValueError('Unsupported trace schema')
    if value.get('source') not in ('generated', 'captured'):
        raise ValueError('Trace source must be generated or captured (uploader assertion)')
    if value.get('split') not in ('development', 'evaluation', 'unassigned'):
        raise ValueError('Declare development, evaluation or unassigned split')
    duration = value.get('duration_s')
    if not finite(duration) or not 1 <= duration <= 1800:
        raise ValueError('Duration must be 1–1800 seconds')
    trace_id = value.get('trace_id')
    if not isinstance(trace_id, str) or not 1 <= len(trace_id) <= 120:
        raise ValueError('Trace ID required (maximum 120 characters)')
    rows = value.get('frames')
    if not isinstance(rows, list) or not 1 <= len(rows) <= 50000:
        raise ValueError('Trace must contain 1–50000 frames')
    clean, previous = [], -1
    for index, row in enumerate(rows):
        if not isinstance(row, dict):
            raise ValueError('Frame must be an object')
        stamp, can_id, payload = row.get('timestamp'), row.get('arbitration_id'), row.get('data_hex')
        if not finite(stamp) or not 0 <= stamp < duration or stamp < previous:
            raise ValueError('Frame timestamps must be ordered and within trace duration (row %d)' % index)
        if type(can_id) is not int or can_id not in PROFILE:
            raise ValueError('Unknown CAN ID for this profile')
        if not isinstance(payload, str) or len(payload) > 16:
            raise ValueError('Invalid CAN payload')
        try:
            decoded = bytes.fromhex(payload)
        except ValueError as error:
            raise ValueError('Invalid hexadecimal payload') from error
        import struct
        if len(decoded) != struct.calcsize(PROFILE[can_id][1]):
            raise ValueError('Payload length does not match signal profile')
        clean.append({'timestamp': float(stamp), 'arbitration_id': can_id, 'data_hex': decoded.hex()})
        previous = stamp
    raw_labels = value.get('labels')
    if not isinstance(raw_labels, list) or len(raw_labels) > 1000:
        raise ValueError('Labels list required (can be empty for a declared normal trace)')
    labels = []
    for label in raw_labels:
        if not isinstance(label, dict):
            raise ValueError('Label must be an object')
        rule, start, end = label.get('rule'), label.get('start'), label.get('end')
        if rule not in FAMILIES or not finite(start) or not finite(end) or not 0 <= start < end <= duration:
            raise ValueError('Invalid label rule or interval')
        if any(l['rule'] == rule and max(start, l['start']) < min(end, l['end']) for l in labels):
            raise ValueError('Intervals for the same rule must not overlap')
        labels.append({'rule': rule, 'start': float(start), 'end': float(end)})
    return {'schema_version': 1, 'profile': PROFILE_ID, 'trace_id': trace_id,
        'source': value['source'], 'split': value['split'], 'duration_s': float(duration),
        'frames': clean, 'labels': sorted(labels, key=lambda l: (l['start'], l['rule'])),
        'notes': str(value.get('notes', ''))[:500]}

def trace_hash(trace):
    # Includes labels and profile, so altered ground truth changes experiment identity.
    return digest(trace)

def ticks(trace):
    cursor = 0
    rows = trace['frames']
    # No invented EOF tail. Time checks continue through declared silent intervals.
    clocks = [round(i * 0.1, 6) for i in range(math.ceil(trace['duration_s'] * 10))]
    # Process fractional final frames and the declared silent end, without an EOF tail.
    clocks.append(math.nextafter(trace['duration_s'], 0))
    for t in clocks:
        batch = []
        while cursor < len(rows) and rows[cursor]['timestamp'] <= t:
            row = rows[cursor]
            batch.append(Frame(row['timestamp'], row['arbitration_id'], bytes.fromhex(row['data_hex'])))
            cursor += 1
        yield t, batch

def union_length(labels, duration):
    intervals = sorted((max(0, l['start']), min(duration, l['end'])) for l in labels)
    length, end = 0.0, 0.0
    for start, stop in intervals:
        if stop > end:
            length += stop - max(start, end)
            end = stop
    return length

def percentile(values, fraction):
    if not values:
        return None
    vals = sorted(values)
    return vals[max(0, math.ceil(fraction * len(vals)) - 1)]

def score(events, labels, duration, global_labels=None):
    """One alert to one SAME-RULE interval, onset inside [start,end).

    Extra alerts count as FP. No detection grace beyond label end. FN includes
    labelled episodes the variant cannot detect. No true-negative/accuracy claim.
    """
    used, details, latencies = set(), [], []
    normal_fp = 0
    global_labels = labels if global_labels is None else global_labels
    for event in sorted(events, key=lambda e: e['sim_time']):
        t = event['sim_time']
        match = next((i for i, label in enumerate(labels) if i not in used
            and label['rule'] == event['rule'] and label['start'] <= t < label['end']), None)
        if match is not None:
            used.add(match)
            delay = t - labels[match]['start']
            latencies.append(delay)
            details.append({'rule': event['rule'], 'time': t, 'match': 'TP', 'onset_latency_s': round(delay, 4)})
        else:
            details.append({'rule': event['rule'], 'time': t, 'match': 'FP'})
            if not any(l['start'] <= t < l['end'] for l in global_labels):
                normal_fp += 1
    tp, fp, fn = len(used), len(events) - len(used), len(labels) - len(used)
    normal_s = max(0, duration - union_length(global_labels, duration))
    return {'tp': tp, 'fp': fp, 'fn': fn, 'precision': tp / (tp + fp) if tp + fp else None,
        'recall': tp / (tp + fn) if tp + fn else None,
        'false_alerts_in_normal': normal_fp, 'normal_duration_s': normal_s,
        'false_alerts_per_normal_hour': normal_fp * 3600 / normal_s if normal_s else None,
        'latency_median_s': statistics.median(latencies) if latencies else None,
        'latency_p95_s': percentile(latencies, 0.95), 'latencies_s': latencies,
        'matches': details, 'missed_labels': [dict(l) for i, l in enumerate(labels) if i not in used]}

def configuration():
    # Fingerprint actual detector implementation rather than an unbound UI setting.
    return {'rule_version': 'bench-v0.1', 'detector_sha256': hashlib.sha256(
        (Path(__file__).parent / 'core.py').read_bytes()).hexdigest(),
        'evaluation_sha256': hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        'sample_clock_ms': 100, 'matching': 'same rule, one-to-one, onset inside labelled interval; no grace',
        'thresholds': {'freshness_ms': 350, 'rule_persistence_ms': 400,
            'state_persistence_ms': 300, 'fixed_mismatch_kmh': 5,
            'stationary_mismatch_kmh': 2, 'temperature_c': 105}}

def evaluate(trace):
    trace = validate_trace(trace)
    detectors = {v: Detector(v) for v in 'ABCD'}
    collected = {v: [] for v in detectors}
    timing = {v: [] for v in detectors}
    uncertain = {v: 0 for v in detectors}
    state_samples = {v: [] for v in detectors}
    tick_count = 0
    for now, frames in ticks(trace):
        tick_count += 1
        for variant, detector in detectors.items():
            started = time.perf_counter()
            events = detector.step(frames, now)
            timing[variant].append((time.perf_counter() - started) * 1000)
            uncertain[variant] += detector.state == 'uncertain'
            state_samples[variant].append((now, detector.state))
            for event in events:
                event.pop('event_id', None)  # Event IDs are random, irrelevant to comparison.
                event.pop('evidence_frames', None)
                collected[variant].append(event)
    result = {}
    for variant in detectors:
        by_family = {}
        for family in ('consistency', 'timing', 'diagnostic', 'quality'):
            labels = [l for l in trace['labels'] if FAMILIES[l['rule']] == family]
            events = [e for e in collected[variant] if e['family'] == family]
            by_family[family] = score(events, labels, trace['duration_s'], trace['labels'])
        for family_score in by_family.values():
            for label in family_score['missed_labels']:
                samples = [state for clock, state in state_samples[variant] if label['start'] <= clock < label['end']]
                label['uncertain_fraction'] = sum(state == 'uncertain' for state in samples) / len(samples) if samples else None
        result[variant] = {'all_families': score(collected[variant], trace['labels'], trace['duration_s']),
            'families': by_family, 'uncertain_fraction': uncertain[variant] / tick_count,
            'step_wall_p95_ms': percentile(timing[variant], .95),
            'frames_processed': detectors[variant].frames_received,
            'malformed': detectors[variant].malformed, 'events': collected[variant]}
    return {'trace_id': trace['trace_id'], 'trace_sha256': trace_hash(trace),
        'source': trace['source'], 'split': trace['split'], 'duration_s': trace['duration_s'],
        'label_count': len(trace['labels']), 'variants': result}

def aggregate(runs, family='consistency'):
    output = {}
    for variant in 'ABCD':
        rows = [r['variants'][variant]['families'][family] for r in runs]
        tp, fp, fn = (sum(r[k] for r in rows) for k in ('tp', 'fp', 'fn'))
        normal_s = sum(r['normal_duration_s'] for r in rows)
        normal_fp = sum(r['false_alerts_in_normal'] for r in rows)
        latency = [v for r in rows for v in r['latencies_s']]
        total_duration = sum(r['duration_s'] for r in runs)
        output[variant] = {'tp': tp, 'fp': fp, 'fn': fn,
            'precision': tp / (tp + fp) if tp + fp else None,
            'recall': tp / (tp + fn) if tp + fn else None,
            'false_alerts_in_normal': normal_fp, 'normal_duration_s': normal_s,
            'false_alerts_per_normal_hour': normal_fp * 3600 / normal_s if normal_s else None,
            'latency_p95_s': percentile(latency, .95),
            'uncertain_fraction': sum(r['variants'][variant]['uncertain_fraction'] * r['duration_s'] for r in runs) / total_duration,
            'step_wall_p95_ms': max(r['variants'][variant]['step_wall_p95_ms'] for r in runs)}
    return output

def run_experiment(traces):
    if not 1 <= len(traces) <= 30:
        raise ValueError('Use 1–30 traces per experiment')
    config = configuration()
    runs = [evaluate(trace) for trace in traces]
    return {'schema_version': 1, 'experiment_id': digest({'traces': [r['trace_sha256'] for r in runs], 'configuration': config})[:20],
        'created_at_unix': time.time(), 'configuration': config, 'runs': runs,
        'summary': {family: aggregate(runs, family) for family in ('consistency', 'timing', 'diagnostic', 'quality')},
        'scope': 'Synthetic/profile-specific software evaluation. No physical CAN or field performance claim.',
        'split_note': 'Split metadata is declared, not proof against prior tuning. Built-in evaluation seeds: 101, 202, 303. Development seed: 11.',
        'metric_note': 'Event-level matching. FP/hour counts unmatched events only during globally unlabelled time. Other unmatched events still count in precision. N/A means undefined. Wall time is this host, not Uno Q or end-to-end latency.'}

def csv_summary(result):
    out = io.StringIO()
    fields = ['family', 'variant', 'tp', 'fp', 'fn', 'precision', 'recall', 'false_alerts_in_normal',
        'normal_duration_s', 'false_alerts_per_normal_hour', 'latency_p95_s', 'uncertain_fraction', 'step_wall_p95_ms']
    writer = csv.DictWriter(out, fieldnames=fields)
    writer.writeheader()
    for family, variants in result['summary'].items():
        for variant, values in variants.items():
            writer.writerow({'family': family, 'variant': variant, **values})
    return out.getvalue()

if __name__ == '__main__':
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--trace', type=Path)
    parser.add_argument('--output', type=Path, default=Path('experiment.json'))
    parser.add_argument('--example', type=Path, help='Write example labelled trace and exit')
    args = parser.parse_args()
    if args.example:
        args.example.write_text(json.dumps(builtin(), indent=2))
    else:
        traces = [validate_trace(json.loads(args.trace.read_text()))] if args.trace else [builtin(c, s) for s in (101, 202, 303) for c in CASES]
        result = run_experiment(traces)
        args.output.write_text(json.dumps(result, indent=2, allow_nan=False))
        args.output.with_suffix('.csv').write_text(csv_summary(result))
        print(json.dumps({'experiment_id': result['experiment_id'], 'journeys': len(traces), 'consistency': result['summary']['consistency']}, indent=2))
