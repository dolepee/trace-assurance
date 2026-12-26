import copy,json,unittest
from pathlib import Path
from verify_p8 import run,verify_case,reconstruct
from pre_dispatch_gate import decide,ALLOW,MISMATCH,UNKNOWN
ROOT=Path(__file__).resolve().parent.parent
class P8(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
  cls.data=json.loads((ROOT/'evidence/p8-local-gate-evidence-R2.json').read_bytes())['cases'];cls.witness=json.loads((ROOT/'evidence/p8-scoped-predispatch-projection.json').read_bytes())['cases']
 def test_all_actual(self):
  r=run(ROOT/'evidence/p8-local-gate-evidence-R2.json',ROOT/'evidence/p8-scoped-predispatch-projection.json');self.assertEqual(r['gate_counts'],{ALLOW:5,MISMATCH:4,UNKNOWN:2});self.assertEqual(r['actual_provider_dispatches'],16)
 def test_clean_and_swapped(self):
  self.assertEqual(decide(reconstruct(self.witness[1]),self.data[1]['original_finished_sdk_snapshot'])[0],ALLOW);self.assertEqual(decide(reconstruct(self.witness[0]),self.data[0]['gate_used_sdk_snapshot'])[0],MISMATCH)
 def test_missing_snapshot(self):
  self.assertEqual(decide(reconstruct(self.witness[1]),self.data[1]['original_finished_sdk_snapshot'][:-1])[0],UNKNOWN)
 def test_parent_control(self):
  self.assertEqual(decide(reconstruct(self.witness[9]),self.data[9]['original_finished_sdk_snapshot'])[0],ALLOW);self.assertEqual(decide(reconstruct(self.witness[9]),self.data[9]['gate_used_sdk_snapshot'])[0],UNKNOWN)
 def test_digest_tamper(self):
  w=copy.deepcopy(self.witness[1]);w['requests'][1]['delivery_digest']='f'*64;self.assertEqual(decide(reconstruct(w),self.data[1]['original_finished_sdk_snapshot'])[0],UNKNOWN)
 def test_missing_callback_event(self):
  w=copy.deepcopy(self.witness[1]);w['pre_dispatch_events'].pop(3);self.assertRaises(ValueError,reconstruct,w)
 def test_false_dispatch_rejected(self):
  c=copy.deepcopy(self.data[0]);c['actual_native_provider_dispatches']=2;self.assertRaises(ValueError,verify_case,c,self.witness[0])
 def test_gate_span_tamper_rejected(self):
  c=copy.deepcopy(self.data[0]);s=next(s for s in c['sdk_spans'] if s['span_id']==c['gate_span_id']);s['attributes']['trace_assurance.gate.dispatch_authorized']['value']=True;self.assertRaises(ValueError,verify_case,c,self.witness[0])
 def test_forged_direct_comparator_rejected(self):
  c=copy.deepcopy(self.data[1]);c['candidate_direct_map_matches']=False;self.assertRaises(ValueError,verify_case,c,self.witness[1])
if __name__=='__main__':unittest.main()
