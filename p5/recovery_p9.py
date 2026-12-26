"""Scoped two-tool transposition repair before any second dispatch."""
import copy,hashlib
from types import SimpleNamespace
from native_delivery_receipt import CHAT,request_view,span_link,text_digest,LIMIT,strict_wire_json
from pre_dispatch_gate import ALLOW,MISMATCH,UNKNOWN,decide

def shadow(rec,body):
    if rec.sealed or rec.complete is not True or rec.pending is not None or len(rec.requests)!=1 or len(rec.responses)!=1 or len(rec.base.wire)!=1:raise ValueError('pre_boundary_scope')
    link=span_link(rec.sdk.get_current_span(),CHAT)
    return SimpleNamespace(complete=rec.complete,sealed=rec.sealed,pending=2,base=SimpleNamespace(provider_complete=rec.base.provider_complete,wire=copy.deepcopy(rec.base.wire),actual=copy.deepcopy(rec.base.actual)),requests=[*copy.deepcopy(rec.requests),{**link,**request_view(body)}],responses=copy.deepcopy(rec.responses),active_callbacks=set(rec.active_callbacks),finished_callbacks=set(rec.finished_callbacks),callback_strings=set(rec.callback_strings),events=[*copy.deepcopy(rec.events),{'event':'request','model_index':2}])

def exact_repair(rec,candidate,healthy,completed,spans):
    """Only exact two-way content transposition. Never retries or dispatches."""
    try:
        bad=shadow(rec,candidate)
        first=decide(bad,spans)
        if first!=(MISMATCH,'delivered_result'):return None
        if not isinstance(completed,list) or len(completed)!=2 or any(not isinstance(x,tuple) or len(x)!=2 or not isinstance(x[0],str) or not isinstance(x[1],str) for x in completed):return None
        values=dict(completed); receipts={e['native_id']:e['result_sha256'] for e in rec.base.actual}
        if len(values)!=2 or set(values)!=set(receipts) or len(set(values.values()))!=2 or any(text_digest(v)!=receipts[i] for i,v in values.items()):return None
        corrected=copy.deepcopy(candidate); ms=[m for m in corrected['messages'] if m.get('role')=='tool']
        if len(ms)!=2 or {m.get('tool_call_id') for m in ms}!=set(values):return None
        if any(not isinstance(m.get('content'),str) for m in ms):return None
        a,b=ms
        if a['content']!=values[b['tool_call_id']] or b['content']!=values[a['tool_call_id']]:return None
        for m in ms:m['content']=values[m['tool_call_id']]
        if corrected!=healthy or decide(shadow(rec,corrected),spans)!=(ALLOW,'exact_scoped_pre_dispatch'):return None
        return corrected
    except (KeyError,TypeError,ValueError,AttributeError,IndexError,UnicodeError,RecursionError):return None
