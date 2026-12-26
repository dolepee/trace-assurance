#!/usr/bin/env python3
"""Build standalone offline judge replay from the exact approved public P6 source.
Run from repository: python -B build_judge_replay.py . > judge-replay.html
No model, network, account, runtime data or external assets.
"""
import sys, json, hashlib, copy
from pathlib import Path
root=Path(sys.argv[1] if len(sys.argv)>1 else ".").resolve()
PINS={
 "evidence/p6-native-minimized.json":"a0e5b3d1522af382c781d048479f5ca701c5e926",
 "evidence/p6-hosted-readback-redacted.json":"2c78ac1985c4f18ac90ece54fffaf4f8591b7ab8",
 "inspect_delivery.py":"be200a3b5374b7c399d2e281050fb25921e9e662",
 "p5/native_delivery_receipt.py":"a8f073bb09c3cd49d78d1a31e42640b198d1d1ea",
 "p5/assure_p5.py":"5cf5e7027eed5d41dd0578da0030fc51f2344982",
 "p5/tool_identity_assurance.py":"ec26ccc7814be600d11e01b37bb7bde693e9da3f",
}
def pin(path,expected):
 raw=(root/path).read_bytes()
 found=hashlib.sha1(b"blob "+str(len(raw)).encode()+b"\0"+raw).hexdigest()
 if found!=expected: raise SystemExit("Pinned public source mismatch: "+path)
 return raw
raw={p:pin(p,s) for p,s in PINS.items()}
sys.path.insert(0,str(root))
from inspect_delivery import inspect,load
from native_delivery_receipt import evaluate,RES,DEL
x=load(root/"evidence/p6-native-minimized.json")
h=load(root/"evidence/p6-hosted-readback-redacted.json")
checked=inspect(x,h)
def project(x,h,checked):
 out=[]
 for run,cross in zip(x["runs"],checked["runs"]):
  w=run["witness"]; i=w["identity"]; final=w["requests"][1]
  trace=cross["trace_id"]; host={s["id"]:s for s in h["rows"] if s["trace"]==trace}
  reqs={s["id"]:s for s in i["native_wire"][0]["requests"]}
  spans={s["span_id"]:s for s in i["sdk_spans"]}
  local={s["call_id"]:s for s in cross["local_direct_mapping"]}
  tools=[]
  for r in i["actual_reads"]:
   cid=r["native_id"]; q=reqs[cid]; s=spans[r["observed_sdk_span_id"]]; hs=host[s["span_id"]]; d=local[cid]
   tools.append(dict(call=cid,tool=q["name"],args=q["args"]["sha256"],span=s["span_id"],parent=s["parent_span_id"],status=s["status"],actual=r["result_sha256"],sdk=s["attrs"][RES],host=hs[RES],delivered=d["delivered_result_sha256"],bound=r["binding_status"]))
  chats=[dict(span=s["span_id"],parent=spans[s["span_id"]]["parent_span_id"],response=s["response_id"],tokens=s["tokens"],status=spans[s["span_id"]]["status"]) for s in w["responses"]]
  missing=copy.deepcopy(w);missing["requests"].pop();unknown=evaluate(missing)
  assert unknown=="UNKNOWN_NOT_TWO_MODEL_TWO_TOOL_BATCH"
  assert len(tools)==2 and len(chats)==2 and len(spans)==5
  out.append(dict(trace=trace,fault=run["fault_applied"],answer=run["answer"],strictFormat=cross["strict_format"],verdict=evaluate(w),unknown=unknown,tools=tools,chats=chats,finalSpan=final["span_id"],finalDigest=final["delivery_digest"],hostFinalDigest=host[final["span_id"]][DEL],root=next(s["span_id"] for s in spans.values() if s["attrs"]["sentry.op"]=="gen_ai.invoke_agent"),healthy=sum(s["status"]=="ok" for s in spans.values()),spanCount=len(spans)))
 assert [r["verdict"] for r in out]==["DELIVERED_TOOL_RESULT_MISMATCH","EXACT_SCOPED_MODEL_AND_TOOL_DELIVERY"]
 assert all(r["healthy"]==5 for r in out)
 return {"commit":"18e507e2733f0db308851f8a72519ef279d4cd6d","runs":out,"p6":{"fields":checked["witness_fields_compared"],"modelLabels":checked["expected_model_label_checks"],"receipts":checked["non_null_receipt_fields"],"input":checked["input_tokens"],"output":checked["output_tokens"]},"p7":{"workflows":16,"modelCalls":32,"toolCalls":32,"spans":80,"healthy":16,"exact":12,"mismatch":4,"scope":"Published article aggregate, observed on local SDK spans only; not per-case public replay or hosted readback."}}
