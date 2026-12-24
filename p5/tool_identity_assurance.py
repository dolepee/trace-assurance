#!/usr/bin/env python3
"""Minimal provider/tool identity contract for local agent trace CI.
Structural reconciliation of trusted in-process recorder only, not authentication of arbitrary exports.
No Sentry import, network or agent mutation except binding an existing span explicitly.
"""
import argparse,collections as C,json,re
from pathlib import Path
TOOL="gen_ai.execute_tool";CHAT="gen_ai.chat";ID="gen_ai.tool.call.id"
def stable_id(x):return isinstance(x,str) and bool(re.fullmatch(r"[A-Za-z0-9_-]{1,128}",x))
def valid_tool_name(x):
    # Bounded, nonempty, printable non-whitespace name from the local provider.
    return isinstance(x,str) and 1<=len(x)<=128 and all(c.isprintable() and not c.isspace() for c in x)
def valid_argument_digest(x):
    return isinstance(x,dict) and set(x)=={"sha256"} and valid_hex(x["sha256"],64)
def provider_requests(wire):
    return [req for msg in wire for req in msg["requests"]]
def bind_existing(sdk,wire,call_id,tool,args):
    # Only actual provider-issued IDs from the current independent native response ledger.
    if not stable_id(call_id):return "UNKNOWN_PROVIDER_ID"
    if not valid_tool_name(tool) or not valid_argument_digest(args):return "UNKNOWN_MALFORMED_TOOL_WITNESS"
    matching=[p for p in provider_requests(wire) if p.get("id")==call_id]
    if len(matching)!=1:return "UNKNOWN_OR_AMBIGUOUS_PROVIDER_REQUEST"
    if matching[0]["name"]!=tool or matching[0]["args"]!=args:return "REQUEST_MISMATCH"
    span=sdk.get_current_span()
    if not span:return "NO_ACTIVE_TOOL_SPAN"
    attrs=span.get_attributes()
    if attrs.get("sentry.op")!=TOOL or attrs.get("gen_ai.tool.name")!=tool:return "WRONG_ACTIVE_SPAN"
    if attrs.get(ID) not in (None,call_id):return "CONFLICTING_ID"
    span.set_attribute(ID,call_id)
    return "BOUND_EXISTING_SPAN"
def span_graph_valid(spans):
    if not isinstance(spans,list) or not spans:return False
    if any(not isinstance(s,dict) or not valid_hex(s.get("span_id"),16) or not valid_hex(s.get("trace_id"),32) or "parent_span_id" not in s or (s.get("parent_span_id") is not None and not valid_hex(s.get("parent_span_id"),16)) for s in spans):return False
    by={s["span_id"]:s for s in spans}
    if len(by)!=len(spans) or len({s["trace_id"] for s in spans})!=1:return False
    roots=[s for s in spans if s["parent_span_id"] is None]
    if len(roots)!=1 or roots[0]["attrs"].get("sentry.op")!="gen_ai.invoke_agent":return False
    root=roots[0]["span_id"]
    for s in spans:
        pos=s["span_id"];seen=set()
        while pos!=root:
            if pos in seen or pos not in by:return False
            seen.add(pos);pos=by[pos]["parent_span_id"]
    return True
def valid_hex(x,n):return isinstance(x,str) and bool(re.fullmatch(r"[a-f0-9]{%d}"%n,x)) and set(x)!={"0"}
def nonnegative_int(x):return type(x) is int and x>=0
def result_receipt_valid(e):
    if e.get("outcome")=="returned":return e.get("result_observed") is True and valid_hex(e.get("result_sha256"),64) and e.get("exception_observed") is False
    if e.get("outcome")=="raised":return e.get("exception_observed") is True
    return False
