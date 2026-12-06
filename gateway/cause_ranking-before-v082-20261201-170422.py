"""Deterministic evidence triage; rankings are not probabilities or diagnoses."""
import math

def rank_causes(event):
    values = event.get('signals') or {}
    ages = event.get('ages_ms') or {}
    rule = event.get('rule', '')
    candidates = []
    def fresh(k):
        v, a = values.get(k), ages.get(k)
        return (isinstance(v, (int, float)) and not isinstance(v, bool)
                and math.isfinite(v) and isinstance(a, (int, float))
                and math.isfinite(a) and 0 <= a <= 350)
    def add(code, en, hi, fields):
        candidates.append(dict(id=code, rank=1, tier='supported_condition',
                               en=en, hi=hi, evidence_fields=fields))
    checks = event.get('coverage_at_alert') or []
    blocking = sorted({r['signal'] for c in checks for r in c.get('reasons', [])
                       if r.get('code') == 'input_unavailable' and r.get('signal')})
    if rule == 'high_temperature' and fresh('temperature_c') and values['temperature_c'] > 105:
        add('elevated_reported_temperature',
            'Fresh reported temperature exceeds the synthetic bench threshold.',
            'ताज़ा रिपोर्ट किया गया तापमान सिंथेटिक बेंच सीमा से ऊपर है।',
            ['signals.temperature_c', 'ages_ms.temperature_c'])
        alternatives = ['Physical heating', 'Sensor or decoding bias', 'Synthetic signal injection']
        next_check = 'Compare an independent temperature measurement, raw frame decoding and sender configuration.'
    elif rule == 'speed_inconsistency' and fresh('speed_kmh') and fresh('wheel_kmh'):
        threshold = 2 if event.get('state') == 'stationary' else 5
        eligible = any(c.get('id') == 'consistency' and c.get('status') == 'eligible' for c in checks)
        if eligible and abs(values['speed_kmh'] - values['wheel_kmh']) > threshold:
            add('fresh_speed_disagreement', 'Fresh speed channels disagree while consistency checking is eligible.',
                'संगति जाँच उपलब्ध होने पर ताज़ा गति सिग्नल असहमत हैं।',
                ['signals.speed_kmh', 'signals.wheel_kmh', 'ages_ms', 'coverage_at_alert'])
        alternatives = ['Channel calibration or decoding mismatch', 'Physical wheel slip', 'Synthetic signal injection']
        next_check = 'Compare independent speed, channel calibration and the saved raw frame window.'
    elif rule.startswith('missing_') or rule == 'state_inputs_unreliable':
        target = rule.removeprefix('missing_') if rule.startswith('missing_') else None
        if target and target in blocking:
            add('input_unavailable', f'Coverage records unavailable input: {target}.',
                f'कवरेज में अनुपलब्ध इनपुट दर्ज है: {target}।', ['coverage_at_alert'])
        elif blocking:
            add('state_inputs_unavailable', 'Coverage records inputs unavailable for state evaluation.',
                'अवस्था जाँच के लिए आवश्यक इनपुट अनुपलब्ध हैं।', ['coverage_at_alert'])
        alternatives = ['Sender omission or interruption', 'Acquisition or wiring interruption', 'Decoder/profile mismatch']
        next_check = 'Check per-ID acquisition counters, sender configuration and adapter status; compare another bus capture.'
    else:
        alternatives = []
        next_check = 'Collect fresh signal ages, coverage and an independent measurement before ranking causes.'
    return dict(version='0.8.1', method='deterministic evidence triage',
        status='supported_condition' if candidates else 'insufficient_evidence',
        event_id=event.get('event_id'), session_id=event.get('session_id'),
        candidates=candidates, unranked_physical_alternatives=alternatives,
        next_check=next_check, physical_cause_status='unresolved',
        notice='Ranks describe support for observed conditions, not failure probabilities. Physical alternatives are unranked. Synthetic bench evidence does not validate vehicle diagnosis.')

def ranking_facts(event):
    r = rank_causes(event)
    facts = [dict(id='event.hypothesis.' + c['id'],
        en='Evidence rank 1 (observed condition): ' + c['en'],
        hi='साक्ष्य क्रम 1 (देखी गई स्थिति): ' + c['hi'],
        source=', '.join(c['evidence_fields'])) for c in r['candidates']]
    if r['candidates']:
        facts.append(dict(id='event.hypothesis.next',
            en='Physical cause remains unresolved. Unranked possibilities: ' + '; '.join(r['unranked_physical_alternatives']) + '. Next check: ' + r['next_check'],
            hi='भौतिक कारण अभी अनिश्चित है। आगे की जाँच (English): ' + r['next_check'],
            source='Investigation guidance; not a measured cause'))
    return facts