data=project(x,h,checked)

html="<!doctype html><html lang=en><meta charset=utf-8><meta name=viewport content=\"width=device-width,initial-scale=1\"><meta name=color-scheme content=light><title>Trace Assurance | Delivery Replay</title>\n<style>\n*{box-sizing:border-box}body{margin:0;font:15px/1.55 system-ui,sans-serif;color:#1d2937;background:#f4f7f9}header,main{max-width:1140px;margin:auto;padding:24px}header{padding-top:36px}a{color:#1757ad}a:focus-visible,button:focus-visible,summary:focus-visible{outline:3px solid #f09c39;outline-offset:3px}.eyebrow{font:700 12px system-ui;letter-spacing:.14em;color:#52687b;text-transform:uppercase}h1{font-size:clamp(32px,5vw,54px);line-height:1.03;margin:14px 0;letter-spacing:-.035em;max-width:850px}h2{font-size:24px;margin:0 0 12px}h3{font-size:17px;margin:0 0 4px}.lead{max-width:840px;font-size:17px;color:#42546a}.card{background:white;border:1px solid #d8e1e8;border-radius:15px;padding:20px;margin:0 0 16px;box-shadow:0 2px 8px #15263809}.tabs{display:flex;flex-wrap:wrap;gap:10px;margin:0 0 16px}button{border:1px solid #c0d0df;border-radius:9px;background:#fff;color:#22344a;padding:11px 15px;font:650 15px system-ui;cursor:pointer}button[aria-pressed=true]{background:#142c49;color:white;border-color:#142c49}.metrics{display:grid;grid-template-columns:repeat(auto-fit,minmax(145px,1fr));gap:12px}.metric{background:#eef4f6;padding:15px;border-radius:10px;color:#294459}.metric strong{display:block;font-size:24px;line-height:1.2;margin:0 0 5px}.pill{display:inline-block;font-size:12px;font-weight:750;letter-spacing:.035em;padding:4px 9px;border-radius:50px}.ok{background:#d7f4e3;color:#126039}.bad{background:#ffdfdc;color:#992b27}.unk{background:#faeccb;color:#725419}.tag{background:#eaf0f5;color:#31516a}.split{display:grid;grid-template-columns:1fr 1fr;gap:14px}.lane{border:1px solid #d8e1e8;border-radius:12px;padding:14px}.step{padding:12px 0;border-bottom:1px solid #e9eef2}.step:last-child{border:0}.step label{font-weight:700;color:#40546a;font-size:12px;text-transform:uppercase}.hash,code{font:12px ui-monospace,monospace;overflow-wrap:anywhere;display:block;background:#f3f6f8;border-radius:4px;padding:5px 7px;margin:5px 0}.matchline{font-weight:650;margin:12px 0}.right-arrow{font-size:17px;color:#64788e;margin:5px 0}.subtle{color:#607185;font-size:13px}.heroVerdict{padding:16px 20px;border-left:6px solid #c46045;background:#fff5f2;border-radius:10px;margin:0 0 16px}.heroVerdict.ok{border-color:#25835d;background:#ebf8f0}.heroVerdict.unk{border-color:#cb8c28;background:#fffae8}.heroVerdict h2{margin:4px 0}.summarygrid{display:grid;grid-template-columns:1fr 1fr;gap:14px}.note{border-left:3px solid #83a0ba;padding-left:12px;color:#4e6072}.panel{border-top:1px solid #dce5eb;padding-top:10px}.mono{font-family:ui-monospace,monospace;overflow-wrap:anywhere}.small{font-size:13px}.indented{margin-left:16px}.plain{background:none;padding:0}.lines>p{margin:8px 0}.bar{display:flex;overflow:hidden;border-radius:10px;height:14px;background:#d1d8df}.bar span:first-child{background:#2c8f61;width:75%}.bar span:last-child{background:#be4a44;width:25%}details{margin-top:12px}summary{font-weight:650;cursor:pointer}@media(max-width:720px){header,main{padding:16px}.split,.summarygrid{grid-template-columns:minmax(0,1fr)}.lane{min-width:0;overflow-wrap:anywhere}#build{overflow-wrap:anywhere}.card{padding:15px}}\n</style><header><div class=eyebrow>Trace Assurance · Offline evidence replay</div><h1>Two tool calls succeeded. Which answer can you trust?</h1><p class=lead>Follow an actual recorded tool result from execution to its native call identity, the Sentry SDK span and the value delivered to the model. Both original traces appeared healthy. Only one delivered the correct scoped results.</p><p class=small><span class=\"pill tag\">No login · No API calls</span> <span class=\"pill tag\">Fictional queue data; actual recorded local run</span> <span class=\"pill tag\">Recorded hosted readback, not live Sentry</span></p></header>\n<main><section class=card><div class=eyebrow>01 · Choose evidence</div><div class=tabs role=group aria-label=\"Replay selection\"><button id=fault aria-pressed=true>Actual fault</button><button id=correct aria-pressed=false>Actual correction</button><button id=unknown aria-pressed=false>Synthetic missing boundary</button></div><div id=verdict aria-live=polite></div><div id=metrics class=metrics></div></section>\n<section class=card><div class=eyebrow>02 · Trace the handoff</div><h2>What each call returned vs. what the model received</h2><p class=subtle>Each lane shows the exact callback-result digest, native provider call ID, corresponding SDK and recorded hosted readback, and model-bound result digest. Expand individual receipts to see complete identifiers. A digest comparison is not independent authenticity proof.</p><div id=lanes class=split></div><div id=final></div></section>\n<section class=card><div class=eyebrow>03 · Separate detection and evidence</div><div class=summarygrid><div><h3>Direct local baseline</h3><p id=baseline></p><p class=subtle>Comparing callback and outbound result by call ID detects this fault too. We do not claim Sentry is the only detector.</p></div><div><h3>What Sentry adds</h3><p id=sentry></p><p class=subtle>Recorded span identities, parentage, response IDs, usage, callback and delivery receipts corroborate the execution and model-boundary evidence. No contemporary hosted fetch is performed.</p></div></div></section>\n<section class=card><div class=eyebrow>04 · Additional published local evidence</div><h2>16 original workflows</h2><div class=metrics><div class=metric><strong>16/16</strong>Ordinary health checks</div><div class=metric><strong>12</strong>Exact delivery</div><div class=metric><strong>4</strong>Delivery mismatches</div><div class=metric><strong>80</strong>Local SDK spans</div></div><p class=subtle>32 model calls and 32 tools, plus 16 roots. The direct comparator agreed. This is the published P7 aggregate (<a href=\"https://dev.to/qdee/two-tool-calls-five-green-spans-the-wrong-queue-2kf\">article</a>), local-only as of that publication. Individual case records are not included in this replay. The two P6 traces above are the independently reproducible public pair.</p><div class=bar aria-label=\"12 exact delivery and 4 mismatches\"><span></span><span></span></div></section>\n<section class=card><div class=eyebrow>05 · Reproduce</div><h2>Read the actual evidence; run the verifier offline</h2><p>The page uses a small digest projection generated only after the pinned Python verifier accepts the two exact public witness files and their recorded readback derivative.</p><code>python -B p5/assure_p5.py evidence/p6-native-minimized.json --compare-recorded-pair<br>python -B inspect_delivery.py</code><p><a href=\"https://github.com/dolepee/trace-assurance/tree/18e507e2733f0db308851f8a72519ef279d4cd6d\">Pinned public source</a> · <a href=\"https://github.com/dolepee/trace-assurance/blob/18e507e2733f0db308851f8a72519ef279d4cd6d/evidence/p6-native-minimized.json\">P6 witness</a> · <a href=\"https://github.com/dolepee/trace-assurance/blob/18e507e2733f0db308851f8a72519ef279d4cd6d/evidence/p6-hosted-readback-redacted.json\">Hosted readback derivative</a></p><p class=note>Results are scoped to the recorded two-tool, two-request, nonstreaming experiment. The page does not replay a live agent, authenticate arbitrary imported data, prove fairness, contact Sentry, or claim a general-purpose production observer. The UNKNOWN control is deliberately synthetic. Recorded digests of low-entropy fictional values are guessable and not anonymization.</p><p class=subtle id=build></p></section></main>\n<script type=application/json id=replay-data>__DATA__</script><script>\n\"use strict\";\nconst data=JSON.parse(document.getElementById(\"replay-data\").textContent);\nconst $=id=>document.getElementById(id), esc=s=>String(s??\"Unavailable\").replace(/[&<>\"']/g,c=>({\"&\":\"&amp;\",\"<\":\"&lt;\",\">\":\"&gt;\",'\"':\"&quot;\",\"'\":\"&#39;\"}[c]));\nconst badge=(v,kind)=>'<span class=\"pill '+kind+'\">'+esc(v)+'</span>';\nconst short=s=>s?s.slice(0,12)+\"…\": \"Unavailable\";\nconst code=(label,v)=>\"<label>\"+esc(label)+\"</label><code>\"+esc(v)+\"</code>\";\nfunction compare(r,hidden){\n if(hidden)return {kind:\"unk\",text:\"UNKNOWN — model boundary missing\",matches:0,failures:0,unverified:r.tools.length};\n const rows=r.tools.map(t=>({same:t.actual===t.delivered,bound:t.actual===t.sdk&&t.sdk===t.host}));\n if(r.healthy!==5||rows.length!==2||rows.some(t=>!t.bound)||r.finalDigest!==r.hostFinalDigest||r.tools.some(t=>!t.delivered))return {kind:\"unk\",text:\"UNKNOWN — evidence not sufficient\",matches:0,failures:0,unverified:r.tools.length};\n const mismatches=rows.filter(t=>!t.same).length;\n return {kind:mismatches?\"bad\":\"ok\",text:mismatches?\"DELIVERED TOOL RESULT MISMATCH\":\"EXACT SCOPED MODEL AND TOOL DELIVERY\",matches:rows.length-mismatches,failures:mismatches,unverified:0};\n}\nfunction show(mode){const hidden=mode===\"unknown\",r=data.runs[mode===\"correct\"?1:0],v=compare(r,hidden);\n for(const id of [\"fault\",\"correct\",\"unknown\"])$(id).setAttribute(\"aria-pressed\",String(mode===id));\n $(\"verdict\").innerHTML='<div class=\"heroVerdict '+v.kind+'\">'+badge(hidden?\"Synthetic control\":\"Recorded P6 run\",hidden?\"unk\":\"tag\")+'<h2>'+esc(v.text)+'</h2><p>'+esc(hidden?\"The final outbound request is withheld from the verifier. Real result receipts and healthy spans remain, but delivery cannot be certified. This is not a third actual run.\":r.answer)+'</p>'+(!hidden?'<p class=subtle>Recorded model reply; strict A/B answer format was not met. Delivery alone does not certify answer correctness.</p>':'')+'<p class=\"mono small\">'+esc(hidden?r.unknown:r.verdict)+'</p></div>';\n $(\"metrics\").innerHTML='<div class=metric><strong>'+r.healthy+'/'+r.spanCount+'</strong>Green SDK spans</div><div class=metric><strong>'+v.matches+'/2</strong>Verified result matches</div><div class=metric><strong>'+v.failures+'</strong>Confirmed mismatches</div><div class=metric><strong>'+v.unverified+'</strong>Unverified results</div>';\n $(\"lanes\").innerHTML=r.tools.map((t,i)=>'<article class=lane><h3>Tool '+(i+1)+' · '+esc(t.tool)+'</h3><p class=subtle>Native call '+esc(t.call)+'</p><div class=step><label>1 · Execution returned result</label><p class=mono>'+esc(short(t.actual))+'</p>'+badge(\"Callback captured\",\"ok\")+'</div><div class=step><label>2 · Native invocation identity</label><p class=mono>'+esc(t.call)+'</p>'+badge(t.bound,\"ok\")+'</div><div class=step><label>3 · SDK span / recorded hosted receipt</label><p class=mono>'+esc(t.span)+'</p>'+badge(t.actual===t.sdk&&t.sdk===t.host?\"Callback digests agree\":\"Receipt not verified\",t.actual===t.sdk&&t.sdk===t.host?\"ok\":\"unk\")+'</div><div class=step><label>4 · Model-bound delivered result</label><p class=mono>'+esc(hidden?\"Withheld\":short(t.delivered))+'</p>'+badge(hidden?\"Unknown delivery\":t.actual===t.delivered?\"Matches callback\":\"Different digest\",hidden?\"unk\":t.actual===t.delivered?\"ok\":\"bad\")+'</div><details><summary>Exact identifiers and receipts</summary>'+code(\"Native argument SHA-256\",t.args)+code(\"Execution result SHA-256\",t.actual)+code(\"SDK callback digest\",t.sdk)+code(\"Recorded hosted callback digest\",t.host)+code(\"Delivered result SHA-256\",hidden?null:t.delivered)+code(\"SDK parent span\",t.parent)+'</details></article>').join(\"\");\n $(\"final\").innerHTML='<div class=panel><p><strong>Trace identity:</strong> <span class=mono>'+esc(r.trace)+'</span></p><p><strong>Root:</strong> <span class=mono>'+esc(r.root)+'</span></p><p><strong>Final model span:</strong> <span class=mono>'+esc(r.finalSpan)+'</span></p>'+badge(hidden?\"Outbound capture withheld; cannot compare final receipt\":r.finalDigest===r.hostFinalDigest?\"Final captured delivery digest agrees with recorded hosted receipt\":\"Final receipt unavailable\",hidden?\"unk\":r.finalDigest===r.hostFinalDigest?\"ok\":\"unk\")+'<details><summary>Exact final delivery receipts and model calls</summary>'+code(\"Final outbound delivery digest\",hidden?null:r.finalDigest)+code(\"Recorded hosted final-chat delivery digest\",r.hostFinalDigest)+r.chats.map((c,i)=>code(\"Model \"+(i+1)+\" · span \"+c.span+\" · tokens \"+c.tokens.join(\" input / \")+\" output\",c.response)).join(\"\")+'</details></div>';\n $(\"baseline\").textContent=hidden?\"UNKNOWN: no actual outbound result to compare.\":v.failures?\"Both direct callback/result checks detect the swapped delivery.\":\"Both callback/result checks agree.\";\n $(\"sentry\").textContent=hidden?\"The recorded SDK and hosted evidence still match their original observations, but they cannot replace the deliberately omitted actual model-boundary evidence.\":\"The recorded five green spans agree with their hosted derivative; this links native call identity, callback results and the final model request. The direct map determines the mismatch or match.\";\n $(\"build\").textContent=\"P6 cross-check: \"+data.p6.fields+\" witness-backed fields, \"+data.p6.modelLabels+\" expected model-label fields, \"+data.p6.receipts+\" non-null receipt fields; \"+data.p6.input+\" input + \"+data.p6.output+\" output tokens across the pair. Source commit \"+data.commit+\".\";\n}\nfor(const id of [\"fault\",\"correct\",\"unknown\"])$(id).addEventListener(\"click\",()=>show(id));show(\"fault\");\n</script></html>"
# Optional P8 local native proof. The default P6 replay stays byte-identical.
import html as _html
import collections as _collections
import re as _re
from assure_p5 import strict_pairs as _strict_pairs, reject_constant as _reject_constant