def assess(run):
    # V1 archives are historical experiments, not valid v2 CI input.
    if not isinstance(run,dict) or run.get("schema")!="trace-assurance/tool-identity-v2":
        return {"telemetry":"UNKNOWN_LEGACY_OR_UNSUPPORTED_SCHEMA","execution":"UNKNOWN","reason":"strict v2 witness required"}
    if run.get("native_coverage_complete") is not True or run.get("capture_complete") is not True:
        return {"telemetry":"UNKNOWN","execution":"UNKNOWN","reason":"coverage not complete"}
    try:
        wire=run["native_wire"];requests=provider_requests(wire);actual=run["actual_reads"];spans=run["sdk_spans"]
        if not isinstance(wire,list) or not isinstance(actual,list) or not wire:
            return {"telemetry":"UNKNOWN","execution":"UNKNOWN","reason":"native response coverage absent"}
        tools=[s for s in spans if s["attrs"].get("sentry.op")==TOOL]
        md=[s for s in spans if s["attrs"].get("sentry.op")==CHAT]
        actual_ids=[e.get("native_id") for e in actual];req_ids=[q.get("id") for q in requests];cap_ids=[s["attrs"].get(ID) for s in tools]
        if any(w["http"]!=200 or not all(nonnegative_int(w["native_usage"][k]) for k in ("prompt_tokens","completion_tokens")) for w in wire) or any(not nonnegative_int(s["attrs"].get("gen_ai.usage."+k+"_tokens")) for s in md for k in ("input","output")):
            return {"telemetry":"UNKNOWN","execution":"UNKNOWN","reason":"invalid native/captured accounting"}
        agg={"actual_tool_executions":len(actual),"captured_tool_spans":len(tools),"native_model_calls":len(wire),"captured_chat_spans":len(md),
             "native_tokens":[sum(w["native_usage"][k] for w in wire) for k in ("prompt_tokens","completion_tokens")],
             "emitted_tokens":[sum(s["attrs"].get("gen_ai.usage."+k+"_tokens",0) for s in md) for k in ("input","output")]}
        model_parity=agg["native_model_calls"]==agg["captured_chat_spans"] and agg["native_tokens"]==agg["emitted_tokens"]
        agg["count_only_matches"]=len(actual)==len(tools) and model_parity
        result={"aggregate":agg,"model_accounting":"COUNT_TOKEN_PARITY" if model_parity else "MISMATCH","model_identity":"NOT_ATTESTED"}
        if any(not stable_id(i) for i in req_ids+actual_ids):
            return {**result,"telemetry":"UNKNOWN_PROVIDER_ID","execution":"UNKNOWN"}
        if len(set(req_ids))!=len(req_ids):
            return {**result,"telemetry":"UNKNOWN_AMBIGUOUS_PROVIDER_IDS","execution":"UNKNOWN"}
        if any(not result_receipt_valid(e) for e in actual):
            return {**result,"telemetry":"UNKNOWN_INCOMPLETE_CALLBACK_OUTCOME","execution":"UNKNOWN"}
        # Equality of two malformed/missing fields is not evidence of identity.
        if any(not valid_tool_name(p.get("name")) or not valid_argument_digest(p.get("args")) for p in requests) or any(not valid_tool_name(e.get("tool")) or not valid_argument_digest(e.get("args")) for e in actual):
            return {**result,"telemetry":"UNKNOWN_MALFORMED_TOOL_WITNESS","execution":"UNKNOWN"}
        req={p["id"]:p for p in requests}
        unexpected=[e["native_id"] for e in actual if e["native_id"] not in req or req[e["native_id"]]["name"]!=e["tool"] or req[e["native_id"]]["args"]!=e["args"]]
        if unexpected:return {**result,"telemetry":"UNKNOWN","execution":"REQUEST_EXECUTION_MISMATCH"}
        repeats=[k for k,v in C.Counter(actual_ids).items() if v>1]
        if repeats:return {**result,"telemetry":"UNKNOWN_AMBIGUOUS_EXECUTION_ATTEMPTS","execution":"REPEATED_EXECUTION_FOR_PROVIDER_ID","repeated_ids":repeats}
        missing_exec=sorted(set(req_ids)-set(actual_ids))
        failed_exec=[e["native_id"] for e in actual if e["outcome"]=="raised"]
        execution="REQUEST_NOT_OBSERVED_EXECUTED" if missing_exec else "NATIVE_EXECUTION_MATCHED_WITH_FAILURE" if failed_exec else "NATIVE_EXECUTION_MATCHED"
        result["failed_callback_ids"]=failed_exec
        if not spans or len({s.get("trace_id") for s in spans})!=1 or len({s.get("span_id") for s in spans})!=len(spans):
            return {**result,"telemetry":"UNKNOWN_CROSS_TRACE_OR_DUPLICATE_SPAN_ID","execution":execution}
        if not span_graph_valid(spans):
            return {**result,"telemetry":"UNKNOWN_INVALID_SPAN_GRAPH","execution":execution}
        # Do not infer a call/trace link from names, arguments, counts, order or omission.
        if any(not valid_hex(e.get("observed_sdk_span_id"),16) or not valid_hex(e.get("observed_sdk_trace_id"),32) for e in actual):
            return {**result,"telemetry":"UNKNOWN_CALLBACK_SPAN_LINK","execution":execution}
        trace=spans[0]["trace_id"]
        if any(e["observed_sdk_trace_id"]!=trace for e in actual):
            return {**result,"telemetry":"CALLBACK_TRACE_MISMATCH","execution":execution}
        if len({e["observed_sdk_span_id"] for e in actual})!=len(actual):
            return {**result,"telemetry":"UNKNOWN_AMBIGUOUS_CALLBACK_SPAN_LINK","execution":execution}
        if not model_parity:
            return {**result,"telemetry":"UNKNOWN_MODEL_ACCOUNTING","execution":execution}
        if not actual and not tools:
            return {**result,"telemetry":"NO_EXECUTED_TOOL_IDENTITIES_OBSERVED" if requests else "NO_TOOL_INVOCATIONS_OBSERVED","execution":execution}
        if any(not stable_id(i) for i in cap_ids):
            return {**result,"telemetry":"UNBOUND_TOOL_IDENTITIES","execution":execution,"unbound_spans":sum(not stable_id(i) for i in cap_ids)}
        if any(not valid_tool_name(s["attrs"].get("gen_ai.tool.name")) for s in tools):
            return {**result,"telemetry":"UNKNOWN_MALFORMED_CAPTURED_TOOL_NAME","execution":execution}
        counts=C.Counter(cap_ids);expected=C.Counter(actual_ids)
        missing=list((expected-counts).elements());extra=list((counts-expected).elements())
        wrong=[s["span_id"] for s in tools if s["attrs"][ID] in req and req[s["attrs"][ID]]["name"]!=s["attrs"].get("gen_ai.tool.name")]
        actual_map={e["native_id"]:e for e in actual}
        if missing or extra or wrong:
            return {**result,"telemetry":"IDENTITY_MISMATCH","execution":execution,"missing_ids":missing,"extra_ids":extra,"wrong_name_spans":wrong}
        if any(actual_map[s["attrs"][ID]]["observed_sdk_span_id"]!=s["span_id"] or actual_map[s["attrs"][ID]]["observed_sdk_trace_id"]!=s["trace_id"] for s in tools):
            return {**result,"telemetry":"BOUND_WRONG_SPAN","execution":execution}
        return {**result,"telemetry":"EXACT_TOOL_IDENTITY","execution":execution,"unexecuted_requested_ids":missing_exec}
    except (ValueError,KeyError,TypeError,AttributeError):
        return {"telemetry":"UNKNOWN","execution":"UNKNOWN","reason":"invalid evidence shape"}

