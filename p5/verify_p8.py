#!/usr/bin/env python3
"""Offline replay of the recorded P8 pre-dispatch decision using safe projections.
This recomputes an evidence structure; it cannot authenticate arbitrary exports,
prove a network call happened, or query Sentry. No SDK or provider dependency.
"""
import argparse,collections,copy,hashlib,json,sys
from pathlib import Path
from types import SimpleNamespace
from pre_dispatch_gate import ALLOW,MISMATCH,UNKNOWN,decide

EVIDENCE_SHA='9b17ec298ef8c2e98b27591aa8176eb0418b026218f832a1dddf9471a8d67b79'
PROJECTION_SHA='daa34b84d4454b1f2eefbe7fa14ba683c15ff62583968812901c3b7e83d091bb'
def check(ok,code):
    if not ok:raise ValueError(code)
def reconstruct(w):
    # The frozen gate was called after observe_request(2), before provider
    # dispatch. Sealed blocked records are intentionally invalidated afterwards.
    # Reconstruct this earlier recorder state from the exact ordered events.
    ev=w['pre_dispatch_events'];refs=w['callback_receipts'];ids={x['native_id'] for x in refs}
    check(len(ev)==9 and ev[0]=={'event':'request','model_index':1} and ev[1]=={'event':'response','model_index':1} and ev[-1]=={'event':'request','model_index':2},'causal-boundary')
    ends={x['id'] for x in ev[2:-1] if x['event']=='callback_end'};check(len(ids)==2 and ends==ids==set(w['text_callback_ids']),'callback-coverage')
    return SimpleNamespace(complete=True,sealed=False,pending=2,base=SimpleNamespace(provider_complete=True,wire=[copy.deepcopy(w['first_native_wire'])],actual=copy.deepcopy(refs)),requests=copy.deepcopy(w['requests']),responses=[copy.deepcopy(w['first_response'])],active_callbacks=set(),finished_callbacks=ends,callback_strings=set(w['text_callback_ids']),events=copy.deepcopy(ev))
def verify_case(case,w):
    check(case['attempt']==w['attempt'] and case['case_record_sha256']==w['case_record_sha256'],'case-binding')
    rec=reconstruct(w);orig=case['original_finished_sdk_snapshot'];used=case['gate_used_sdk_snapshot'];actual=decide(rec,copy.deepcopy(used));before=decide(rec,copy.deepcopy(orig))
    check(actual==(case['gate_decision'],case['gate_reason']),'gate-decision');check(case['pre_dispatch_causal_events']==w['pre_dispatch_events'],'event-projection');
    expected={x['native_id']:x['result_sha256'] for x in rec.base.actual};echo={x['id']:x['content_digest'] for x in rec.requests[1]['messages'] if x['role']=='tool'};map_match=expected==echo
    check(map_match==case['candidate_direct_map_matches'],'direct-comparator')
    check(case['callback_receipts']==[{'call_id':x['native_id'],'callback_span_id':x['observed_sdk_span_id'],'actual_result_digest':x['result_sha256']} for x in rec.base.actual] and {x['call_id']:x['candidate_result_digest'] for x in case['candidate_outgoing_delivery']}==echo,'public-delivery-projection')
    check(case['pre_dispatch_projected_request_digests']==[{k:q[k] for k in ('trace_id','span_id','message_digest','delivery_digest','assistant_semantic_digest')} for q in rec.requests],'request-digest-projection')
    if case['controlled_snapshot_fault']:
        check(map_match and before==(ALLOW,'exact_scoped_pre_dispatch') and actual==(UNKNOWN,'callback_telemetry') and case['snapshot_mutation_applied'] and case['original_snapshot_decision']==[[ALLOW,'exact_scoped_pre_dispatch']],'snapshot-control')
        clone=copy.deepcopy(orig);tools=[s for s in clone if s['attrs']['sentry.op']=='gen_ai.execute_tool'];check(len(tools)==2,'snapshot-tool-scope')
        if case['mode']=='missing_receipt':check(tools[0]['attrs'].pop('trace_assurance.callback_result_digest',None) is not None,'actual-missing-receipt')
        elif case['mode']=='wrong_parent':check(tools[1]['parent_span_id']!='1'*16,'actual-wrong-parent');tools[1]['parent_span_id']='1'*16
        else:raise ValueError('unknown-control')
        check(clone==used,'exact-single-snapshot-mutation')
    else:check(orig==used and actual[0]==(ALLOW if map_match else MISMATCH),'matched-or-fault-control')
    sp=case['sdk_spans'];ids={s['span_id'] for s in sp};root=[s for s in sp if s['is_segment']];gate=[s for s in sp if 'trace_assurance.gate.decision' in s['attributes']]
    check(len(sp)==len(ids)==5 and len(root)==len(gate)==1 and root[0]['span_id']==case['root_span_id'] and gate[0]['span_id']==case['gate_span_id'] and all(s['trace_id']==case['native_trace_id'] for s in sp) and all(s.get('parent_span_id')==root[0]['span_id'] for s in sp if not s['is_segment']),'sdk-graph')
    a=gate[0]['attributes'];allowed=actual[0]==ALLOW;status='ok' if allowed else 'error'
    check(a['trace_assurance.gate.decision']['value']==actual[0] and a['trace_assurance.gate.reason']['value']==actual[1] and a['trace_assurance.gate.dispatch_authorized']['value'] is allowed and gate[0]['status']==root[0]['status']==status==case['gate_span_status'],'sdk-gate-attrs')
    chat_ok=[s for s in sp if s['status']=='ok' and s['attributes']['sentry.op']['value']=='gen_ai.chat'];count=2 if allowed else 1
    check(len(chat_ok)==count==case['actual_native_provider_dispatches'] and case['attempted_model_requests']==2 and case['actual_http_statuses']==[200]*count and (case['actual_second_provider_response_hash'] is not None)==allowed,'provider-count')
    if not allowed:check(case['strict_correct'] is None and case['semantic_correct'] is None and not any(k.startswith('gen_ai.usage.') or k=='gen_ai.response.id' for k in a),'blocked-claims')
    else:check(case['strict_correct'] is False and case['semantic_correct'] is True,'observed-answer')
    usage=[sum(s['attributes'][k]['value'] for s in chat_ok) for k in ('gen_ai.usage.input_tokens','gen_ai.usage.output_tokens','gen_ai.usage.total_tokens')]
    return {'attempt':case['attempt'],'case_id':case['case_id'],'decision':actual[0],'reason':actual[1],'direct_map_matches':map_match,'actual_dispatches':count,'tokens':usage}
