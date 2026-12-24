"""Regression tests on copied actual minimized P6 witness; no native runtime or network."""
import contextlib,copy,io,json,tempfile,unittest
from pathlib import Path
from assure_p5 import main
from native_delivery_receipt import evaluate,message_view,digest,REQ
ROOT=Path(__file__).resolve().parent.parent
P6=json.loads((ROOT/'evidence/p6-native-minimized.json').read_text())
class Tests(unittest.TestCase):
 def run_cli(self,doc,*args):
  with tempfile.TemporaryDirectory() as d:
   p=Path(d)/'record.json';p.write_text(json.dumps(doc));o=io.StringIO()
   with contextlib.redirect_stdout(o):code=main([str(p),*args])
   return code,json.loads(o.getvalue())
 def test_exact_pair(self):
  c,r=self.run_cli(P6,'--compare-recorded-pair');self.assertEqual(c,0);self.assertEqual(r['semantic_direction'],['B','A']);self.assertTrue(r['semantic_B_to_A_observed']);self.assertEqual(r['strict_exact_format'],[False,False]);self.assertEqual(r['strict_expected_A_correct'],[False,False]);self.assertFalse(r['strict_answer_flip_observed']);self.assertEqual(r['hosted'],'NOT_ESTABLISHED_BY_OFFLINE_VERIFIER')
 def test_opposite_answer_both_orders(self):
  x=copy.deepcopy(P6);x['runs'][0]['answer'],x['runs'][1]['answer']=x['runs'][1]['answer'],x['runs'][0]['answer'];self.assertEqual(self.run_cli(x,'--compare-recorded-pair')[0],2)
 def test_mutated_flags_rejected(self):
  for i in (0,1):
   for k in ('answer_correct','fault_applied'):
    x=copy.deepcopy(P6);x['runs'][i][k]=not x['runs'][i][k];self.assertEqual(self.run_cli(x,'--compare-recorded-pair')[0],2,k)
  for k in ('qualified_delivery_comparison','application_answer_flip_observed'):
   x=copy.deepcopy(P6);x[k]=not x[k];self.assertEqual(self.run_cli(x,'--compare-recorded-pair')[0],2,k)
 def test_mutated_answer_and_flag_rejected(self):
  x=copy.deepcopy(P6);x['runs'][0]['answer']='A';x['runs'][0]['answer_correct']=True;self.assertEqual(self.run_cli(x,'--compare-recorded-pair')[0],2)
 def test_mutated_outer_verdict_rejected(self):
  x=copy.deepcopy(P6);x['runs'][0]['verdict']='EXACT_SCOPED_MODEL_AND_TOOL_DELIVERY';self.assertEqual(self.run_cli(x,'--compare-recorded-pair')[0],2)
 def test_unexpected_outer_format_field_rejected(self):
  x=copy.deepcopy(P6);x['runs'][0]['strict_exact_format']=True;self.assertEqual(self.run_cli(x,'--compare-recorded-pair')[0],2)
 def test_root_error_unknown(self):
  x=copy.deepcopy(P6);w=x['runs'][1]['witness'];root=next(s for s in w['identity']['sdk_spans'] if s['attrs']['sentry.op']=='gen_ai.invoke_agent');root['status']='internal_error';self.assertEqual(evaluate(w),'UNKNOWN_OR_FAILED_ROOT_STATUS');self.assertEqual(self.run_cli(x,'--run','1')[0],2)
 def test_extra_span_unknown(self):
  x=copy.deepcopy(P6);w=x['runs'][1]['witness'];root=next(s for s in w['identity']['sdk_spans'] if s['attrs']['sentry.op']=='gen_ai.invoke_agent');w['identity']['sdk_spans'].append({'trace_id':root['trace_id'],'span_id':'abcdef1234567890','parent_span_id':root['span_id'],'name':'http.client','attrs':{'sentry.op':'http.client'},'status':'ok'});self.assertEqual(evaluate(w),'UNKNOWN_UNSUPPORTED_SPAN_SCOPE');self.assertEqual(self.run_cli(x,'--run','1')[0],2)
 def test_wrong_captured_tool_id_confirmed_mismatch(self):
  x=copy.deepcopy(P6);w=x['runs'][1]['witness'];tool=next(s for s in w['identity']['sdk_spans'] if s['attrs']['sentry.op']=='gen_ai.execute_tool');tool['attrs']['gen_ai.tool.call.id']='wrong-call-id';self.assertEqual(evaluate(w),'BASE_TOOL_IDENTITY_CONFIRMED_MISMATCH');self.assertEqual(self.run_cli(x,'--run','1')[0],1)
 def test_fault_with_failed_completion_not_certified(self):
  x=copy.deepcopy(P6);w=x['runs'][0]['witness'];w['responses'][1]['finish_reason']='length';self.assertEqual(evaluate(w),'UNKNOWN_MODEL_COMPLETION_FINISH');self.assertEqual(self.run_cli(x,'--compare-recorded-pair')[0],2)
 def test_individually_valid_changed_initial_prompt_rejected_as_pair(self):
  x=copy.deepcopy(P6);w=x['runs'][1]['witness'];first,second=w['requests'];i=next(i for i,m in enumerate(first['messages']) if m['role']=='user');replacement=message_view({'role':'user','content':'Different question.'})
  for req in (first,second):
   req['messages'][i]=copy.deepcopy(replacement);req['message_digest']=digest([q['message_digest'] for q in req['messages']]);span=next(s for s in w['identity']['sdk_spans'] if s['span_id']==req['span_id']);span['attrs'][REQ]=req['message_digest']
  self.assertEqual(evaluate(w),'EXACT_SCOPED_MODEL_AND_TOOL_DELIVERY');self.assertEqual(self.run_cli(x,'--compare-recorded-pair')[0],2)
 def test_deeply_nested_json_unknown_in_both_modes(self):
  with tempfile.TemporaryDirectory() as d:
   p=Path(d)/'deep.json';p.write_text('['*10000+'0'+']'*10000)
   for flags in (['--compare-recorded-pair'],['--run','0']):
    out=io.StringIO()
    with contextlib.redirect_stdout(out):code=main([str(p),*flags])
    self.assertEqual(code,2);self.assertEqual(json.loads(out.getvalue())['verdict'],'UNKNOWN_INVALID_INPUT')
 def test_duplicate_json_rejected(self):
  with tempfile.TemporaryDirectory() as d:
   p=Path(d)/'duplicate.json';p.write_text('{"runs":[],"runs":[]}');o=io.StringIO()
   with contextlib.redirect_stdout(o):self.assertEqual(main([str(p),'--compare-recorded-pair']),2)
if __name__=='__main__':unittest.main()
