#!/usr/bin/env python3
"""One-command standard-library checks for the recorded P6, fresh P7, P8 and P9.
No live provider or Sentry access. Offline checking is not event authentication.
"""
import collections,hashlib,json,subprocess,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parent

def p7_summary():
    raw=(ROOT/'evidence/p7-fresh-indexed-summary.json').read_bytes()
    if hashlib.sha256(raw).hexdigest()!='a88e93034fbfdc3fba117c007ffbed88ee7cf039d740d4eac4e23ac713da75bd':raise ValueError('P7 summary pin')
    d=json.loads(raw);rows=d['cases'];counts=collections.Counter(x['strict_verifier_verdict'] for x in rows)
    expected={'DELIVERED_TOOL_RESULT_MISMATCH':4,'EXACT_SCOPED_MODEL_AND_TOOL_DELIVERY':12};usage={k:sum(x['native_usage'][k] for x in rows) for k in ('prompt_tokens','completion_tokens','total_tokens')}
    ok=(len(rows)==16 and len({x['native_trace_id'] for x in rows})==16 and all(x['local_sdk_span_count']==5 and x['ordinary_trace_baseline']=='GREEN' and x['strict_answer_correct'] is False and x['native_dispatches']==2 and ((x['direct_mapping_result']=='MISMATCH')==(x['strict_verifier_verdict']=='DELIVERED_TOOL_RESULT_MISMATCH')) for x in rows) and counts==expected and usage=={'prompt_tokens':8110,'completion_tokens':767,'total_tokens':8877})
    if not ok:raise ValueError('P7 recorded summary mismatch')
    print(json.dumps({'P7_fresh_recorded_summary':'MATCH','traces':16,'local_sdk_spans':80,'actual_native_dispatches':32,'controlled_delivery_mismatches':4,'scope':'pinned summary consistency only, not independent hosted readback'}))
def p8_hosted_summary():
    raw=(ROOT/'evidence/p8-hosted-graph-summary.json').read_bytes()
    if hashlib.sha256(raw).hexdigest()!='3a9c3e2c184f0cb29f56b2ce7365ac6e9353bd850246c4af779f057dd495dce2':raise ValueError('P8 hosted summary pin')
    d=json.loads(raw); local=(ROOT/'evidence/p8-local-gate-evidence-R2.json').read_bytes(); observed=d['hosted_graph_readback']; ids={x['native_trace_id'] for x in json.loads(local)['cases']}
    if hashlib.sha256(local).hexdigest()!=d['source_local_evidence_sha256'] or len(ids)!=11 or {x['trace_id'] for x in observed['traces']}!=ids or len(observed['traces'])!=11 or any(x['observed_span_count']!=5 for x in observed['traces']) or observed['observed_total_spans']!=55:raise ValueError('P8 hosted summary structural mismatch')
    gates=d['hosted_gate_detail_readback'];cases=json.loads(local)['cases'];expected=[(c['native_trace_id'],c['gate_span_id'],c['gate_decision'],c['gate_reason'],c['dispatch_authorized'],c['gate_span_status']) for c in cases];got=[(c['trace_id'],c['gate_span_id'],c['decision'],c['reason'],c['dispatch_authorized'],c['status']) for c in gates['cases']]
    if expected!=got or gates['gate_span_count']!=11 or gates['blocked_response_id_and_normal_token_usage_absent']!=6 or gates['allowed_response_id_and_usage_present']!=5:raise ValueError('P8 gate readback summary mismatch')
    print(json.dumps({'P8_hosted_summary':'MATCH','recorded_trace_ids':11,'recorded_hosted_span_count':55,'scope':'pinned summary consistency only, not independent hosted readback'}))
def main():
    cmds=[(ROOT,['p5/assure_p5.py','evidence/p6-native-minimized.json','--compare-recorded-pair']),(ROOT,['inspect_delivery.py']),(ROOT,['-m','unittest','-v','test_inspect_delivery']),(ROOT,['p5/verify_p8.py']),(ROOT/'p5',['-m','unittest','-v','test_native_delivery_receipt','test_rc7_receipt_binding','test_rc8_canonical','test_p8_predispatch']),(ROOT,['p5/verify_p9.py']),(ROOT/'p5',['-m','unittest','-v','test_p9_recovery_projection'])]
    try:
        p7_summary();p8_hosted_summary()
        for cwd,args in cmds:subprocess.run([sys.executable,'-B',*args],cwd=cwd,check=True)
    except (OSError,ValueError,KeyError,TypeError,subprocess.CalledProcessError):print('OFFLINE_CHECK_FAILED',file=sys.stderr);return 2
    print('ALL_OFFLINE_CHECKS_PASS');return 0
if __name__=='__main__':raise SystemExit(main())
