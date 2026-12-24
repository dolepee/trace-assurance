"""Synthetic local contract qualification only. Original strict tool verifier
loaded from pinned read-only source archive. Not an actual SDK or model run."""
import copy,hashlib,json,sys,types,unittest,zipfile
from pathlib import Path
pinned=Path(__file__).resolve().parent/"tool_identity_assurance.py"
assert hashlib.sha256(pinned.read_bytes()).hexdigest()=="4999c49cba7621ecba57410eacccf9029e66ada1322918175ad7f551e8678bf7"
import tool_identity_assurance as mod
from native_delivery_receipt import *

class FakeSpan:
    def __init__(self,op,n,parent=None,**attrs):
        self.trace_id="ab"*16;self.span_id=f"{n:016x}";self.parent_span_id=parent
        self.attrs={"sentry.op":op,**attrs}
    def get_attributes(self):return self.attrs
    def set_attribute(self,k,v):self.attrs[k]=v
    def project(self):return {"trace_id":self.trace_id,"span_id":self.span_id,"parent_span_id":self.parent_span_id,"name":self.attrs["sentry.op"],"attrs":copy.deepcopy(self.attrs),"status":"ok"}
class FakeSdk:
    def __init__(self):self.span=None
    def get_current_span(self):return self.span

def make_fixture(*,fault=None):
    s=FakeSdk();d=DeliveryRecorder(s)
    root=FakeSpan(ROOT,1);chat1=FakeSpan(CHAT,2,root.span_id,**{"gen_ai.usage.input_tokens":100,"gen_ai.usage.output_tokens":24});chat2=FakeSpan(CHAT,3,root.span_id,**{"gen_ai.usage.input_tokens":200,"gen_ai.usage.output_tokens":40})
    a=FakeSpan(TOOL,4,root.span_id,**{"gen_ai.tool.name":"ticket_count"});b=FakeSpan(TOOL,5,root.span_id,**{"gen_ai.tool.name":"ticket_count"})
    first=[{"role":"user","content":"Which queue requires escalation?"}]
    if fault=="prior_id_collision":first.extend([{"role":"tool","tool_call_id":"call-A","content":"previous"}])
    calls=[{"id":"call-A","type":"function","function":{"name":"ticket_count","arguments":'{"team":"A"}'}},{"id":"call-B","type":"function","function":{"name":"ticket_count","arguments":'{"team":"B"}'}}]
    assistant={"role":"assistant","content":"","tool_calls":calls}
    s.span=chat1;d.observe_request(1,{"stream":False,"messages":first})
    d.observe_response(1,200,{"id":"response-A","usage":{"prompt_tokens":100,"completion_tokens":24},"choices":[{"message":assistant,"finish_reason":"length" if fault=="first_length" else "tool_calls"}]})
    # Completion order B then A, versus request order A then B.
    def callbacks():
        for span,call,team,value in ((b,"call-B","B","0"),(a,"call-A","A","9" if fault!="identical_values" else "0")):
            s.span=span
            with d.invocation(call,"ticket_count",{"team":team}) as e:
                d.observe_result(e,value)
    if fault=="overlapping_incomplete_callback":
        s.span=a;overlap=d.invocation("call-A","ticket_count",{"team":"A"});entry=overlap.__enter__()
    elif fault=="concurrent_valid":
        s.span=a;ca=d.invocation("call-A","ticket_count",{"team":"A"});ea=ca.__enter__()
        s.span=b;cb=d.invocation("call-B","ticket_count",{"team":"B"});eb=cb.__enter__();d.observe_result(eb,"0");cb.__exit__(None,None,None)
        s.span=a;d.observe_result(ea,"9");ca.__exit__(None,None,None)
    elif fault!="late_callbacks":callbacks()
    after=copy.deepcopy(first)+[{"role":"assistant","content":None,"tool_calls":copy.deepcopy(calls)},{"role":"tool","tool_call_id":"call-A","content":"9" if fault!="identical_values" else "0"},{"role":"tool","tool_call_id":"call-B","content":"0"}]
    if fault=="swap_delivery":after[-2]["content"],after[-1]["content"]=after[-1]["content"],after[-2]["content"]
    if fault=="reverse_message_order":after[-2],after[-1]=after[-1],after[-2]
    if fault=="alter_history":after[0]["content"]="different"
    if fault=="extra_tool":after.append({"role":"tool","tool_call_id":"alien","content":"x"})
    if fault=="missing_tool":after.pop()
    if fault=="wrong_tool_id":after[-1]["tool_call_id"]="alien"
    if fault=="compact_assistant":after[len(first)]["tool_calls"][0]["function"]["arguments"]='{ "team" : "A" }'
    if fault=="duplicate_assistant":after[len(first)]["tool_calls"][0]["function"]["arguments"]='{"team":"A","team":"A"}'
    if fault=="extra_assistant_field":after[len(first)]["name"]="alien"
    if fault=="typed_assistant":after[len(first)]["tool_calls"][0]["function"]["arguments"]='{"team":1}'
    if fault=="alter_assistant":after[len(first)]["tool_calls"][0]["function"]["arguments"]='{"team":"B"}'
    s.span=chat2
    d.observe_request(2,{"stream":fault=="streaming","messages":after})
    if fault=="wrong_span_context":s.span=chat1
    d.observe_response(2,200,{"id":"response-A" if fault=="duplicate_response_id" else "response-B","usage":{"prompt_tokens":200,"completion_tokens":40},"choices":[{"message":{"role":"assistant","content":"A"},"finish_reason":"length" if fault=="truncated" else "stop"}]})
    if fault=="late_callbacks":callbacks()
    if fault=="overlapping_incomplete_callback":
        s.span=a;d.observe_result(entry,"9");overlap.__exit__(None,None,None)
    parts=[x.project() for x in (root,chat1,chat2,b,a)]
    return d.finalize(parts,native_coverage_complete=True,capture_complete=True)