P8_PATH="evidence/p8-local-gate-evidence-R2.json"
P8_PIN="9b17ec298ef8c2e98b27591aa8176eb0418b026218f832a1dddf9471a8d67b79"
def _need(test, why):
 if not test: raise ValueError("P8 evidence refused: "+why)
def _digest(s):
 return type(s) is str and _re.fullmatch(r"[0-9a-f]{64}",s) is not None and set(s)!={"0"}
def _attribute(span,name):
 return span["attributes"].get(name,{}).get("value")
def project_p8(raw):
 _need(hashlib.sha256(raw).hexdigest()==P8_PIN,"source pin")
 a=json.loads(raw,object_pairs_hook=_strict_pairs,parse_constant=_reject_constant)
 _need(a["schema"]=="trace-assurance/p8-local-gate-evidence-v1.1","schema")
 summary=a["summary"]; cases=a["cases"]; rows=[]; all_ids=set(); traces=set(); counts=_collections.Counter(); totals=[0,0,0]; attempted=0; dispatches=0; semantic=0; strict=0
 _need(len(cases)==11 and [c["attempt"] for c in cases]==list(range(1,12)),"workflow population")
 for c in cases:
  trace=c["native_trace_id"]; attempt=c["attempt"]; gate=c["gate_decision"]; allowed=gate=="ALLOW"
  _need(gate in {"ALLOW","BLOCK_MISMATCH","BLOCK_UNKNOWN"} and trace not in traces and _re.fullmatch(r"[0-9a-f]{32}",trace),"trace/gate identity")
  traces.add(trace); counts[gate]+=1
  callback=c["callback_receipts"]; outgoing=c["candidate_outgoing_delivery"]
  _need(len(callback)==len(outgoing)==2 and len({r["call_id"] for r in callback})==len({r["call_id"] for r in outgoing})==2,"two individual call identities")
  cm={r["call_id"]:r for r in callback}; om={r["call_id"]:r for r in outgoing}; _need(cm.keys()==om.keys(),"candidate call scope")
  pairs=[]
  for cid,r in cm.items():
   actual=r["actual_result_digest"]; candidate=om[cid]["candidate_result_digest"]
   _need(_digest(actual) and _digest(candidate),"exact result digest")
   pairs.append({"call":cid,"actual":actual,"candidate":candidate,"match":actual==candidate})
  direct=all(r["match"] for r in pairs)
  _need(c["candidate_direct_map_matches"] is direct,"direct comparator replay")
  controlled=c["controlled_snapshot_fault"]
  _need(type(controlled) is bool and c["snapshot_mutation_applied"] is controlled,"snapshot control provenance")
  if controlled:
   _need(direct and gate=="BLOCK_UNKNOWN" and c["mode"] in {"missing_receipt","wrong_parent"} and c["gate_reason"]=="callback_telemetry" and c["original_snapshot_decision"]==[["ALLOW","exact_scoped_pre_dispatch"]] and c["gate_used_sdk_snapshot"]!=c["original_finished_sdk_snapshot"],"telemetry-only controlled unknown")
  else:
   _need(c["gate_used_sdk_snapshot"]==c["original_finished_sdk_snapshot"] and c["original_snapshot_decision"]==[],"unaltered telemetry scope")
   _need((gate,c["gate_reason"])==(("ALLOW","exact_scoped_pre_dispatch") if direct else ("BLOCK_MISMATCH","delivered_result")),"gate/direct parity")
  _need(c["dispatch_authorized"] is allowed and c["attempted_model_requests"]==2 and _digest(c["actual_first_provider_response_hash"]),"first provider attempt")
  second=c["actual_second_provider_response_hash"]
  _need((_digest(second) if allowed else second is None),"actual second provider dispatch")
  count=1+int(allowed)
  _need(c["actual_native_provider_dispatches"]==count and c["actual_http_statuses"]==[200]*count,"provider counts")
  _need((type(c["semantic_correct"]) is bool and type(c["strict_correct"]) is bool) if allowed else (c["semantic_correct"] is None and c["strict_correct"] is None),"answer metrics scope")
  if allowed:
   semantic+=int(c["semantic_correct"]); strict+=int(c["strict_correct"])
  spans=c["sdk_spans"]; _need(len(spans)==5 and all(s["trace_id"]==trace for s in spans),"SDK scope")
  by={s["span_id"]:s for s in spans}
  _need(len(by)==5 and c["gate_span_id"] in by and c["root_span_id"] in by and not all_ids.intersection(by),"unique span scope")
  all_ids.update(by)
  _need(all(r["callback_span_id"] in by and _attribute(by[r["callback_span_id"]],"gen_ai.operation.name")=="execute_tool" for r in callback),"callback spans")
  chats=[s for s in spans if _attribute(s,"gen_ai.operation.name")=="chat"]; gate_span=by[c["gate_span_id"]]
  _need(len(chats)==2 and gate_span in chats and _attribute(gate_span,"trace_assurance.gate.decision")==gate and _attribute(gate_span,"trace_assurance.gate.dispatch_authorized") is allowed and _attribute(gate_span,"trace_assurance.gate.reason")==c["gate_reason"] and gate_span["status"]==c["gate_span_status"]==("ok" if allowed else "error"),"attempted gate span")
  actual_chats=[s for s in chats if _attribute(s,"gen_ai.response.id") is not None]
  _need(len(actual_chats)==count and (gate_span in actual_chats)==allowed,"attempt vs provider span")
  for s in actual_chats:
   t=[_attribute(s,"gen_ai.usage."+part+"_tokens") for part in ["input","output","total"]]
   _need(all(type(v) is int and v>=0 for v in t) and t[0]+t[1]==t[2],"actual model token accounting")
   totals=[sum(z) for z in zip(totals,t)]
  if not allowed:
   _need(all(_attribute(gate_span,"gen_ai.usage."+part+"_tokens") is None for part in ["input","output","total"]),"no fabricated blocked-call token count")
  ev=c["pre_dispatch_causal_events"]; _need(ev[0]=={"event":"request","model_index":1} and ev[1]=={"event":"response","model_index":1} and ev[-1]=={"event":"request","model_index":2},"candidate request ordering")
  for cid in cm:
   indices=[]
   for event in ("callback_start","callback_result","callback_end"):
    ix=[i for i,v in enumerate(ev) if v=={"event":event,"id":cid}]
    _need(len(ix)==1,"callback lifecycle")
    indices.append(ix[0])
   _need(1<indices[0]<indices[1]<indices[2]<len(ev)-1,"callbacks before second request attempt")
  req=c["pre_dispatch_projected_request_digests"]
  _need(len(req)==2 and req[1]["span_id"]==c["gate_span_id"] and all(r["trace_id"]==trace and all(_digest(r[k]) for k in ("assistant_semantic_digest","delivery_digest","message_digest")) for r in req),"candidate trace binding")
  attempted+=2;dispatches+=count
  rows.append({"attempt":attempt,"case":c["case_id"],"mode":c["mode"],"gate":gate,"reason":c["gate_reason"],"direct":direct,"dispatches":count,"candidate_second":allowed,"semantic":c["semantic_correct"],"strict":c["strict_correct"],"trace":trace,"gate_span":c["gate_span_id"],"pairs":pairs})
 _need(dict(counts)=={"ALLOW":5,"BLOCK_MISMATCH":4,"BLOCK_UNKNOWN":2} and summary["gate_counts"]==dict(counts),"gate totals")
 _need((attempted,dispatches,len(all_ids),len(traces),semantic,strict)==(22,16,55,11,5,0),"derived distinct attempts, dispatches, spans and correctness")
 _need(summary["attempted_model_requests"]==attempted and summary["actual_provider_dispatches"]==dispatches and summary["span_count"]==len(all_ids) and summary["trace_count"]==len(traces),"summary consistency")
 _need(summary["actual_chat_usage"]==dict(zip(("input_tokens","output_tokens","total_tokens"),totals)) and totals==[3873,480,4353],"actual chat token totals")
 _need("no P8 hosted upload" in summary["scope"] and "Not production prevalence" in summary["scope"],"local evidence scope")
 return {"rows":rows,"counts":dict(counts),"attempts":attempted,"dispatches":dispatches,"spans":len(all_ids),"workflows":len(traces),"semantic":semantic,"strict":strict,"input":totals[0],"output":totals[1],"source":P8_PIN}
