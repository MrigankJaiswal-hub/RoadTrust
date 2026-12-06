"""Metric contracts, replay boundaries and dashboard integration."""
import copy
import json
from pathlib import Path
import tempfile
import threading
import unittest
import urllib.request
import urllib.error

from app import Runtime, dashboard_server
from experiments import builtin, validate_trace, ticks, score, evaluate, run_experiment, csv_summary, trace_hash

class MetricTests(unittest.TestCase):
    def test_one_to_one_same_rule_matching_and_misses(self):
        labels=[{'rule':'speed_inconsistency','start':2,'end':5},{'rule':'high_temperature','start':6,'end':8}]
        events=[{'rule':'speed_inconsistency','sim_time':2.4},{'rule':'speed_inconsistency','sim_time':3},
                {'rule':'high_temperature','sim_time':9}]
        r=score(events,labels,10)
        self.assertEqual((r['tp'],r['fp'],r['fn']),(1,2,1))
        self.assertAlmostEqual(r['latency_median_s'],.4)
        self.assertEqual(r['false_alerts_in_normal'],1)
        self.assertEqual(r['normal_duration_s'],5)
        self.assertEqual(r['false_alerts_per_normal_hour'],720)

    def test_no_alerts_and_no_labels_are_undefined_not_perfect(self):
        r=score([],[],60)
        self.assertIsNone(r['precision']);self.assertIsNone(r['recall'])
        self.assertEqual(r['false_alerts_per_normal_hour'],0)

    def test_end_boundary_has_no_grace(self):
        r=score([{'rule':'speed_inconsistency','sim_time':5}],
            [{'rule':'speed_inconsistency','start':2,'end':5}],10)
        self.assertEqual((r['tp'],r['fp'],r['fn']),(0,1,1))

    def test_combined_staleness_exposes_fallback_miss(self):
        trace=builtin('stale_inconsistent');r=evaluate(trace)
        d=r['variants']['D'];b=r['variants']['B']
        self.assertEqual(d['families']['consistency']['fn'],1)
        self.assertEqual(b['families']['consistency']['tp'],1)
        self.assertEqual(d['families']['quality']['tp'],1)
        self.assertEqual({r['variants'][v]['frames_processed'] for v in 'ABCD'},{len(trace['frames'])})

    def test_normal_trace_has_no_false_alerts(self):
        r=evaluate(builtin('normal'))
        for v in 'ABCD':self.assertEqual(r['variants'][v]['all_families']['fp'],0)

    def test_stationary_threshold_is_separate_from_uncertainty(self):
        r=evaluate(builtin('stationary_mismatch'))['variants']
        self.assertEqual(r['B']['families']['consistency']['fn'],1)
        for v in 'CD':self.assertEqual(r[v]['families']['consistency']['tp'],1)

    def test_hash_changes_with_ground_truth(self):
        a=builtin();b=copy.deepcopy(a);b['labels'][0]['start']+=1
        self.assertNotEqual(trace_hash(a),trace_hash(b))
        x=run_experiment([a]);y=run_experiment([a])
        self.assertEqual(x['experiment_id'],y['experiment_id'])
        self.assertIn('consistency,B,',csv_summary(x))

    def test_validation_rejects_bad_profile_order_payload_and_labels(self):
        original=builtin()
        mutations=[lambda x:x.update(profile='vehicle-unknown'),lambda x:x['frames'][0].update(data_hex='zz'),
            lambda x:x['frames'][0].update(timestamp=float('nan')),
            lambda x:x['frames'][1].update(timestamp=-1),
            lambda x:x['labels'].append(dict(x['labels'][0]))]
        for mutate in mutations:
            t=copy.deepcopy(original);mutate(t)
            with self.assertRaises(ValueError):validate_trace(t)

    def test_final_fractional_frame_consumed_without_eof_tail(self):
        t=builtin('normal');t['duration_s']=1;t['frames']=[t['frames'][0],dict(t['frames'][0],timestamp=.999)];t['labels']=[]
        batches=list(ticks(validate_trace(t)))
        self.assertEqual(sum(len(rows) for _,rows in batches),2)
        self.assertLess(batches[-1][0],1)
        self.assertGreater(batches[-1][0],.999)