class ContractTest(unittest.TestCase):
    def test_valid(self):self.assertEqual(evaluate(make_fixture()),"EXACT_SCOPED_MODEL_AND_TOOL_DELIVERY")
    def test_concurrent_valid_both_before_delivery(self):self.assertEqual(evaluate(make_fixture(fault="concurrent_valid")),"EXACT_SCOPED_MODEL_AND_TOOL_DELIVERY")
    def test_late_callbacks_refused(self):self.assertEqual(evaluate(make_fixture(fault="late_callbacks")),"UNKNOWN_INCOMPLETE")
    def test_overlapping_incomplete_refused(self):self.assertEqual(evaluate(make_fixture(fault="overlapping_incomplete_callback")),"UNKNOWN_INCOMPLETE")
    def test_first_finish_length_refused(self):self.assertEqual(evaluate(make_fixture(fault="first_length")),"UNKNOWN_INCOMPLETE")
    def test_mutated_event_order_refused(self):
        x=make_fixture();x["events"][4],x["events"][8]=x["events"][8],x["events"][4]
        self.assertEqual(evaluate(x),"UNKNOWN_CALLBACK_CAUSAL_COVERAGE")
    def test_reverse_is_valid(self):self.assertEqual(evaluate(make_fixture(fault="reverse_message_order")),"EXACT_SCOPED_MODEL_AND_TOOL_DELIVERY")
    def test_wrong_delivery_old_gate_green(self):
        x=make_fixture(fault="swap_delivery")
        self.assertEqual(mod.exit_for_result(mod.assess(x["identity"])),0)
        self.assertEqual(evaluate(x),"DELIVERED_TOOL_RESULT_MISMATCH")
    def test_suffix_controls(self):
        for x in ("extra_tool","missing_tool","alter_assistant"):
            with self.subTest(x=x):self.assertEqual(evaluate(make_fixture(fault=x)),"UNKNOWN_CHANGED_ASSISTANT_OR_SUFFIX")
    def test_compact_assistant_semantics(self):
        x=make_fixture(fault="compact_assistant")
        self.assertEqual(evaluate(x),"EXACT_SCOPED_MODEL_AND_TOOL_DELIVERY")
        self.assertNotEqual(x["requests"][1]["messages"][1]["message_digest"],x["responses"][0]["assistant"]["message_digest"])
    def test_noncanonical_duplicate_argument_refused(self):
        self.assertEqual(evaluate(make_fixture(fault="duplicate_assistant")),"UNKNOWN_INCOMPLETE")
    def test_assistant_other_changes_refused(self):
        for fault in ("extra_assistant_field","typed_assistant"):
            self.assertEqual(evaluate(make_fixture(fault=fault)),"UNKNOWN_CHANGED_ASSISTANT_OR_SUFFIX")
    def test_assistant_projection_binding(self):
        x=make_fixture();x["responses"][0]["assistant"]["assistant_semantic_digest"]="b"*64
        self.assertEqual(evaluate(x),"CAPTURED_ASSISTANT_PROJECTION_MISMATCH")
    def test_parallel_tool_false_nested_parent(self):
        x=make_fixture(fault="concurrent_valid");ts=[q for q in x["identity"]["sdk_spans"] if q["attrs"]["sentry.op"]==TOOL];ts[1]["parent_span_id"]=ts[0]["span_id"]
        self.assertEqual(evaluate(x),"CAPTURED_ANCESTRY_MISMATCH")
    def test_wrong_tool_id(self):self.assertEqual(evaluate(make_fixture(fault="wrong_tool_id")),"DELIVERY_ID_MISMATCH")
    def test_history(self):self.assertEqual(evaluate(make_fixture(fault="alter_history")),"UNKNOWN_CHANGED_HISTORY")
    def test_prior_collision(self):self.assertEqual(evaluate(make_fixture(fault="prior_id_collision")),"UNKNOWN_PRIOR_ID_COLLISION")
    def test_unsupported(self):
        for x in ("wrong_span_context","streaming","duplicate_response_id"):
            with self.subTest(x=x):self.assertEqual(evaluate(make_fixture(fault=x)),"UNKNOWN_INCOMPLETE")
    def test_equal_results_not_distinguishable(self):self.assertEqual(evaluate(make_fixture(fault="identical_values")),"UNKNOWN_NOT_DISTINGUISHABLE_RESULTS")
    def test_length(self):self.assertEqual(evaluate(make_fixture(fault="truncated")),"UNKNOWN_MODEL_COMPLETION_FINISH")
    def test_context_link(self):
        x=make_fixture();x["requests"][1]["span_id"]=x["requests"][0]["span_id"]
        self.assertEqual(evaluate(x),"MODEL_SPAN_LINK_MISMATCH")
    def test_usage_swap_aggregate_matches(self):
        x=make_fixture();ch=[q for q in x["identity"]["sdk_spans"] if q["attrs"]["sentry.op"]==CHAT]
        for k in ("gen_ai.usage.input_tokens","gen_ai.usage.output_tokens"):ch[0]["attrs"][k],ch[1]["attrs"][k]=ch[1]["attrs"][k],ch[0]["attrs"][k]
        self.assertEqual(mod.exit_for_result(mod.assess(x["identity"])),0)
        self.assertEqual(evaluate(x),"PER_RESPONSE_USAGE_MISMATCH")
    def test_shift_usage(self):
        x=make_fixture();ch=[q for q in x["identity"]["sdk_spans"] if q["attrs"]["sentry.op"]==CHAT];k="gen_ai.usage.input_tokens";ch[0]["attrs"][k]+=1;ch[1]["attrs"][k]-=1
        self.assertEqual(evaluate(x),"PER_RESPONSE_USAGE_MISMATCH")
    def test_wrong_ancestry(self):
        x=make_fixture();ch=next(q for q in x["identity"]["sdk_spans"] if q["attrs"]["sentry.op"]==CHAT);ch["parent_span_id"]=next(q for q in x["identity"]["sdk_spans"] if q["attrs"]["sentry.op"]==TOOL)["span_id"]
        self.assertEqual(evaluate(x),"CAPTURED_ANCESTRY_MISMATCH")
    def test_bad_response_id(self):
        x=make_fixture();x["responses"][1]["response_id"]="spoof"
        self.assertEqual(evaluate(x),"MODEL_RESPONSE_ID_MISMATCH")
    def test_bad_sentry_digest(self):
        x=make_fixture();next(q for q in x["identity"]["sdk_spans"] if q["attrs"]["sentry.op"]==CHAT)["attrs"][REQ]="bad"
        self.assertEqual(evaluate(x),"CAPTURED_MODEL_REQUEST_DIGEST_MISMATCH")
    def test_bad_callback_digest(self):
        x=make_fixture();next(q for q in x["identity"]["sdk_spans"] if q["attrs"]["sentry.op"]==TOOL)["attrs"][RES]="bad"
        self.assertEqual(evaluate(x),"CAPTURED_CALLBACK_RESULT_DIGEST_MISMATCH")
    def test_missing_status(self):
        x=make_fixture();next(q for q in x["identity"]["sdk_spans"] if q["attrs"]["sentry.op"]==CHAT).pop("status")
        self.assertEqual(evaluate(x),"UNKNOWN_OR_FAILED_CHAT_STATUS")
    def test_mutated_projection(self):
        x=make_fixture();x["requests"][1]["messages"][-1]["content_digest"]="a"*64
        self.assertEqual(evaluate(x),"DELIVERY_PROJECTION_INCONSISTENT")
    def test_no_raw_text_retained(self):
        x=make_fixture();v=json.dumps(x)
        self.assertNotIn("Which queue requires escalation?",v)
        self.assertNotIn('{"team":"A"}',v)
    def test_no_new_model_or_tool_spans(self):
        x=make_fixture();self.assertEqual(len(x["identity"]["sdk_spans"]),5)

if __name__=="__main__":unittest.main(verbosity=2)
