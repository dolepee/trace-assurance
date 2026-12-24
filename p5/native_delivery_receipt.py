"""Private held P5 extension. Nonstreaming, two serial model requests,
one two-tool batch, text results only; fail unknown outside proven contract.
The HTTPX hook is an instrumentation candidate: actual SDK context and
wire completeness must be verified on the pinned runtime before use.
SHA hashes of low-entropy or personal values are guessable, not anonymized.
Only private synthetic fixture use here. Production privacy/keyed-digest design unproved.
No SDK init, network, file I/O, or external transmission in this module.
"""
import collections as C
import contextlib
import copy
import hashlib
import json
import math
import re
from tool_identity_assurance import IdentityRecorder, assess, exit_for_result, valid_hex, stable_id, valid_tool_name, valid_argument_digest
CHAT="gen_ai.chat"; ROOT="gen_ai.invoke_agent"; TOOL="gen_ai.execute_tool"
RID="gen_ai.response.id"
REQ="trace_assurance.request_message_digest"
DEL="trace_assurance.delivered_results_digest"
RES="trace_assurance.callback_result_digest"
RQSEM="trace_assurance.request_assistant_semantic_digest"
RPSEM="trace_assurance.response_assistant_projection_digest"
LIMIT=262144

def canonical(x):
    return json.dumps(x,sort_keys=True,ensure_ascii=False,separators=(",",":"),allow_nan=False).encode()
def digest_bytes(x):
    if len(x)>LIMIT:raise ValueError("unsupported payload size")
    return hashlib.sha256(x).hexdigest()
def digest(x):return digest_bytes(canonical(x))
def text_digest(x):
    if not isinstance(x,str):raise ValueError("unsupported nontext tool result")
    return digest_bytes(x.encode())
def valid_count(x):return type(x) is int and x>=0

def project_call(x):
    if not isinstance(x,dict) or x.get("type")!="function" or not stable_id(x.get("id")):raise ValueError("invalid tool call")
    f=x["function"];args=f["arguments"]
    if isinstance(args,str):args=json.loads(args)
    return {"id":x["id"],"name":f["name"],"args":IdentityRecorder.argument_fingerprint(args)}
def strict_wire_json(raw):
    """Unambiguous bounded UTF-8 JSON; reject duplicate keys at every level.
    Reject non-standard constants AND overflowed standard floats. The same
    decoder is used at raw outgoing and incoming wire boundaries.
    """
    def pairs(xs):
        out={}
        for k,v in xs:
            if k in out:raise ValueError("duplicate JSON key")
            out[k]=v
        return out
    def invalid(x):raise ValueError("non-JSON constant")
    def finite(x):
        value=float(x)
        if not math.isfinite(value):raise ValueError("nonfinite JSON number")
        return value
    if isinstance(raw,bytes):data=raw;raw=data.decode("utf-8",errors="strict")
    elif isinstance(raw,str):data=raw.encode("utf-8",errors="strict")
    else:raise ValueError("unsupported raw JSON type")
    if not data or len(data)>LIMIT:raise ValueError("unsupported raw JSON size")
    try:out=json.loads(raw,object_pairs_hook=pairs,parse_constant=invalid,parse_float=finite)
    except RecursionError as exc:raise ValueError("JSON nesting exceeds scope") from exc
    if not isinstance(out,dict):raise ValueError("expected JSON object")
    return out

def strict_json_object(raw):
    if not isinstance(raw,str):raise ValueError("unsupported tool argument representation")
    return strict_wire_json(raw)
def assistant_semantic_digest(m):
    # Only canonicalize function.arguments as a strict JSON object. Preserve
    # every other field, call order, provider IDs, types, content and names.
    x=copy.deepcopy(m)
    for c in x.get("tool_calls") or []:
        if c.get("type")!="function":raise ValueError("unsupported function call")
        f=c["function"]
        f["arguments"]=strict_json_object(f["arguments"])
    return digest(x)