class IdentityRecorder:
    """Single-run local witness for OpenAI-compatible responses + actual tool callbacks.

    Supply the *real* response hook and instrument every tool entrypoint. A partial
    recorder is unknown. Hashes are equality checks, not anonymization/authentication.
    No prompts, model answer or raw tool arguments are retained by this recorder.
    """
    def __init__(self):
        self.wire=[];self.actual=[];self.provider_complete=True;self.sealed=False
    @staticmethod
    def argument_fingerprint(args):
        import hashlib
        # Canonical exact JSON (strict adapter, no normalization of defaults).
        if not isinstance(args,dict):raise ValueError("object args required")
        return {"sha256":hashlib.sha256(json.dumps(args,sort_keys=True,ensure_ascii=False,separators=(",",":"),allow_nan=False).encode()).hexdigest()}
    def observe_openai_response(self,status,body):
        if self.sealed:raise ValueError("new run recorder required")
        try:
            choices=body["choices"];usage=body["usage"]
            if status!=200 or len(choices)!=1 or not all(nonnegative_int(usage[k]) for k in ("prompt_tokens","completion_tokens")):
                raise ValueError("partial or unsupported native response")
            msg=choices[0]["message"];requests=[]
            for call in msg.get("tool_calls") or []:
                f=call["function"];args=f["arguments"]
                if isinstance(args,str):args=json.loads(args)
                if not valid_tool_name(f.get("name")):raise ValueError("malformed provider tool name")
                requests.append({"id":call.get("id"),"name":f["name"],"args":self.argument_fingerprint(args)})
            self.wire.append({"http":status,"native_usage":{k:usage[k] for k in ("prompt_tokens","completion_tokens")},"requests":requests})
        except (KeyError,ValueError,TypeError,AttributeError):
            self.provider_complete=False
    async def response_hook(self,response):
        # Compatible with an httpx AsyncClient event hook. No new network request.
        try:
            await response.aread()
            self.observe_openai_response(response.status_code,response.json())
        except (ValueError,TypeError,AttributeError):
            self.provider_complete=False
    def invocation(self,sdk,call_id,tool,args,*,bind=True):
        import contextlib
        @contextlib.contextmanager
        def actual_callback():
            if self.sealed:raise ValueError("new run recorder required")
            try:arg_digest=self.argument_fingerprint(args)
            except (ValueError,TypeError):
                self.provider_complete=False;arg_digest=None
            span=sdk.get_current_span()
            entry={"native_id":call_id,"tool":tool,"args":arg_digest,"observed_sdk_span_id":span.span_id if span else None,
                   "observed_sdk_trace_id":span.trace_id if span else None,"outcome":"entered","result_observed":False,"exception_observed":False}
            self.actual.append(entry)
            if bind and arg_digest is not None:
                entry["binding_status"]=bind_existing(sdk,self.wire,call_id,tool,arg_digest)
            else:entry["binding_status"]="BINDING_DISABLED_OR_UNSUPPORTED"
            try:
                yield entry
            except BaseException:
                entry["outcome"]="raised";entry["exception_observed"]=True
                raise
            else:
                entry["outcome"]="returned" if entry["result_observed"] is True else "returned_unobserved"
        return actual_callback()
    def observe_result(self,entry,result):
        # Return the original value unchanged. Unserializable or oversized results
        # remain unobserved and cannot silently pass strict local CI.
        import hashlib
        if self.sealed or not any(e is entry for e in self.actual) or entry.get("outcome")!="entered" or entry.get("result_observed") is True:
            self.provider_complete=False
            return result
        try:
            if isinstance(result,str):
                if len(result)>1_048_576:raise ValueError("result too large")
                b=result.encode()
            elif isinstance(result,bytes):b=result
            else:b=json.dumps(result,sort_keys=True,ensure_ascii=False,separators=(",",":"),allow_nan=False).encode()
            if len(b)>1_048_576:raise ValueError("result too large")
            entry["result_sha256"]=hashlib.sha256(b).hexdigest();entry["result_observed"]=True
        except (ValueError,TypeError,OverflowError,UnicodeError):
            self.provider_complete=False
        return result
    def record(self,spans,*,native_coverage_complete,capture_complete):
        if self.sealed:raise ValueError("new run recorder required")
        self.sealed=True
        return {"schema":"trace-assurance/tool-identity-v2","native_coverage_complete":bool(native_coverage_complete is True and self.provider_complete and all(result_receipt_valid(x) for x in self.actual)),
                "capture_complete":capture_complete is True,"native_wire":list(self.wire),"actual_reads":list(self.actual),"sdk_spans":list(spans)}
    @staticmethod
    def project_sdk_span(span):
        # Actual SDK native v2 typed attribute projection; no args, result, prompts or host data.
        fields={"sentry.op","gen_ai.tool.name",ID,"gen_ai.usage.input_tokens","gen_ai.usage.output_tokens"}
        return {"trace_id":span["trace_id"],"span_id":span["span_id"],"parent_span_id":span.get("parent_span_id"),"name":span["name"],
            "attrs":{k:v["value"] for k,v in span["attributes"].items() if k in fields}}

