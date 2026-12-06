#!/usr/bin/env python3
"""Freeze implementation hashes, then run a separately declared synthetic campaign."""
import argparse,json,time,platform,resource
from pathlib import Path
from experiments import configuration,builtin,CASES,run_experiment,csv_summary

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('action',choices=['freeze','run'])
    p.add_argument('--manifest',type=Path,default=Path('frozen-rules.json'))
    p.add_argument('--output',type=Path,default=Path('campaign'))
    p.add_argument('--seeds',type=int,nargs='+',default=[404,505,606])
    a=p.parse_args()
    if len(set(a.seeds))!=len(a.seeds) or not 1<=len(a.seeds)<=3 or any(s in (11,101,202,303) or not 0<=s<=1000000 for s in a.seeds):p.error('Choose 1–3 distinct campaign seeds, separate from development and original evaluation seeds')
    if a.action=='freeze':
        with a.manifest.open('x') as f:json.dump({'frozen_at_unix':time.time(),'configuration':configuration(),'campaign_seeds':a.seeds,'note':'Prospective hash freeze only. Not proof against earlier tuning; synthetic profile only.'},f,indent=2)
        print('Frozen manifest:',a.manifest);return
    frozen=json.loads(a.manifest.read_text())
    if frozen['configuration']!=configuration():p.error('Implementation differs from frozen manifest; evaluation refused')
    if frozen['campaign_seeds']!=a.seeds:p.error('Seeds differ from frozen campaign')
    a.output.mkdir(parents=True,exist_ok=False)
    started=time.perf_counter();cpu=time.process_time()
    result=run_experiment([builtin(c,s) for s in a.seeds for c in CASES])
    result['campaign']={'frozen_manifest':frozen,'host':platform.platform(),'wall_s':time.perf_counter()-started,'process_cpu_s':time.process_time()-cpu,'peak_rss_kib':resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,'note':'Measurements describe this machine, not necessarily UNO Q. No physical frame-loss claim.'}
    misses=[{'trace_id':r['trace_id'],'variant':v,'family':family,**l} for r in result['runs'] for v in 'ABCD' for family,row in r['variants'][v]['families'].items() for l in row['missed_labels']]
    (a.output/'results.json').write_text(json.dumps(result,indent=2,allow_nan=False))
    (a.output/'summary.csv').write_text(csv_summary(result))
    (a.output/'missed-labels.json').write_text(json.dumps(misses,indent=2))
    lines=['# Measured synthetic campaign','',result['scope'],'','Implementation SHA-256: '+frozen['configuration']['detector_sha256'],'','| Variant | TP | FP | FN | Precision | Recall |','|---|---:|---:|---:|---:|---:|']
    for v,r in result['summary']['consistency'].items():lines.append('| %s | %s | %s | %s | %s | %s |'%(v,r['tp'],r['fp'],r['fn'],r['precision'],r['recall']))
    lines+=['','D missed-label detail is in missed-labels.json. No thresholds were adjusted to these campaign results.','Replay/software timing is distinct from physical bus or network latency.']
    (a.output/'REPORT.md').write_text('\n'.join(lines)+'\n')
    print(json.dumps({'experiment_id':result['experiment_id'],'consistency':result['summary']['consistency'],'artifacts':str(a.output)},indent=2))
if __name__=='__main__':main()
