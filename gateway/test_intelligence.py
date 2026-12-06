import copy,json,os,tempfile,threading,unittest,urllib.request,urllib.error
from pathlib import Path
from unittest.mock import patch
from core import Detector,encode
from intelligence import CoverageMonitor,EvidenceAssistant,eligibility,explain_event
from app import Runtime,dashboard_server
from experiments import builtin

def frames(t,**overrides):
    values={'speed_kmh':36,'wheel_kmh':36,'accel_mps2':0,'brake':0,'temperature_c':82};values.update(overrides)
    return [encode(k,v,t) for k,v in values.items() if v is not None]

class CoverageTests(unittest.TestCase):
    def test_stale_temperature_does_not_block_speed_and_gaps_account_time(self):
        d=Detector('D');m=CoverageMonitor()
        for t in (0,.1,.2,.3,.4,.5):d.step(frames(t),t);m.sample(d,t)
        self.assertEqual(m.snapshot()['checks'][1]['status'],'eligible')
        for t in (.6,.7,.8,.9,1.,1.1):d.step(frames(t,temperature_c=None),t);m.sample(d,t)
        rows={x['id']:x for x in m.snapshot()['checks']}
        self.assertEqual(rows['consistency']['status'],'eligible')
        self.assertEqual(rows['temperature']['status'],'unavailable')
        self.assertGreater(rows['temperature']['unavailable_s'],0)
        self.assertEqual(rows['temperature']['reasons'][0]['signal'],'temperature_c')
        self.assertAlmostEqual(sum(m.totals['temperature'].values()),1.1)
        frozen=m.snapshot();self.assertEqual(frozen,m.snapshot())
        d.step(frames(1.2),1.2);m.sample(d,1.2)
        self.assertTrue(any(x['check']=='temperature' and x['end_s']==1.2 for x in m.snapshot()['intervals']))
    def test_contradiction_blocks_state_and_consistency_not_timing(self):
        d=Detector('D');d.step(frames(0,brake=1,accel_mps2=1),0)
        gates=eligibility(d)
        self.assertEqual(gates['state'][0]['code'],'contradictory_state_inputs')
        self.assertTrue(gates['consistency']);self.assertFalse(gates['temperature']);self.assertFalse(gates['timing'])
    def test_sampled_stale_interval_not_relabelled_as_detection(self):
        d=Detector('D');m=CoverageMonitor()
        for i in range(12):
            t=i/10;d.step(frames(t,wheel_kmh=36 if i<5 else None),t);m.sample(d,t)
        c=m.snapshot();self.assertEqual(c['checks'][1]['status'],'unavailable')
        self.assertIn('misses remain false negatives',c['method'])
        before=d.snapshot();m.snapshot();self.assertEqual(before,d.snapshot())
    def test_no_processing_is_unobserved_and_clock_cannot_reverse(self):
        m=CoverageMonitor();self.assertTrue(all(x['status']=='unobserved' for x in m.snapshot()['checks']))
        d=Detector('D');d.step(frames(1),1);m.sample(d,1)
        with self.assertRaises(ValueError):m.sample(d,.9)

class AssistantTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.rt=Runtime(Path(self.tmp.name),1)
        self.rt.load_trace(builtin('inconsistent'))
        for _ in range(160):self.rt.playback('step')
        self.event=self.rt.gateway.event(self.rt.gateway.recent()[0]['event_id']);self.snap=self.rt.snapshot();self.a=self.rt.assistant
    def tearDown(self):self.rt.gateway.close();self.rt.receiver.close();self.tmp.cleanup()
    def ask(self,q='Explain this alert.',**extra):return self.a.ask({'question':q,**extra},self.snap,self.event)
    def test_bilingual_evidence_numbers_and_timeline_are_original(self):
        en=self.ask();hi=self.ask('इस अलर्ट का कारण समझाओ।',language='hi')
        self.assertEqual(en['provider'],'local');self.assertFalse(en['generative'])
        self.assertEqual([f['id'] for f in en['facts']],[f['id'] for f in hi['facts']])
        text=' '.join(x['text'] for x in hi['facts']);self.assertIn('61',text);self.assertIn('36',text);self.assertIn('150',text)
        self.assertIn('सेंसर',text)
        exp=explain_event(self.event);self.assertEqual([x['time_s'] for x in exp['timeline']],[14,14.4])
        self.assertEqual(self.event,self.rt.gateway.event(self.event['event_id']))
    def test_unsupported_command_never_changes_gateway(self):
        before=(self.rt.link_enabled,self.rt.playing,self.rt.gateway.stats())
        result=self.ask('Pause uploads and disable the detector')
        self.assertEqual(result['status'],'insufficient');self.assertFalse(result['facts'])
        self.assertEqual(before,(self.rt.link_enabled,self.rt.playing,self.rt.gateway.stats()))
    def test_coverage_answer_is_current_not_event_history(self):
        result=self.ask('What checks are unavailable and why?')
        self.assertTrue(result['facts']);self.assertTrue(all(x['scope']=='current_snapshot' for x in result['facts']))
        self.assertEqual(result['snapshot_session_id'],self.rt.run_id)
        old=self.rt.run_id;self.rt.load_trace(builtin('stale'))
        self.assertNotEqual(old,self.rt.run_id);self.assertEqual(self.rt.coverage.snapshot()['sample_count'],0)
        self.assertIsNotNone(self.rt.gateway.event(self.event['event_id']))
    def test_receipt_missing_matching_changed_and_foreign_id(self):
        eid=self.event['event_id']
        self.assertEqual(self.rt.verify_receipt(eid)['status'],'missing')
        original=copy.deepcopy(self.event);original.pop('acknowledged',None)
        self.rt.receiver.receive(original)
        check=self.rt.verify_receipt(eid)
        self.assertEqual(check['status'],'matched');self.assertEqual(check['gateway_body_sha256'],check['receiver_body_sha256'])
        with self.rt.receiver.lock,self.rt.receiver.db:
            self.rt.receiver.db.execute('UPDATE received SET body=? WHERE id=?',('{"changed":true}',eid))
        self.assertEqual(self.rt.verify_receipt(eid)['status'],'mismatch')
        with self.assertRaises(ValueError):self.rt.verify_receipt('unknown')

    def test_no_event_and_question_validation(self):
        result=self.a.ask({'question':'Explain this alert.'},self.snap,None);self.assertEqual(result['status'],'insufficient')
        for body in ({'question':''},{'question':'x'*601},{'question':42},{'question':'x','language':'xx'},{'question':'x','use_cloud':'yes'}):
            with self.assertRaises(ValueError):self.a.ask(body,self.snap,self.event)
    @patch.dict(os.environ,{'ROADTRUST_AI_PROVIDER':'local'},clear=True)
    def test_missing_credentials_falls_back_explicitly(self):
        r=self.ask(use_cloud=True);self.assertEqual(r['provider'],'local');self.assertIn('not configured',r['warning'])
    @patch.dict(os.environ,{'ROADTRUST_AI_PROVIDER':'openai','OPENAI_API_KEY':'test-secret-not-a-live-key'},clear=True)
    def test_cloud_unknown_references_and_failure_are_rejected(self):
        for result in ({'status':'answer','fact_ids':['invented.fact'],'check_ids':[]}, {'status':'answer','fact_ids':[],'check_ids':[]}):
            payload=json.dumps({'output':[{'content':[{'type':'output_text','text':json.dumps(result)}]}]}).encode()
            class R:
                def __enter__(self):return self
                def __exit__(self,*_):pass
                def read(self,*_):return payload
            with patch('intelligence.urllib.request.build_opener') as p:
                p.return_value.open.return_value=R();r=self.ask(use_cloud=True)
                request=p.return_value.open.call_args.args[0];body=json.loads(request.data)
                self.assertFalse(body['store']);self.assertTrue(body['text']['format']['strict'])
                self.assertNotIn('test-secret',request.data.decode());self.assertNotIn('data_hex',request.data.decode())
            self.assertEqual(r['provider'],'local');self.assertIn('validated',r['warning'])
        with patch.object(self.a,'_cloud_plan',side_effect=RuntimeError('test-secret-not-a-live-key')):
            r=self.ask(use_cloud=True);self.assertNotIn('test-secret',json.dumps(r))
    @patch.dict(os.environ,{'ROADTRUST_AI_PROVIDER':'openai','OPENAI_API_KEY':'test-key'},clear=True)
    def test_valid_cloud_selection_is_rendered_only_from_local_facts(self):
        selection={'status':'answer','fact_ids':['event.signal.speed_kmh','event.signal.wheel_kmh'],'check_ids':['inspect']}
        payload=json.dumps({'output':[{'content':[{'type':'output_text','text':json.dumps(selection)}]}]}).encode()
        class R:
            def __enter__(self):return self
            def __exit__(self,*_):pass
            def read(self,*_):return payload
        with patch('intelligence.urllib.request.build_opener') as p:
            p.return_value.open.return_value=R();r=self.ask(use_cloud=True)
        self.assertEqual(r['provider'],'openai');self.assertIn('event.limits',[x['id'] for x in r['facts']])
        self.assertTrue(any('61' in x['text'] for x in r['facts']))

class IntelligenceAPITests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.rt=Runtime(Path(self.tmp.name),1);self.server=dashboard_server(self.rt,0)
        self.thread=threading.Thread(target=self.server.serve_forever,daemon=True);self.thread.start();self.base='http://127.0.0.1:'+str(self.server.server_port)
    def tearDown(self):self.server.shutdown();self.server.server_close();self.thread.join();self.rt.gateway.close();self.rt.receiver.close();self.tmp.cleanup()
    def post(self,body,origin=None):
        headers={'Content-Type':'application/json','X-RoadTrust-Control':'local-demo'}
        if origin:headers['Origin']=origin
        with urllib.request.urlopen(urllib.request.Request(self.base+'/api/assistant/ask',data=json.dumps(body).encode(),headers=headers)) as r:return json.load(r)
    def test_assistant_uses_retained_event_and_origin_guard(self):
        with urllib.request.urlopen(self.base+'/api/assistant/status') as r:self.assertTrue(json.load(r)['local_available'])
        self.assertEqual(self.post({'question':'Explain delivery status.'})['status'],'answer')
        with self.assertRaises(urllib.error.HTTPError) as e:self.post({'question':'Explain delivery status.'},'https://foreign.invalid')
        self.assertEqual(e.exception.code,403)
        with self.assertRaises(urllib.error.HTTPError) as e:self.post({'question':'Explain this alert.','event_id':'not-retained'})
        self.assertEqual(e.exception.code,400)

if __name__=='__main__':unittest.main()