def exit_for_result(v):
    if v.get("telemetry")=="EXACT_TOOL_IDENTITY" and v.get("execution")=="NATIVE_EXECUTION_MATCHED" and v.get("aggregate",{}).get("count_only_matches") is True:return 0
    if v.get("telemetry") in {"IDENTITY_MISMATCH","BOUND_WRONG_SPAN","CALLBACK_TRACE_MISMATCH"} or v.get("execution") in {"NATIVE_EXECUTION_MATCHED_WITH_FAILURE","REQUEST_EXECUTION_MISMATCH","REPEATED_EXECUTION_FOR_PROVIDER_ID","REQUEST_NOT_OBSERVED_EXECUTED"} or v.get("model_accounting")=="MISMATCH":return 1
    return 2
def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("file",type=Path);p.add_argument("--run",type=int);q=p.parse_args()
    try:
        d=json.loads(q.file.read_text());records=d["runs"] if isinstance(d,dict) and "runs" in d else [d]
        if not isinstance(records,list) or not records:raise ValueError("no records")
        if q.run is not None:
            if not 0<=q.run<len(records):p.error("--run outside evidence range")
            records=[records[q.run]]
        reports=[{"case":r.get("case") if isinstance(r,dict) else None,"result":assess(r)} for r in records]
        exits=[exit_for_result(r["result"]) for r in reports]
        print(json.dumps({"trust":"UNAUTHENTICATED_INPUT; structural comparison only","exit_meaning":{"0":"exact scoped identity and count/token parity","1":"confirmed mismatch or actual failed/unobserved execution","2":"unknown or unsupported evidence"},"runs":reports},indent=2))
        return 1 if 1 in exits else 2 if 2 in exits else 0
    except (OSError,ValueError,TypeError,KeyError):
        print(json.dumps({"trust":"UNAUTHENTICATED_INPUT","status":"UNKNOWN_INVALID_INPUT"}));return 2
if __name__=="__main__":raise SystemExit(main())
