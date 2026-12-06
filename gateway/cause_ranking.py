"""Transparent rule-based hypothesis ranking. Scores are ordinal, not probabilities."""
import math
SIGNALS=('speed_kmh','wheel_kmh','accel_mps2','brake','temperature_c')
LABELS={
 'channel_source':('Channel-specific sender interruption','विशिष्ट चैनल के sender में रुकावट'),
 'channel_decode':('Channel-specific decoding/profile problem','विशिष्ट चैनल की decoding/profile समस्या'),
 'common_path':('Shared sender or acquisition interruption','साझा sender या acquisition में रुकावट'),
 'thermal':('Physical temperature elevation','वास्तविक तापमान बढ़ना'),
 'temp_bias':('Temperature sensing/decoding mismatch','तापमान sensing/decoding में अंतर'),
 'speed_report':('Reported-speed channel mismatch','रिपोर्ट की गई गति के चैनल में अंतर'),
 'speed_wheel':('Wheel-speed channel mismatch','पहिए की गति के चैनल में अंतर'),
 'injection':('Deliberate bench signal injection','जानबूझकर दिया गया बेंच सिग्नल')}
CHECKS={
 'sender_omission':('Review the saved sender configuration and per-ID transmission log for deliberate omission.', 'जानबूझकर छोड़े गए ID के लिए सहेजी sender configuration और transmission log जाँचें।', {'omission_confirmed':{'channel_source':3,'channel_decode':-1},'omission_not_configured':{'channel_source':-1}}),
 'bus_capture':('Capture the affected CAN ID independently while other IDs continue.', 'अन्य ID चलते समय प्रभावित CAN ID को स्वतंत्र रूप से capture करें।',
  {'absent_on_bus':{'channel_source':2,'channel_decode':-2},'present_on_bus':{'channel_source':-2,'channel_decode':2}}),
 'sender_capture':('Compare sender transmission and an independent receiver-side CAN capture.', 'sender transmission और स्वतंत्र receiver-side CAN capture की तुलना करें।',
  {'sender_silent':{'common_path':2},'sender_active_bus_missing':{'common_path':2}}),
 'independent_temperature':('Compare a calibrated independent temperature measurement with the reported value.', 'calibrated स्वतंत्र तापमान माप की रिपोर्ट किए गए मान से तुलना करें।',
  {'high_confirmed':{'thermal':3,'temp_bias':-2},'normal_confirmed':{'thermal':-3,'temp_bias':3}}),
 'independent_speed':('Compare independent speed with both speed channels at the event time.', 'इवेंट के समय स्वतंत्र गति की दोनों गति चैनलों से तुलना करें।',
  {'matches_wheel':{'speed_report':3,'speed_wheel':-2},'matches_reported':{'speed_report':-2,'speed_wheel':3}}),
 'sender_configuration':('Inspect the recorded sender configuration for deliberate signal injection.', 'जानबूझकर दिए गए सिग्नल के लिए दर्ज sender configuration जाँचें।',
  {'injection_confirmed':{'injection':4},'injection_excluded':{'injection':-3}})}

def finite(x):return isinstance(x,(int,float)) and not isinstance(x,bool) and math.isfinite(x)

