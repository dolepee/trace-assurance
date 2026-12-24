"""Actual archived P6 mutations: strict projection validation, no network or model."""
import contextlib,copy,io,json,tempfile,unittest
from pathlib import Path
from assure_p5 import main
from native_delivery_receipt import evaluate
ROOT=Path(__file__).resolve().parent.parent
P6=json.loads((ROOT/'evidence/p6-native-minimized.json').read_text())

def mutate(w,case):
 if case=='bogus_role':
  for req in w['requests']:req['messages'][0]['role']='bogus'
 elif case=='extra_projected_field':
  for req in w['requests']:req['messages'][0]['unknown']='value'
 elif case=='duplicate_text_ids':w['text_callback_ids'].append(w['text_callback_ids'][0])
 elif case=='float_http':w['identity']['native_wire'][0]['http']=200.0
 elif case=='float_response_tokens':w['responses'][0]['tokens'][0]=float(w['responses'][0]['tokens'][0])
 elif case=='boolean_model_index':w['events'][0]['model_index']=True
 elif case=='wrong_binding_status':w['identity']['actual_reads'][0]['binding_status']='WRONG_ACTIVE_SPAN'
 elif case=='bad_assistant_role':w['responses'][1]['assistant']['role']='user'
 elif case=='unexpected_record_field':w['unknown']='value'
 else:raise AssertionError(case)
CASES=('bogus_role','extra_projected_field','duplicate_text_ids','float_http','float_response_tokens','boolean_model_index','wrong_binding_status','bad_assistant_role','unexpected_record_field')
class Tests(unittest.TestCase):
 def call(self,doc,*args):
  with tempfile.TemporaryDirectory() as d:
   p=Path(d)/'record.json';p.write_text(json.dumps(doc));out=io.StringIO()
   with contextlib.redirect_stdout(out):code=main([str(p),*args])
   return code,json.loads(out.getvalue())
 def test_each_malformed_case_unknown_for_both_modes(self):
  for i in (0,1):
   for case in CASES:
    with self.subTest(i=i,case=case):
     d=copy.deepcopy(P6);w=d['runs'][i]['witness'];mutate(w,case)
     self.assertTrue(evaluate(w).startswith('UNKNOWN_'))
     self.assertEqual(self.call(d,'--run',str(i))[0],2)
     self.assertEqual(self.call(d,'--compare-recorded-pair')[0],2)
 def test_genuine_records_unchanged(self):
  for n in ('p5','p6'):
   d=json.loads((ROOT/f'evidence/{n}-native-minimized.json').read_text()) if n=='p6' or (ROOT/f'evidence/{n}-native-minimized.json').exists() else None
   if d is not None:
    c,r=self.call(d,'--compare-recorded-pair');self.assertEqual(c,0);self.assertEqual(r['semantic_direction'],['B','A']);self.assertEqual(r['strict_exact_format'],[False,False])
if __name__=='__main__':unittest.main()