def assistant_echo_equal(a,b):
    return (a.get("role")==b.get("role")=="assistant"
            and valid_hex(a.get("assistant_semantic_digest"),64)
            and a["assistant_semantic_digest"]==b.get("assistant_semantic_digest")
            and a.get("calls",[])==b.get("calls",[]))

def request_assistant_semantic(messages):
    return digest([m["assistant_semantic_digest"] for m in messages if m["role"]=="assistant"])

def message_view(m):
    if not isinstance(m,dict) or m.get("role") not in ("system","developer","user","assistant","tool"):raise ValueError("unsupported message")
    x=copy.deepcopy(m)
    # Confirmed R1 compatible representation; empty vs null only for assistant.
    if x.get("role")=="assistant" and x.get("content")=="":
        x["content"]=None
    out={"role":x["role"],"message_digest":digest(x)}
    if x["role"]=="assistant":out["assistant_semantic_digest"]=assistant_semantic_digest(x)
    if x["role"]=="assistant" and x.get("tool_calls"):
        out["calls"]=[project_call(c) for c in x["tool_calls"]]
    if x["role"]=="tool":
        if not stable_id(x.get("tool_call_id")):raise ValueError("bad delivery ID")
        out["id"]=x["tool_call_id"];out["content_digest"]=text_digest(x.get("content"))
    return out
def request_view(body):
    if not isinstance(body,dict) or body.get("stream") is not False:raise ValueError("streaming or unspecified")
    messages=body["messages"]
    if not isinstance(messages,list) or not (1<=len(messages)<=128):raise ValueError("message scope")
    # Bound before examining content; keep only hashes and IDs, not raw text.
    digest(body)
    v=[message_view(x) for x in messages]
    delivery=[{"id":m["id"],"content_digest":m["content_digest"]} for m in v if m["role"]=="tool"]
    return {"messages":v,"message_digest":digest([m["message_digest"] for m in v]),"delivery_digest":digest(delivery),"assistant_semantic_digest":request_assistant_semantic(v)}
def span_link(span,op):
    if span is None:raise ValueError("missing active span")
    attrs=span.get_attributes()
    if attrs.get("sentry.op")!=op or not valid_hex(span.trace_id,32) or not valid_hex(span.span_id,16):raise ValueError("wrong active span")
    return {"trace_id":span.trace_id,"span_id":span.span_id}