class ReplayAPITests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.rt=Runtime(Path(self.tmp.name),1)
        self.server=dashboard_server(self.rt,0)
        self.thread=threading.Thread(target=self.server.serve_forever,daemon=True);self.thread.start()
        self.base='http://127.0.0.1:'+str(self.server.server_address[1])
    def tearDown(self):
        self.server.shutdown();self.server.server_close();self.thread.join()
        self.rt.gateway.db.close();self.rt.receiver.db.close();self.tmp.cleanup()
    def get(self,path):
        with urllib.request.urlopen(self.base+path) as r:return r.read()
    def post(self,path,body):
        request=urllib.request.Request(self.base+path,data=json.dumps(body).encode(),headers={
            'Content-Type':'application/json','X-RoadTrust-Control':'local-demo'})
        with urllib.request.urlopen(request) as r:return json.loads(r.read())
    def test_load_pause_step_and_independent_evaluation(self):
        self.post('/api/trace/load',{'case':'inconsistent','seed':101,'split':'evaluation'})
        self.assertFalse(self.rt.playing);self.assertEqual(self.rt.t,-.1)
        self.post('/api/playback',{'action':'step'});self.assertEqual(self.rt.t,0)
        self.post('/api/playback',{'action':'play'})
        with self.assertRaises(urllib.error.HTTPError):self.post('/api/playback',{'action':'step'})
        self.post('/api/playback',{'action':'pause'})
        clock=self.rt.t;result=self.post('/api/experiment',{'scope':'selected'})
        self.assertEqual(self.rt.t,clock)
        self.assertEqual(result['summary']['consistency']['D']['tp'],1)
        self.assertEqual(json.loads(self.get('/api/experiment/latest'))['experiment_id'],result['experiment_id'])
        self.assertIn(b'consistency,D,',self.get('/api/export/results.csv'))
        self.assertTrue((Path(self.tmp.name)/'last_experiment.json').exists())
    def test_static_assets_and_physical_mode_unavailable(self):
        self.assertIn(b'Event explorer',self.get('/legacy'))
        self.assertIn(b'RoadTrust',self.get('/'))
        self.assertIn(b'drawChart',self.get('/console.js'))
        self.assertIn(b'@media',self.get('/styles.css'))
        self.assertTrue(self.get('/assets/roadtrust-logo.png').startswith(b'\x89PNG'))
        for path in ('/assets/../../core.py', '/assets/does-not-exist.png'):
            with self.assertRaises(urllib.error.HTTPError) as error:self.get(path)
            self.assertEqual(error.exception.code,404)
        with self.assertRaises(urllib.error.HTTPError):self.post('/api/mode',{'mode':'physical'})
    def test_final_frame_and_no_double_advance_after_end(self):
        trace=builtin('normal');trace.update(duration_s=1,labels=[],frames=[dict(trace['frames'][0],timestamp=.999)])
        self.post('/api/trace/upload',{'trace':trace})
        for _ in range(12):self.rt.playback('step')
        self.assertEqual(self.rt.trace_cursor,1)
        self.assertEqual(self.rt.detectors['D'].frames_received,1)
        self.assertFalse(self.rt.playing)
        with self.assertRaises(ValueError):self.rt.playback('play')
    def test_event_export_preserves_full_evidence(self):
        self.rt.load_trace(builtin('inconsistent'))
        for _ in range(250):self.rt.playback('step')
        event=self.rt.gateway.recent()[0]
        full=json.loads(self.get('/api/event?id='+event['event_id']))
        self.assertTrue(full['evidence_frames'])
        self.assertEqual(full['source'],'replayed_trace')
        self.assertEqual(full['trace_sha256'],trace_hash(self.rt.trace))
        self.assertIn(full['event_id'].encode(),self.get('/api/export/events'))

if __name__=='__main__':unittest.main()
