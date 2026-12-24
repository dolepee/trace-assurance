"""Raw malformed wire controls via HTTPX MockTransport, not real inference/SDK/network."""
import asyncio,copy,json,unittest
import httpx
from native_delivery_receipt import DeliveryRecorder,strict_wire_json,evaluate,ROOT,CHAT,TOOL
from pydantic_delivery_adapter import observing_transport
from test_native_delivery_receipt import FakeSdk,FakeSpan

class Tests(unittest.TestCase):
 def test_exact_ambiguous_second_request_is_never_dispatched(self):
  for mode in ('healthy','duplicate_content','nonfinite','overflow_float','response_duplicate','response_nonfinite'):
   with self.subTest(mode=mode):
    sdk=FakeSdk();rec=DeliveryRecorder(sdk);root=FakeSpan(ROOT,1);chat1=FakeSpan(CHAT,2,root.span_id,**{'gen_ai.usage.input_tokens':100,'gen_ai.usage.output_tokens':24});chat2=FakeSpan(CHAT,3,root.span_id,**{'gen_ai.usage.input_tokens':200,'gen_ai.usage.output_tokens':40});a=FakeSpan(TOOL,4,root.span_id,**{'gen_ai.tool.name':'ticket_count'});b=FakeSpan(TOOL,5,root.span_id,**{'gen_ai.tool.name':'ticket_count'})
    calls=[{'id':'call-A','type':'function','function':{'name':'ticket_count','arguments':'{"team":"A"}'}},{'id':'call-B','type':'function','function':{'name':'ticket_count','arguments':'{"team":"B"}'}}]
    first=[{'role':'user','content':'Which queue requires escalation?'}];assistant={'role':'assistant','content':None,'tool_calls':calls};seen=[]
    initial={'id':'response-A','usage':{'prompt_tokens':100,'completion_tokens':24},'choices':[{'message':assistant,'finish_reason':'tool_calls'}]};final={'id':'response-B','usage':{'prompt_tokens':200,'completion_tokens':40},'choices':[{'message':{'role':'assistant','content':'A'},'finish_reason':'stop'}]}
    def inner(req):
     seen.append(req.content)
     if len(seen)==1:return httpx.Response(200,json=initial)
     if mode=='response_duplicate':return httpx.Response(200,content=json.dumps(final,separators=(',',':')).replace('"content":"A"','"content":"B","content":"A"').encode())
     if mode=='response_nonfinite':return httpx.Response(200,content=json.dumps(final,separators=(',',':')).replace('"prompt_tokens":200','"prompt_tokens":NaN').encode())
     return httpx.Response(200,json=final)
    async def go():
     async with httpx.AsyncClient(transport=observing_transport(httpx)(httpx.MockTransport(inner),rec,12345)) as client:
      sdk.span=chat1;await client.post('http://127.0.0.1:12345/v1/chat/completions',json={'stream':False,'messages':first})
      for span,cid,team,value in ((b,'call-B','B','0'),(a,'call-A','A','9')):
       sdk.span=span
       with rec.invocation(cid,'ticket_count',{'team':team}) as e:rec.observe_result(e,value)
      msg=copy.deepcopy(first)+[assistant,{'role':'tool','tool_call_id':'call-A','content':'9'},{'role':'tool','tool_call_id':'call-B','content':'0'}]
      raw=json.dumps({'stream':False,'messages':msg},separators=(',',':'))
      if mode=='duplicate_content':raw=raw.replace('"content":"9"','"content":"0","content":"9"').replace('"tool_call_id":"call-B","content":"0"','"tool_call_id":"call-B","content":"9","content":"0"')
      if mode=='nonfinite':raw=raw[:-1]+',"temperature":NaN}'
      if mode=='overflow_float':raw=raw[:-1]+',"temperature":1e999}'
      sdk.span=chat2
      if mode=='healthy':await client.post('http://127.0.0.1:12345/v1/chat/completions',content=raw.encode())
      else:
       with self.assertRaises(ValueError):await client.post('http://127.0.0.1:12345/v1/chat/completions',content=raw.encode())
    asyncio.run(go());w=rec.finalize([s.project() for s in (root,chat1,chat2,a,b)],native_coverage_complete=True,capture_complete=True)
    if mode=='healthy':self.assertEqual(len(seen),2);self.assertTrue(w['complete']);self.assertEqual(evaluate(w),'EXACT_SCOPED_MODEL_AND_TOOL_DELIVERY')
    else:
     self.assertEqual(len(seen),2 if mode.startswith('response_') else 1);self.assertFalse(w['complete']);self.assertEqual(evaluate(w),'UNKNOWN_INCOMPLETE')
 def test_decoder_all_levels_and_nonfinite_values(self):
  cases=[b'{"a":1,"a":2}',b'{"m":[{"a":1,"a":2}]}',b'{"a":NaN}',b'{"a":Infinity}',b'{"a":-Infinity}',b'{"a":1e999}',b'{"a":-1e999}',b'[]',b'\xff']
  for raw in cases:
   with self.subTest(raw=raw),self.assertRaises((ValueError,UnicodeError)):strict_wire_json(raw)
  self.assertEqual(strict_wire_json(b'{"temperature":0.25,"nested":[{"x":2}]}'),{'temperature':0.25,'nested':[{'x':2}]})
 def test_raw_recorder_hooks_invalidate_and_raise(self):
  sdk=FakeSdk();r=DeliveryRecorder(sdk)
  async def go():
   req=httpx.Request('POST','http://127.0.0.1:12345/v1/chat/completions',content=b'{"x":0,"x":1}')
   with self.assertRaises(ValueError):await r.request_hook(req)
   self.assertFalse(r.complete)
   s=DeliveryRecorder(sdk);resp=httpx.Response(200,request=req,content=b'{"x":1e999}')
   with self.assertRaises(ValueError):await s.response_hook(resp)
   self.assertFalse(s.complete)
  asyncio.run(go())
if __name__=='__main__':unittest.main()
