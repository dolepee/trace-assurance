"""Offline checks of six published P9 digest-only case projections.
Validates internal consistency and typed observed receipts; does not authenticate
native capture or independently reproduce withheld raw bytes. No SDK/network.
"""
import hashlib,json,re,sys
from collections import Counter
from pathlib import Path
PIN="6b6baf9e6f40682c2e0c7515ee6227fd42a4b35047eb8fc95af027ae95df608f"
SCHEDULE=[("H01","controlled_completion_order"),("H01","healthy_by_id"),("H03","controlled_completion_order"),("H03","healthy_by_id"),("H02","missing_receipt"),("H04","wrong_parent")]
ALLOW=["ALLOW","exact_scoped_pre_dispatch"]
MISMATCH=["BLOCK_MISMATCH","delivered_result"]
UNKNOWN=["BLOCK_UNKNOWN","callback_telemetry"]
def need(ok,msg):
    if not ok:raise ValueError(msg)
def hexid(x,n=64):return isinstance(x,str) and re.fullmatch("[0-9a-f]{%d}"%n,x) is not None
def mapping(rows):
    need(type(rows) is list and len(rows)==2,"two result rows")
    need(all(set(x)=={"id","content_sha256"} and isinstance(x["id"],str) and re.fullmatch("[A-Za-z0-9-]{1,100}",x["id"]) and hexid(x["content_sha256"]) for x in rows),"digest row shape")
    m={x["id"]:x["content_sha256"] for x in rows};need(len(m)==2,"distinct IDs");return m
