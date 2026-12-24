"""Offline scoped P6 witness/readback derivative consistency, not authentication."""
import json,sys
from pathlib import Path
root=Path(__file__).resolve().parent
sys.path.insert(0,str(root/'p5'))
from native_delivery_receipt import evaluate,DEL,RES
from assure_p5 import recorded_answer,matched_fixture,EXACT,strict_pairs,reject_constant

def require(condition,label):
 if not condition:raise ValueError(label)
def load(path):
 require(path.stat().st_size<2*1024*1024,'record size')
 try:return json.loads(path.read_text(),object_pairs_hook=strict_pairs,parse_constant=reject_constant)
 except RecursionError as exc:raise ValueError("record nesting exceeds parser scope") from exc

def inspect(x,h):
 require(isinstance(h['rows'],list) and len(h['rows'])==10,'ten rows required')
 by={(s['trace'],s['id']):s for s in h['rows']};require(len(by)==10,'duplicate row')
 require(len(x['runs'])==2 and matched_fixture(x['runs'][0])==matched_fixture(x['runs'][1]),'pair fixture')
 out=[];seen=set();fields=0;model_labels=0;receipt_count=0;input_total=output_total=0
 for run,expected in zip(x['runs'],['DELIVERED_TOOL_RESULT_MISMATCH',EXACT]):
  w=run['witness'];require(evaluate(w)==expected,'witness verdict');answer=recorded_answer(run,expected)
  trace=w['requests'][0]['trace_id'];actual={s['native_id']:s for s in w['identity']['actual_reads']};delivered={s['id']:s['content_digest'] for s in w['requests'][1]['messages'] if s['role']=='tool'}
  spans={s['span_id']:s for s in w['identity']['sdk_spans']};rows=[]
  for span in spans.values():
   key=(trace,span['span_id']);require(key not in seen,'duplicate local span');seen.add(key);hs=by[key];attrs=span['attrs'];op=attrs['sentry.op']
   exp={'id':span['span_id'],'trace':span['trace_id'],'span.op':op,'parent_span':span['parent_span_id'],'span.status':span['status']}
   for name in ('gen_ai.usage.input_tokens','gen_ai.usage.output_tokens','gen_ai.tool.call.id','gen_ai.response.id','gen_ai.tool.name','trace_assurance.callback_result_digest','trace_assurance.delivered_results_digest','trace_assurance.request_message_digest','trace_assurance.request_assistant_semantic_digest','trace_assurance.response_assistant_projection_digest'):
    exp[name]=attrs.get(name)
   require(set(hs)==set(exp)|{'gen_ai.response.model'},'hosted fields')
   for name,value in exp.items():
    require(type(hs[name]) is type(value) and hs[name]==value,'hosted witness field mismatch: '+name);fields+=1
    if name.startswith('trace_assurance.') and value is not None:receipt_count+=1
   # Model label is an expected experiment label, not independently present in
   # the local minimized witness. Do not represent it as a witness comparison.
   require(hs['gen_ai.response.model']==('qwen3-local' if op=='gen_ai.chat' else None),'experiment model label');model_labels+=1
   if op=='gen_ai.chat':input_total+=attrs['gen_ai.usage.input_tokens'];output_total+=attrs['gen_ai.usage.output_tokens']
  for native in actual.values():
   call=native['native_id'];s=spans[native['observed_sdk_span_id']];hs=by[(trace,s['span_id'])];require(hs[RES]==native['result_sha256'],'actual callback receipt')
   rows.append({'call_id':call,'tool':native['tool'],'actual_result_sha256':native['result_sha256'],'delivered_result_sha256':delivered[call],'direct_local_mapping_match':native['result_sha256']==delivered[call],'recorded_hosted_callback_receipt_matches':True})
  final=w['requests'][1];require(by[(trace,final['span_id'])][DEL]==final['delivery_digest'],'delivery digest')
  out.append({'trace_id':trace,'actual_answer':answer['answer'],'strict_format':answer['strict_format'],'local_delivery_verdict':expected,'local_direct_mapping':rows,'final_chat_delivered_results_digest':final['delivery_digest'],'recorded_hosted_final_chat_receipt_matches':True,'native_token_pairs':[r['tokens'] for r in w['responses']]})
 require(seen==set(by) and fields==150 and model_labels==10 and receipt_count==20 and (input_total,output_total)==(1012,96),'exact paired fixture totals')
 return {'scope':'Recorded private readback derivative; offline consistency only, not live Sentry access or authenticity proof','witness_fields_compared':fields,'expected_model_label_checks':model_labels,'non_null_receipt_fields':receipt_count,'input_tokens':input_total,'output_tokens':output_total,'runs':out}

if __name__=='__main__':
 try:print(json.dumps(inspect(load(root/'evidence/p6-native-minimized.json'),load(root/'evidence/p6-hosted-readback-redacted.json')),indent=2))
 except (ValueError,KeyError,IndexError,TypeError,OSError,AttributeError,RecursionError) as exc:
  print(json.dumps({'scope':'recorded derivative consistency only','status':'MISMATCH_OR_UNKNOWN','reason':str(exc)}));sys.exit(2)
