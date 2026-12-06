import tempfile,unittest
from pathlib import Path
from app import Runtime
from experiments import builtin,evaluate,trace_hash

class EpisodeTests(unittest.TestCase):
    def test_recurrence_does_not_reactivate_old_event(self):
        with tempfile.TemporaryDirectory() as tmp:
            rt=Runtime(Path(tmp),8767)
            try:
                rt.set_scenario('temperature')
                for _ in range(12):rt.advance()
                first=rt.active_event_ids['high_temperature']
                rt.set_scenario('normal');rt.advance()
                self.assertNotIn('high_temperature',rt.active_event_ids)
                rt.set_scenario('temperature')
                for _ in range(12):rt.advance()
                second=rt.active_event_ids['high_temperature']
                self.assertNotEqual(first,second)
                self.assertTrue(rt.gateway.event(first))
                self.assertEqual(rt.snapshot()['active_event_ids']['high_temperature'],second)
            finally:rt.gateway.close();rt.receiver.close()
    def test_remote_plaintext_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(ValueError):Runtime(Path(tmp),8767,receiver_url='http://192.0.2.1:8767/events')
    def test_evaluation_does_not_mutate_ground_truth(self):
        trace=builtin('stale_inconsistent',404)
        before=trace_hash(trace);result=evaluate(trace)
        self.assertEqual(before,trace_hash(trace))
        missed=result['variants']['D']['families']['consistency']['missed_labels']
        self.assertEqual(len(missed),1)
        self.assertGreater(missed[0]['uncertain_fraction'],.8)
        self.assertNotIn('uncertain_fraction',trace['labels'][0])
if __name__=='__main__':unittest.main()
