import asyncio,json,unittest,contextlib
import httpx
from pydantic_delivery_adapter import observing_transport,isolated_tool_scope
class Rec:
 def __init__(self):self.reqs=[];self.resps=[];self.complete=True
 def invalidate(self):self.complete=False
 def observe_request(self,i,b):self.reqs.append((i,b))
 def observe_response(self,i,s,b):self.resps.append((i,s,b))
class Tests(unittest.TestCase):
 def test_nonmutating_transport(self):
  rec=Rec();sent=[]
  def handler(req):sent.append(json.loads(req.content));return httpx.Response(200,json={"test":"mock response"})
  async def go():
   async with httpx.AsyncClient(transport=observing_transport(httpx)(httpx.MockTransport(handler),rec,12345)) as c:
    for i in range(2):await c.post("http://127.0.0.1:12345/v1/chat/completions",json={"x":i})
    with self.assertRaisesRegex(ValueError,"two model"):await c.post("http://127.0.0.1:12345/v1/chat/completions",json={})
   self.assertEqual(sent,[b for _,b in rec.reqs]);self.assertEqual(len(rec.resps),2)
  asyncio.run(go())
 def test_off_scope_refused(self):
  rec=Rec()
  def never(req):raise AssertionError("must not dispatch")
  async def go():
   async with httpx.AsyncClient(transport=observing_transport(httpx)(httpx.MockTransport(never),rec,12345)) as c:
    for url in ("https://example.com/v1/chat/completions","http://127.0.0.1:12346/v1/chat/completions","http://127.0.0.1:12345/other"):
     with self.assertRaises(ValueError):await c.post(url,json={})
    with self.assertRaises(ValueError):await c.get("http://127.0.0.1:12345/v1/chat/completions")
   self.assertEqual(rec.reqs,[])
  asyncio.run(go())
 def test_scope_wraps_handler(self):
  events=[]
  class SDK:
   @contextlib.contextmanager
   def isolation_scope(self):events.append("enter");yield;events.append("exit")
  class H:
   def __init__(self):self.on=self
   def tool_execute(self,fn):self.fn=fn;return fn
  hooks=isolated_tool_scope(SDK(),H)
  async def handler(args):events.append("handler");return args
  self.assertEqual(asyncio.run(hooks.fn(None,call=None,tool_def=None,args={"x":1},handler=handler)),{"x":1})
  self.assertEqual(events,["enter","handler","exit"])
if __name__=="__main__":unittest.main(verbosity=2)