def render_p8(d):
 e=lambda x:_html.escape(str(x),quote=True)
 modes={"controlled_completion_order":"Swapped by completion order","healthy_by_id":"Healthy by native ID","missing_receipt":"Missing callback receipt","wrong_parent":"Wrong callback parent"}
 labels={"ALLOW":"ALLOW","BLOCK_MISMATCH":"BLOCK · mismatch","BLOCK_UNKNOWN":"BLOCK · unknown"}
 kinds={"ALLOW":"ok","BLOCK_MISMATCH":"bad","BLOCK_UNKNOWN":"unk"}
 rows=[]
 for r in d["rows"]:
  pairs="".join("<p><strong>Call "+e(p["call"])+"</strong><br>Callback SHA-256: <code>"+e(p["actual"])+"</code>Candidate SHA-256 (not necessarily dispatched): <code>"+e(p["candidate"])+"</code>"+("MATCH" if p["match"] else "MISMATCH")+"</p>" for p in r["pairs"])
  details="<details><summary>Exact local receipts</summary><p>Trace <code>"+e(r["trace"])+"</code>Gate span <code>"+e(r["gate_span"])+"</code>Gate reason "+e(r["reason"])+"</p>"+pairs+"</details>"
  answer=("Correct queue; strict form not met" if r["semantic"] and not r["strict"] else "Correct queue; strict form met" if r["semantic"] else "Incorrect semantic answer") if r["candidate_second"] else "No second provider reply"
  rows.append("<tr data-p8-attempt=\""+e(r["attempt"])+"\"><th scope=row>"+e(r["attempt"])+". "+e(r["case"])+"</th><td>"+e(modes[r["mode"]])+"</td><td>"+("MATCH" if r["direct"] else "MISMATCH")+"</td><td><span class=\"pill "+kinds[r["gate"]]+"\">"+labels[r["gate"]]+"</span></td><td>"+e(r["dispatches"])+"/2</td><td>"+e(answer)+details+"</td></tr>")
 metrics="".join("<div class=metric><strong>"+str(n)+"</strong>"+label+"</div>" for label,n in (("Local native workflows",d["workflows"]),("Actual provider dispatches",d["dispatches"]),("Attempted model requests",d["attempts"]),("SDK spans",d["spans"])))
 return """<section class=card id=p8><div class=eyebrow>00 · Prospective pre-dispatch gate / local native evidence</div><h2>Stop the wrong delivery before the second model request.</h2><p class=note>Controlled local runs using fictional queue data; P8 hosted indexing is not claimed. These are separate from the P6 replay and P7 aggregate.</p><div class=metrics>"""+metrics+"""</div><p style="display:flex;flex-wrap:wrap;gap:10px"><span class="pill bad">4 mismatches blocked</span><span class="pill unk">2 telemetry-only unknowns blocked</span><span class="pill ok">5 healthy allowed</span></p><p><strong>11 first dispatches + 5 second dispatches = 16 actual provider calls.</strong> Six attempted second chat spans did not dispatch; 55 SDK spans are not 55 calls. Five allowed workflows selected the correct queue semantically; strict exact A/B format was 0/5. Blocked answers are absent.</p><p class=small>The direct candidate-result comparator matched the four mismatches; the two unknowns deliberately removed or damaged callback telemetry while the direct map still matched. They are controlled evidence-integrity cases, not actual Sentry server outages. No claim of production prevalence or a hypothetical wrong answer in a blocked P8 workflow.</p><details><summary>Inspect 11 individual local cases and exact candidate receipts</summary><div style="overflow:auto"><table style="border-collapse:collapse;min-width:860px;width:100%;font-size:13px" cellspacing=0 cellpadding=8 border=1><thead><tr><th scope=col>Attempt</th><th scope=col>Control</th><th scope=col>Direct map</th><th scope=col>Gate</th><th scope=col>Actual / attempted calls</th><th scope=col>Application result</th></tr></thead><tbody>"""+''.join(rows)+"""</tbody></table></div></details><details><summary>Exact local evidence provenance</summary><p>Source: <a href="evidence/p8-local-gate-evidence-R2.json">P8 public-safe projection</a>. The builder pins and re-derives direct maps, actual-vs-attempted dispatches, gate outcomes, 55 span identities, callback ordering and answer denominators from this source. It does not contact a model or Sentry. Source SHA-256 <code>"""+e(d["source"])+"""</code>Actual dispatched chat usage: """+e(d["input"])+""" input + """+e(d["output"])+""" output tokens. Original full responses and SDK envelopes are not embedded; no hosted authenticity or current state claim.</p></details></section>"""

if len(sys.argv)>2:
 _need(sys.argv[2:]==["--p8"],"only --p8 is supported")
 p8=project_p8((root/P8_PATH).read_bytes())
 _need(html.count("<main>")==1,"stable replay insertion point")
 html=html.replace("<main>","<main>"+render_p8(p8),1)

print(html.replace('__DATA__',json.dumps(data,ensure_ascii=True,separators=(',',':')).replace('<','\\u003c')))