class DeliveryRecorder:
    def __init__(self,sdk):
        self.sdk=sdk;self.base=IdentityRecorder()
        self.requests=[];self.responses=[];self.pending=None
        self.callback_strings=set();self.active_callbacks=set();self.finished_callbacks=set();self.events=[];self.complete=True;self.sealed=False
    def invalidate(self):
        self.complete=False
    def observe_request(self,request_key,body):
        if self.sealed or not self.complete:return
        try:
            if self.pending is not None or len(self.requests)>=2:raise ValueError("nonserial/too many requests")
            if len(self.requests)==1:
                expected={q["id"] for q in self.base.wire[0]["requests"]} if len(self.base.wire)==1 else set()
                if len(expected)!=2 or self.active_callbacks or self.finished_callbacks!=expected or self.callback_strings!=expected:raise ValueError("callback not completed before next request")
            link=span_link(self.sdk.get_current_span(),CHAT);view=request_view(body)
            self.requests.append({**link,**view});self.pending=request_key;self.events.append({"event":"request","model_index":len(self.requests)})
        except (ValueError,KeyError,TypeError,AttributeError,UnicodeError):
            self.complete=False
    def observe_response(self,request_key,status,body):
        if self.sealed or not self.complete:return
        try:
            if self.pending is None or request_key!=self.pending or type(status) is not int or status!=200:raise ValueError("unpaired request")
            span=self.sdk.get_current_span();link=span_link(span,CHAT)
            req=self.requests[-1]
            if any(req[k]!=link[k] for k in link):raise ValueError("request-response span context mismatch")
            if len(body["choices"])!=1 or not stable_id(body["id"]):raise ValueError("ambiguous response identity")
            rid=body["id"]
            if any(x["response_id"]==rid for x in self.responses):raise ValueError("duplicate provider response")
            u=body["usage"];tokens=[u["prompt_tokens"],u["completion_tokens"]]
            if not all(map(valid_count,tokens)):raise ValueError("invalid native usage")
            msg=message_view(body["choices"][0]["message"])
            if msg["role"]!="assistant":raise ValueError("unknown reply role")
            if len(self.responses)==0 and (body["choices"][0].get("finish_reason")!="tool_calls" or len(msg.get("calls",[]))!=2 or len({q["id"] for q in msg["calls"]})!=2):raise ValueError("first response not a two-tool call")
            # Never overwrite conflicting pre-existing SDK binding.
            before=span.get_attributes()
            for name,value in ((RID,rid),(REQ,req["message_digest"]),(DEL,req["delivery_digest"]),(RQSEM,req["assistant_semantic_digest"]),(RPSEM,digest(msg))):
                if before.get(name) not in (None,value):raise ValueError("conflicting attribute")
            self.base.observe_openai_response(status,body)
            if not self.base.provider_complete:raise ValueError("unsupported provider")
            for name,value in ((RID,rid),(REQ,req["message_digest"]),(DEL,req["delivery_digest"]),(RQSEM,req["assistant_semantic_digest"]),(RPSEM,digest(msg))):
                span.set_attribute(name,value)
            self.responses.append({**link,"response_id":rid,"tokens":tokens,"assistant":msg,"finish_reason":body["choices"][0].get("finish_reason")})
            self.pending=None;self.events.append({"event":"response","model_index":len(self.responses)})
        except (ValueError,KeyError,TypeError,AttributeError,UnicodeError):
            self.complete=False
    async def request_hook(self,req):
        # Must be installed at final outgoing HTTPX hook/transport boundary.
        # Never implement controlled mutator after this hook.
        try:
            body=req.content
            if len(body)>LIMIT:raise ValueError("too large")
            self.observe_request(id(req),strict_wire_json(body))
        except (ValueError,TypeError,AttributeError,UnicodeError,RecursionError):
            self.invalidate();raise
    async def response_hook(self,response):
        try:
            data=await response.aread()
            if len(data)>LIMIT:raise ValueError("too large")
            self.observe_response(id(response.request),response.status_code,strict_wire_json(data))
        except (ValueError,TypeError,AttributeError,UnicodeError,RecursionError):
            self.invalidate();raise
    @contextlib.contextmanager
    def invocation(self,call_id,tool,args):
        # This is an observational guard, not permission/production enforcement.
        # Invalid coverage remains unknown; application callback is not replaced.
        expected={q["id"] for q in self.base.wire[0]["requests"]} if len(self.base.wire)==1 else set()
        allowed=bool(self.complete and not self.sealed and len(self.requests)==1 and len(self.responses)==1 and self.pending is None and call_id in expected and call_id not in self.active_callbacks and call_id not in self.finished_callbacks)
        if not allowed:self.complete=False
        if allowed:self.active_callbacks.add(call_id);self.events.append({"event":"callback_start","id":call_id})
        entry=None
        try:
            with self.base.invocation(self.sdk,call_id,tool,args,bind=allowed) as entry:
                yield entry
        finally:
            if allowed:
                self.active_callbacks.remove(call_id)
                if entry is not None and entry.get("outcome")=="returned" and call_id in self.callback_strings and len(self.requests)==1:
                    self.finished_callbacks.add(call_id);self.events.append({"event":"callback_end","id":call_id})
                else:self.complete=False
    def observe_result(self,entry,original_result):
        actual=self.base.observe_result(entry,original_result)
        try:
            if self.sealed or entry.get("native_id") in self.callback_strings or entry.get("native_id") not in self.active_callbacks or len(self.requests)!=1:raise ValueError("duplicate or late callback")
            d=text_digest(original_result)
            span=self.sdk.get_current_span();link=span_link(span,TOOL)
            if entry.get("observed_sdk_span_id")!=link["span_id"] or entry.get("observed_sdk_trace_id")!=link["trace_id"] or entry.get("result_sha256")!=d:raise ValueError("callback identity/result conflict")
            if span.get_attributes().get(RES) not in (None,d):raise ValueError("conflicting callback span receipt")
            span.set_attribute(RES,d);self.callback_strings.add(entry["native_id"]);self.events.append({"event":"callback_result","id":entry["native_id"]})
        except (ValueError,KeyError,TypeError,AttributeError,UnicodeError):
            self.complete=False
        return actual
    @staticmethod
    def project_sdk_span(raw):
        s=IdentityRecorder.project_sdk_span(raw)
        for k in (RID,REQ,DEL,RES,RQSEM,RPSEM):
            if k in raw["attributes"]:s["attrs"][k]=raw["attributes"][k]["value"]
        if "status" in raw:s["status"]=raw["status"]
        return s
    def finalize(self,spans,*,native_coverage_complete,capture_complete):
        if self.sealed:raise ValueError("already finalized")
        self.sealed=True
        record=self.base.record(spans,native_coverage_complete=native_coverage_complete,capture_complete=capture_complete)
        return {"schema":"trace-assurance/delivery-held-v1",
                "complete":bool(self.complete and self.pending is None and native_coverage_complete is True and capture_complete is True),
                "identity":record,"requests":copy.deepcopy(self.requests),"responses":copy.deepcopy(self.responses),
                "text_callback_ids":sorted(self.callback_strings),"events":copy.deepcopy(self.events)}