def verify(x):
    need(x["schema"]=="p9-scoped-recovery-public-projection-v1" and len(x["cases"])==6,"schema/count")
    ids=set();traces=set();ops=Counter();usage=Counter();counts=Counter()
    for i,(r,expected) in enumerate(zip(x["cases"],SCHEDULE),1):
        need(r["attempt"]==i and (r["case_id"],r["mode"])==expected and r["gate_qualified"] is True,"schedule/qualified")
        callback=mapping(r["actual_callback_digests"]);candidate=mapping(r["candidate_delivered_digests"]);final=mapping(r["final_attempted_delivery_digests"])
        need(set(callback)==set(candidate)==set(final) and len(set(callback.values()))==2 and final==callback and r["final_attempted_map"]=="MATCH","final mapping")
        swapped=candidate!=callback
        need(r["candidate_map"]==("MISMATCH" if swapped else "MATCH"),"candidate map")
        need(all(hexid(r[k]) for k in ("candidate_body_sha256","healthy_original_body_sha256","sealed_case_sha256")),"raw digest shape")
        mode=r["mode"];recover=mode=="controlled_completion_order";unknown=mode in ("missing_receipt","wrong_parent")
        need(type(r["controlled_snapshot_fault"]) is bool and r["controlled_snapshot_fault"]==unknown,"observer test label")
        if recover:
            need(swapped and set(candidate.values())==set(callback.values()) and r["candidate_decision"]==MISMATCH and r["recovery_outcome"]=="RECOVERED_BEFORE_DISPATCH" and r["repaired_decision"]==ALLOW and r["repaired_body_sha256"]==r["healthy_original_body_sha256"] and r["candidate_body_sha256"]!=r["repaired_body_sha256"] and r["repaired_equals_healthy_original"] is True,"exact two-way recovery record")
            counts["recovered_before_dispatch"]+=1
        else:
            need(not swapped and r["recovery_outcome"]=="NOT_ATTEMPTED" and r["repaired_body_sha256"] is None and r["repaired_decision"] is None and r["repaired_equals_healthy_original"] is False and r["candidate_body_sha256"]==r["healthy_original_body_sha256"],"unchanged candidate")
            need(r["candidate_decision"]==(UNKNOWN if unknown else ALLOW),"unchanged candidate gate");counts["unknown_blocked" if unknown else "unchanged_allow"]+=1
        expected_gate=UNKNOWN if unknown else ALLOW
        need(r["gate_decision"]==expected_gate and r["attempted_model_requests"]==2 and r["actual_provider_dispatches"]==(1 if unknown else 2),"dispatch count")
        need(r["native_complete"] is (not unknown),"native completion")
        need(r["semantic_correct"] is (None if unknown else True) and r["strict_correct"] is (None if unknown else False),"answer accounting")
        need(r["strict_verifier_verdict"].startswith("UNKNOWN") if unknown else r["strict_verifier_verdict"]=="EXACT_SCOPED_MODEL_AND_TOOL_DELIVERY","legacy verifier")
        original=r["gate_snapshot_original"];used=r["gate_snapshot_used"];need(len(original)==len(used)==3,"snapshot length")
        if unknown:
            need(r["original_snapshot_decision"]==[ALLOW] and r["snapshot_mutation_applied"] is True,"observer original valid")
            import copy
            mutated=copy.deepcopy(original);tools=[s for s in mutated if s["attrs"].get("sentry.op")=="gen_ai.execute_tool"];need(len(tools)==2,"two tools")
            if mode=="missing_receipt":tools[0]["attrs"].pop("trace_assurance.callback_result_digest")
            else:tools[1]["parent_span_id"]="1"*16
            need(mutated==used and used!=original,"exact observer-only mutation")
        else:need(original==used and r["snapshot_mutation_applied"] is False,"genuine unchanged snapshot")
        spans=r["actual_minimized_sdk_spans"];need(len(spans)==5,"five SDK spans")
        tids={s["trace_id"] for s in spans};need(len(tids)==1 and all(hexid(t,32) and t not in traces for t in tids),"unique trace")
        traces.update(tids)
        roots=[s for s in spans if s["is_segment"]];need(len(roots)==1,"root")
        root=roots[0];gate=[];okchat=0;tool_receipts={}
        for s in spans:
            pair=(s["trace_id"],s["span_id"]);need(hexid(s["span_id"],16) and pair not in ids and s["end_timestamp"]>=s["start_timestamp"] and (s is root or s["parent_span_id"]==root["span_id"]),"span identity/ancestry/timing")
            ids.add(pair);a={k:v["value"] for k,v in s["attributes"].items()};op=a["sentry.op"];ops[op]+=1
            if op=="gen_ai.chat" and s["status"]=="ok":
                okchat+=1
                need(isinstance(a["gen_ai.response.id"],str),"real chat response")
                for name in ("input_tokens","output_tokens","total_tokens"):usage[name]+=a["gen_ai.usage."+name]
            if op=="gen_ai.execute_tool":tool_receipts[a["gen_ai.tool.call.id"]]=a["trace_assurance.callback_result_digest"]
            if "trace_assurance.gate.decision" in a:gate.append((s,a))
        need(tool_receipts==callback and len(gate)==1 and okchat==r["actual_provider_dispatches"],"SDK callback/chat crosscheck")
        s,a=gate[0]
        need(a["trace_assurance.gate.decision"]==expected_gate[0] and a["trace_assurance.gate.reason"]==expected_gate[1] and a["trace_assurance.gate.dispatch_authorized"] is (not unknown),"SDK gate")
        need(a["trace_assurance.recovery.candidate_decision"]==r["candidate_decision"][0] and a["trace_assurance.recovery.candidate_reason"]==r["candidate_decision"][1] and a["trace_assurance.recovery.candidate_sha256"]==r["candidate_body_sha256"] and a["trace_assurance.recovery.outcome"]==r["recovery_outcome"] and a.get("trace_assurance.recovery.repaired_sha256")==r["repaired_body_sha256"],"SDK recovery metadata")
        need(root["status"]==s["status"]==("error" if unknown else "ok"),"gate/root status")
        if unknown:need("gen_ai.response.id" not in a and not any(k.startswith("gen_ai.usage.") for k in a),"blocked attempted chat no response/tokens")
        else:need("gen_ai.response.id" in a and len(r["native_usage"])==2,"allowed response")
        need(len(r["native_usage"])==r["actual_provider_dispatches"],"native usage length")
    need(len(ids)==30 and len(traces)==6 and ops=={"gen_ai.chat":12,"gen_ai.execute_tool":12,"gen_ai.invoke_agent":6},"span totals")
    need(usage=={"input_tokens":2472,"output_tokens":272,"total_tokens":2744} and counts=={"recovered_before_dispatch":2,"unchanged_allow":2,"unknown_blocked":2},"aggregate observed totals")
    need(x["summary"]["actual_chat_usage"]==dict(usage) and x["summary"]["actual_provider_dispatches"]==10 and x["summary"]["attempted_model_requests"]==12,"summary")
    return {"status":"PASS_STRUCTURAL_DIGEST_PROJECTION","cases":6,"attempted":12,"actual":10,"spans":30,"recovered":2,"unchanged":2,"unknown":2,"native_raw_bytes_independently_recomputed":False}
if __name__=="__main__":
    path=Path(sys.argv[1]) if len(sys.argv)==2 else Path(__file__).resolve().parent.parent/"evidence/p9-local-recovery-evidence.json"
    raw=path.read_bytes();need(hashlib.sha256(raw).hexdigest()==PIN,"exact public projection pin");print(json.dumps(verify(json.loads(raw)),sort_keys=True))