def run(evidence,projection,*,pin=True):
    raw=evidence.read_bytes();check(not pin or hashlib.sha256(raw).hexdigest()==EVIDENCE_SHA,'evidence-pin');d=json.loads(raw);pr=projection.read_bytes();check(not pin or hashlib.sha256(pr).hexdigest()==PROJECTION_SHA,'projection-pin');w=json.loads(pr);check(d['schema']=='trace-assurance/p8-local-gate-evidence-v1.1' and w['schema']=='trace-assurance/p8-scoped-projection-v1','schema');check(len(d['cases'])==len(w['cases'])==11,'scope');
    runs=[verify_case(c,p) for c,p in zip(d['cases'],w['cases'])];counts=collections.Counter(r['decision'] for r in runs);tokens=[sum(r['tokens'][i] for r in runs) for i in range(3)];check(counts=={ALLOW:5,MISMATCH:4,UNKNOWN:2} and sum(r['actual_dispatches'] for r in runs)==16 and tokens==[3873,480,4353],'aggregate');return {'scope':'offline structural replay, not hosted readback or proof of arbitrary export authenticity','runs':runs,'count':11,'gate_counts':dict(counts),'attempted_models':22,'actual_provider_dispatches':16,'local_sdk_spans':55,'actual_provider_tokens':tokens,'strict_answer_format_correct':0,'semantic_allowed_correct':5}
def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__);root=Path(__file__).resolve().parent.parent;p.add_argument('--evidence',type=Path,default=root/'evidence/p8-local-gate-evidence-R2.json');p.add_argument('--projection',type=Path,default=root/'evidence/p8-scoped-predispatch-projection.json');a=p.parse_args(argv)
    try:print(json.dumps(run(a.evidence,a.projection),indent=2));return 0
    except (ValueError,KeyError,TypeError,AttributeError,IndexError,UnicodeError,OSError):print(json.dumps({'status':'UNKNOWN_OR_MISMATCHED_EVIDENCE'}));return 2
if __name__=='__main__':raise SystemExit(main())