def canonical_projected_message(message):
    """Validate the bounded, redacted projection's shape, not original content."""
    if not isinstance(message,dict) or message.get("role") not in ("system","developer","user","assistant","tool") or not valid_hex(message.get("message_digest"),64):return False
    role=message["role"];keys={"role","message_digest"}
    if role=="assistant":
        keys.add("assistant_semantic_digest")
        if not valid_hex(message.get("assistant_semantic_digest"),64):return False
        if "calls" in message:
            keys.add("calls");calls=message["calls"]
            if not isinstance(calls,list) or not calls:return False
            if any(not isinstance(c,dict) or set(c)!={"id","name","args"} or not stable_id(c.get("id")) or not valid_tool_name(c.get("name")) or not valid_argument_digest(c.get("args")) for c in calls):return False
            if len({c["id"] for c in calls})!=len(calls):return False
    if role=="tool":
        keys.update({"id","content_digest"})
        if not stable_id(message.get("id")) or not valid_hex(message.get("content_digest"),64):return False
    return set(message)==keys

def canonical_delivery_shape(record):
    """Refuse unsupported projection types before classifying discrepancies."""
    if set(record)!={"schema","complete","identity","requests","responses","text_callback_ids","events"}:return False
    identity=record["identity"]
    if not isinstance(identity,dict) or set(identity)!={"schema","native_coverage_complete","capture_complete","native_wire","actual_reads","sdk_spans"}:return False
    requests=record["requests"];responses=record["responses"];wire=identity["native_wire"];actual=identity["actual_reads"];spans=identity["sdk_spans"]
    if not all(isinstance(x,list) for x in (requests,responses,wire,actual,spans)):return False
    for req in requests:
        if not isinstance(req,dict) or set(req)!={"trace_id","span_id","messages","message_digest","delivery_digest","assistant_semantic_digest"} or not isinstance(req["messages"],list) or not 1<=len(req["messages"])<=128 or not all(canonical_projected_message(x) for x in req["messages"]):return False
    for resp in responses:
        if not isinstance(resp,dict) or set(resp)!={"trace_id","span_id","response_id","tokens","assistant","finish_reason"} or not isinstance(resp["tokens"],list) or len(resp["tokens"])!=2 or not all(valid_count(x) for x in resp["tokens"]) or not canonical_projected_message(resp["assistant"]) or resp["assistant"]["role"]!="assistant":return False
    for w in wire:
        if not isinstance(w,dict) or type(w.get("http")) is not int or w["http"]!=200:return False
    for e in actual:
        if not isinstance(e,dict) or e.get("binding_status")!="BOUND_EXISTING_SPAN":return False
    ids=record["text_callback_ids"]
    return isinstance(ids,list) and all(stable_id(x) for x in ids) and len(ids)==len(set(ids))

