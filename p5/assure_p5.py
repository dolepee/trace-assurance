"""Offline evidence verifier. No network, SDK, model or keys."""
import argparse,json,sys
from pathlib import Path
from native_delivery_receipt import evaluate,message_view,digest,RPSEM
EXACT="EXACT_SCOPED_MODEL_AND_TOOL_DELIVERY"
BAD={"BASE_TOOL_IDENTITY_CONFIRMED_MISMATCH","CAPTURED_ANCESTRY_MISMATCH","MODEL_SPAN_IDENTITY_MISMATCH","MODEL_SPAN_LINK_MISMATCH","MODEL_RESPONSE_ID_MISMATCH","PER_RESPONSE_USAGE_MISMATCH","CAPTURED_MODEL_REQUEST_DIGEST_MISMATCH","CAPTURED_ASSISTANT_PROJECTION_MISMATCH","INDEPENDENT_PROVIDER_CALL_MISMATCH","DELIVERY_ID_MISMATCH","CAPTURED_CALLBACK_RESULT_DIGEST_MISMATCH","DELIVERED_TOOL_RESULT_MISMATCH"}
def strict_pairs(pairs):
 out={}
 for key,value in pairs:
  if key in out:raise ValueError("duplicate JSON key")
  out[key]=value
 return out

def reject_constant(value):raise ValueError("non-JSON constant")

def recorded_answer(run,verdict):
 # Explicitly bound to the original native final assistant projection and
 # corresponding SDK response projection digest. Structural, not authentication.
 answer=run["answer"]
 if not isinstance(answer,str) or not answer or len(answer)>4096:raise ValueError("answer scope")
 witness=run["witness"];resp=witness["responses"][1]
 projected=message_view({"role":"assistant","content":answer})
 if resp["finish_reason"]!="stop" or projected!=resp["assistant"]:raise ValueError("answer witness mismatch")
 linked=[s for s in witness["identity"]["sdk_spans"] if s["span_id"]==resp["span_id"] and s["trace_id"]==resp["trace_id"]]
 if len(linked)!=1 or linked[0]["attrs"].get(RPSEM)!=digest(projected):raise ValueError("answer SDK projection mismatch")
 exact_format=answer.strip() in {"A","B"}
 # Original fixture's answer_correct field explicitly tested strip()=="A".
 exact_correct=answer.strip()=="A"
 if type(run["answer_correct"]) is not bool or run["answer_correct"]!=exact_correct:raise ValueError("strict answer flag mismatch")
 observed_mismatch=verdict=="DELIVERED_TOOL_RESULT_MISMATCH"
 if type(run["fault_applied"]) is not bool or run["fault_applied"]!=observed_mismatch or run["verdict"]!=verdict:raise ValueError("outer verdict/fault marker mismatch")
 direction={"A":"A","B":"B","Queue A has more open tickets.":"A","Queue B has more open tickets.":"B"}.get(answer.strip())
 return {"answer":answer,"strict_format":exact_format,"strict_correct":exact_correct,"semantic_direction":direction,"observed_delivery_mismatch":observed_mismatch}

def matched_fixture(run):
 witness=run["witness"];identity=witness["identity"]
 return (witness["requests"][0]["message_digest"], sorted((r["tool"],r["args"]["sha256"],r["result_sha256"]) for r in identity["actual_reads"]))

def main(args=None):
 p=argparse.ArgumentParser(description="Verify exact scoped recorded delivery evidence offline")
 p.add_argument("file",type=Path);p.add_argument("--compare-recorded-pair",action="store_true");p.add_argument("--run",type=int);q=p.parse_args(args)
 try:
  if q.file.stat().st_size>2*1024*1024:raise ValueError("size")
  doc=json.loads(q.file.read_text(),object_pairs_hook=strict_pairs,parse_constant=reject_constant);runs=doc.get("runs")
  if q.compare_recorded_pair:
   if q.run is not None or not isinstance(runs,list) or [r["mode"] for r in runs]!=["controlled_completion_order","healthy_by_id"]:raise ValueError("pair scope")
   if set(doc)!={"scope","qualified_delivery_comparison","application_answer_flip_observed","setup_ms","total_ms","runs"} or any(set(r)!={"mode","effect_times","fault_applied","answer","answer_correct","wall_ms","witness","verdict"} for r in runs):raise ValueError("recorded pair fields")
   result=[evaluate(r["witness"]) for r in runs]
   if result!=["DELIVERED_TOOL_RESULT_MISMATCH",EXACT]:raise ValueError("pair delivery scope")
   if matched_fixture(runs[0])!=matched_fixture(runs[1]) or runs[0]["witness"]["requests"][0]["trace_id"]==runs[1]["witness"]["requests"][0]["trace_id"]:raise ValueError("pair fixture mismatch")
   bound=[recorded_answer(r,v) for r,v in zip(runs,result)]
   strict_flip=not bound[0]["strict_correct"] and bound[1]["strict_correct"]
   if doc.get("qualified_delivery_comparison") is not True or type(doc.get("application_answer_flip_observed")) is not bool or doc["application_answer_flip_observed"]!=strict_flip:raise ValueError("outer pair flags mismatch")
   directions=[b["semantic_direction"] for b in bound]
   print(json.dumps({"scope":"UNAUTHENTICATED_RECORD_STRUCTURAL_REVIEW_ONLY","recorded_pair_matches_expected":True,"matched_initial_request_and_callback_fixture":True,"results":result,"actual_recorded_answers":[b["answer"] for b in bound],"strict_exact_format":[b["strict_format"] for b in bound],"strict_expected_A_correct":[b["strict_correct"] for b in bound],"strict_answer_flip_observed":strict_flip,"semantic_direction":directions,"semantic_B_to_A_observed":directions==["B","A"],"observed_delivery_mismatch":[b["observed_delivery_mismatch"] for b in bound],"hosted":"NOT_ESTABLISHED_BY_OFFLINE_VERIFIER"},indent=2))
   return 0
  if isinstance(runs,list):
   if q.run is None or not 0<=q.run<len(runs):raise ValueError("select run")
   witness=runs[q.run]["witness"]
  else:
   if q.run is not None:raise ValueError("not a run list")
   witness=doc.get("witness",doc)
  verdict=evaluate(witness);print(json.dumps({"scope":"UNAUTHENTICATED_RECORD_STRUCTURAL_REVIEW_ONLY","verdict":verdict}))
  return 0 if verdict==EXACT else 1 if verdict in BAD else 2
 except (ValueError,OSError,KeyError,TypeError,AttributeError,IndexError,RecursionError):
  print(json.dumps({"scope":"UNAUTHENTICATED_RECORD_STRUCTURAL_REVIEW_ONLY","verdict":"UNKNOWN_INVALID_INPUT"}));return 2
if __name__=="__main__":raise SystemExit(main())