def rank_causes(event):
    values=event.get('signals') or {};ages=event.get('ages_ms') or {}
    fresh=lambda k:finite(values.get(k)) and finite(ages.get(k)) and 0<=ages[k]<=350
    stale=lambda k:finite(ages.get(k)) and ages[k]>350
    rows={}; missing=[]; findings=[]; valid_obs=[]; rejected=[]
    def candidate(k):
        return rows.setdefault(k,dict(id=k,en=LABELS[k][0],hi=LABELS[k][1],score=0,supporting=[],contradictory=[]))
    def evidence(k,delta,text,fields):
        c=candidate(k);c['score']+=delta
        c['supporting' if delta>0 else 'contradictory'].append(dict(text=text,fields=fields,weight=delta))
    rule=event.get('rule','');checks=event.get('coverage_at_alert') or []
    blocked={r.get('signal') for c in checks for r in c.get('reasons',[]) if r.get('code')=='input_unavailable'}
    if rule.startswith('missing_') or rule=='state_inputs_unreliable':
        missing=[k for k in SIGNALS if stale(k) and k in blocked]
        target=rule[8:] if rule.startswith('missing_') else None
        if target and target not in missing:missing=[]
        if missing:
            for k in ('channel_source','channel_decode','common_path'):candidate(k)
            other=[k for k in SIGNALS if k not in missing and fresh(k)]
            if len(missing)==1 and len(other)>=3:
                findings.append('Selective input loss while at least three other channels remain fresh.')
                for k in ('channel_source','channel_decode'):evidence(k,2,findings[-1],['ages_ms','coverage_at_alert'])
                evidence('common_path',-2,'Other fresh channels contradict a complete shared acquisition outage.',['ages_ms'])
            elif len(missing)>=3:
                findings.append('Multiple inputs are unavailable together; exact onset alignment is not established.')
                evidence('common_path',2,findings[-1],['ages_ms','coverage_at_alert'])
            else:findings.append('Input unavailability is recorded, but channel isolation evidence is incomplete.')
    elif rule=='high_temperature' and event.get('rule_version')=='bench-v0.1' and fresh('temperature_c') and values['temperature_c']>105:
        findings.append('Fresh reported temperature exceeds 105 C; physical cause is ambiguous.')
        for k in ('thermal','temp_bias','injection'):candidate(k)
    elif rule=='speed_inconsistency' and event.get('rule_version')=='bench-v0.1' and fresh('speed_kmh') and fresh('wheel_kmh') and any(c.get('id')=='consistency' and c.get('status')=='eligible' for c in checks):
        if abs(values['speed_kmh']-values['wheel_kmh'])>(2 if event.get('state')=='stationary' else 5):
            findings.append('Fresh speed disagreement; these two channels cannot identify which channel is wrong.')
            for k in ('speed_report','speed_wheel','injection'):candidate(k)
    # Added observations are operator-declared measurements, never inferred from a rule name.
    # Event binding and provenance are mandatory; this is not cryptographic verification.
    observations=event.get('diagnostic_observations') or []
    seen={}
    for o in observations:
        if not isinstance(o,dict):rejected.append('Malformed observation');continue
        cid=o.get('check_id');outcome=o.get('outcome')
        if (cid not in CHECKS or outcome not in CHECKS[cid][2] or not event.get('event_id')
            or o.get('event_id')!=event.get('event_id') or o.get('session_id')!=event.get('session_id')
            or not o.get('source') or not o.get('recorded_at')):
            rejected.append('Unbound or unsupported observation');continue
        seen.setdefault(cid,[]).append(o)
    conflict=False
    for cid,os in seen.items():
        if len({o['outcome'] for o in os})>1:
            rejected.append('Conflicting outcomes for '+cid);conflict=True;continue
        o=os[0];effects=CHECKS[cid][2][o['outcome']]
        if not any(k in rows for k in effects):rejected.append('Observation not relevant to supported event');continue
        valid_obs.append(o)
        for k,delta in effects.items():
            if k in rows:evidence(k,delta,'Operator-declared '+cid+': '+o['outcome'],['diagnostic_observations',str(o['source'])])
    ordered=sorted(rows.values(),key=lambda c:(-c['score'],c['id']))
    for c in ordered:c['rank']=1+sum(x['score']>c['score'] for x in ordered)
    top=ordered[0]['score'] if ordered else 0
    tied=[c['id'] for c in ordered if c['score']==top]
    status='ranked_hypotheses' if ordered and top>0 and not conflict else 'insufficient_evidence'
    if conflict:status='insufficient_evidence'
    # Pick a check by how much its possible outcomes could separate current leaders.
    # This is a discrimination heuristic, not expected information gain or learned utility.
    pool=tied if len(tied)>1 else [c['id'] for c in ordered[:2]]
    options=[]
    done={o['check_id'] for o in valid_obs}
    for cid,(en,hi,outcomes) in CHECKS.items():
        if cid in done or not ordered:continue
        if cid in ('bus_capture','sender_omission') and len(missing)!=1:continue
        if cid=='sender_capture' and len(missing)<3:continue
        separation=max((max([eff.get(k,0) for k in pool])-min([eff.get(k,0) for k in pool]) for eff in outcomes.values()),default=0)
        if separation>0:options.append(dict(id=cid,en=en,hi=hi,discrimination_score=separation,outcomes=outcomes))
    options.sort(key=lambda c:(-c['discrimination_score'],c['id']))
    best=options[0] if options else None
    return dict(version='0.8.4',status=status,candidates=ordered,findings=findings,
        top_tied=len(tied)>1,next_check=best,alternative_checks=options[1:],
        accepted_observations=valid_obs,rejected_observations=rejected,
        event_id=event.get('event_id'),session_id=event.get('session_id'),
        notice='Rule-based ordinal scores, not probabilities or confirmed diagnoses. Ties remain explicit. External observations are operator-declared. Bench evaluation does not establish vehicle diagnostic accuracy.')

def ranking_facts(event):
    r=rank_causes(event)
    facts=[dict(id='event.hypothesis.status',en='Hypothesis ranking: '+r['status']+'. '+r['notice'],
        hi='परिकल्पना स्थिति: '+r['status']+'। क्रम नियमों पर आधारित है; यह संभावना या पुष्टि किया गया निदान नहीं है।',source='cause_ranking v0.8.4; saved event only')]
    for c in r['candidates']:
        support='; '.join(e['text'] for e in c['supporting']) or 'No discriminating support recorded'
        contradiction='; '.join(e['text'] for e in c['contradictory']) or 'None recorded; not proof of absence'
        fields=sorted({f for es in (c['supporting'],c['contradictory']) for e in es for f in e['fields']})
        facts.append(dict(id='event.hypothesis.'+c['id'],en=f"Rank {c['rank']} hypothesis: {c['en']}. Ordinal score: {c['score']}. Supporting: {support}. Contradictory: {contradiction}.",
            hi=f"क्रम {c['rank']} परिकल्पना: {c['hi']}। स्कोर: {c['score']}। विस्तृत साक्ष्य (English): {support}. {contradiction}.",source=', '.join(fields) or 'No discriminating measurement; alternative hypothesis'))
    if r['next_check']:
        c=r['next_check'];facts.append(dict(id='event.hypothesis.next',en='Next-best diagnostic check: '+c['en']+' Selected to separate competing hypotheses; no check was executed.',hi='अगली उपयोगी जाँच: '+c['hi']+' कोई जाँच अपने आप नहीं की गई।',source='Explicit hypothesis separation heuristic; investigation guidance'))
    return facts