def causal_order(events,ids):
    if not isinstance(events,list) or len(events)!=10:return False
    if events[:2]!=[{"event":"request","model_index":1},{"event":"response","model_index":1}] or events[-2:]!=[{"event":"request","model_index":2},{"event":"response","model_index":2}]:return False
    if any(not isinstance(e,dict) or type(e.get("model_index")) is not int for e in events[:2]+events[-2:]):return False
    state={i:0 for i in ids};kinds=["callback_start","callback_result","callback_end"]
    for e in events[2:-2]:
        if not isinstance(e,dict) or set(e)!={"event","id"} or e["id"] not in state:return False
        i=e["id"]
        if state[i]>=3 or e["event"]!=kinds[state[i]]:return False
        state[i]+=1
    return all(v==3 for v in state.values())

def evaluate(record):
    """Evaluate scoped trusted in-process recorder. Output not arbitrary authentication.
    The old exact tool identity guard remains independent and is run every time.
    """
    try:
        if record.get("schema")!="trace-assurance/delivery-held-v1" or record.get("complete") is not True:return "UNKNOWN_INCOMPLETE"
        if not canonical_delivery_shape(record):return "UNKNOWN_MALFORMED_PROJECTION"
        identity=record["identity"];base=assess(identity)
        base_exit=exit_for_result(base)
        if base_exit==1:return "BASE_TOOL_IDENTITY_CONFIRMED_MISMATCH"
        if base_exit!=0:return "BASE_TOOL_IDENTITY_NOT_CERTIFIED"
        requests=record["requests"];responses=record["responses"];wire=identity["native_wire"];actual=identity["actual_reads"];spans=identity["sdk_spans"]
        if len(requests)!=2 or len(responses)!=2 or len(wire)!=2 or len(actual)!=2:return "UNKNOWN_NOT_TWO_MODEL_TWO_TOOL_BATCH"
        byspan={s["span_id"]:s for s in spans}
        roots=[s for s in spans if s["attrs"]["sentry.op"]==ROOT]
        if len(roots)!=1:return "UNKNOWN_ROOT"
        if len(spans)!=5:return "UNKNOWN_UNSUPPORTED_SPAN_SCOPE"
        if roots[0].get("status")!="ok":return "UNKNOWN_OR_FAILED_ROOT_STATUS"
        root=roots[0];chats=[s for s in spans if s["attrs"]["sentry.op"]==CHAT];tools=[s for s in spans if s["attrs"]["sentry.op"]==TOOL]
        if len(chats)!=2 or len(tools)!=2 or any(s["parent_span_id"]!=root["span_id"] for s in chats+tools):return "CAPTURED_ANCESTRY_MISMATCH"
        if len({x["response_id"] for x in responses})!=2 or len({x["span_id"] for x in responses})!=2:return "MODEL_RESPONSE_IDENTITY_AMBIGUOUS"
        if {x["span_id"] for x in responses}!={s["span_id"] for s in chats}:return "MODEL_SPAN_IDENTITY_MISMATCH"
        for req,resp,w in zip(requests,responses,wire):
            sid=resp["span_id"];s=byspan[sid];a=s["attrs"]
            if any(req[k]!=resp[k] or resp[k]!=s[k] for k in ("span_id","trace_id")):return "MODEL_SPAN_LINK_MISMATCH"
            if not stable_id(resp["response_id"]) or a.get(RID)!=resp["response_id"]:return "MODEL_RESPONSE_ID_MISMATCH"
            expected=[w["native_usage"]["prompt_tokens"],w["native_usage"]["completion_tokens"]]
            if expected!=resp["tokens"] or expected!=[a["gen_ai.usage.input_tokens"],a["gen_ai.usage.output_tokens"]]:return "PER_RESPONSE_USAGE_MISMATCH"
            if not valid_hex(req.get("message_digest"),64) or not valid_hex(req.get("delivery_digest"),64):return "UNKNOWN_REQUEST_DIGEST"
            if req["message_digest"]!=digest([m["message_digest"] for m in req["messages"]]):return "REQUEST_PROJECTION_INCONSISTENT"
            delivery=[{"id":m["id"],"content_digest":m["content_digest"]} for m in req["messages"] if m["role"]=="tool"]
            if req["delivery_digest"]!=digest(delivery):return "DELIVERY_PROJECTION_INCONSISTENT"
            if a.get(REQ)!=req["message_digest"] or a.get(DEL)!=req["delivery_digest"]:return "CAPTURED_MODEL_REQUEST_DIGEST_MISMATCH"
            if req.get("assistant_semantic_digest")!=request_assistant_semantic(req["messages"]) or a.get(RQSEM)!=req.get("assistant_semantic_digest") or a.get(RPSEM)!=digest(resp["assistant"]):return "CAPTURED_ASSISTANT_PROJECTION_MISMATCH"
            if resp["assistant"].get("calls",[])!=w["requests"]:return "INDEPENDENT_PROVIDER_CALL_MISMATCH"
            if s.get("status")!="ok":return "UNKNOWN_OR_FAILED_CHAT_STATUS"
        first,second=requests
        pending=wire[0]["requests"]
        if len(pending)!=2 or wire[1]["requests"] or not all(stable_id(x["id"]) for x in pending):return "UNKNOWN_NOT_ONE_TWO_TOOL_BATCH"
        ids={x["id"] for x in pending}
        if len(ids)!=2 or set(record["text_callback_ids"])!=ids or not causal_order(record.get("events"),ids):return "UNKNOWN_CALLBACK_CAUSAL_COVERAGE"
        if responses[0].get("finish_reason")!="tool_calls":return "UNKNOWN_INITIAL_FINISH_REASON"
        # Distinct values are required for this two-result misdelivery test scope.
        actual_by_id={x["native_id"]:x for x in actual}
        if set(actual_by_id)!=ids or len({x["result_sha256"] for x in actual})!=2:return "UNKNOWN_NOT_DISTINGUISHABLE_RESULTS"
        prefix=first["messages"]; suffix=second["messages"]
        # Reused IDs in previous history never count as fresh invocation evidence.
        if any(m.get("id") in ids for m in prefix) or any(c.get("id") in ids for m in prefix for c in m.get("calls",[])):return "UNKNOWN_PRIOR_ID_COLLISION"
        if suffix[:len(prefix)]!=prefix:return "UNKNOWN_CHANGED_HISTORY"
        tail=suffix[len(prefix):]
        if len(tail)!=3 or not assistant_echo_equal(tail[0],responses[0]["assistant"]) or any(m["role"]!="tool" for m in tail[1:]):return "UNKNOWN_CHANGED_ASSISTANT_OR_SUFFIX"
        got={m["id"]:m["content_digest"] for m in tail[1:]}
        if len(got)!=2 or set(got)!=ids:return "DELIVERY_ID_MISMATCH"
        delivery_mismatch=False
        for s in tools:
            a=s["attrs"];cid=a["gen_ai.tool.call.id"];e=actual_by_id[cid]
            if s.get("status")!="ok":return "UNKNOWN_OR_FAILED_TOOL_STATUS"
            if not valid_hex(e["result_sha256"],64) or a.get(RES)!=e["result_sha256"]:return "CAPTURED_CALLBACK_RESULT_DIGEST_MISMATCH"
            if got[cid]!=e["result_sha256"]:delivery_mismatch=True
        if responses[1]["finish_reason"]!="stop":return "UNKNOWN_MODEL_COMPLETION_FINISH"
        if delivery_mismatch:return "DELIVERED_TOOL_RESULT_MISMATCH"
        return "EXACT_SCOPED_MODEL_AND_TOOL_DELIVERY"
    except (KeyError,ValueError,TypeError,AttributeError,IndexError,UnicodeError,RecursionError):
        return "UNKNOWN_MALFORMED"
