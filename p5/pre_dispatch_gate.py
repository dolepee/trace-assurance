"""Opt-in pre-dispatch gate for the existing two-model/two-tool contract."""
from native_delivery_receipt import (CHAT,TOOL,RID,REQ,DEL,RES,RQSEM,RPSEM,digest,
    canonical_projected_message,assistant_echo_equal,request_assistant_semantic,
    stable_id,valid_hex,valid_count)
from tool_identity_assurance import valid_tool_name,valid_argument_digest,result_receipt_valid
ALLOW="ALLOW"
MISMATCH="BLOCK_MISMATCH"
UNKNOWN="BLOCK_UNKNOWN"
class DeliveryBlocked(RuntimeError):
    pass

def decide(rec, spans):
    """spans must be an independent local SDK snapshot of three finished spans.
    No hosted read or model dispatch occurs here. Return only bounded reasons."""
    try:
        if rec.complete is not True or rec.sealed or rec.pending is None or not rec.base.provider_complete:
            return UNKNOWN,"recorder_incomplete"
        if len(rec.requests)!=2 or len(rec.responses)!=1 or len(rec.base.wire)!=1:
            return UNKNOWN,"two_request_scope"
        first,second=rec.requests
        response=rec.responses[0]; wire=rec.base.wire[0]
        calls=response['assistant']['calls']; actual=rec.base.actual
        if (not isinstance(calls,list) or len(calls)!=2 or calls!=wire['requests']
                or wire['http']!=200 or response['finish_reason']!='tool_calls'
                or any(not stable_id(c['id']) or not valid_tool_name(c['name']) or not valid_argument_digest(c['args']) for c in calls)):
            return UNKNOWN,'provider_scope'
        ids={c['id'] for c in calls}
        if len(ids)!=2 or len(actual)!=2 or {e['native_id'] for e in actual}!=ids or rec.active_callbacks or rec.finished_callbacks!=ids or rec.callback_strings!=ids:
            return UNKNOWN,'callback_coverage'
        if len({e['result_sha256'] for e in actual})!=2 or any(not result_receipt_valid(e) or e['outcome']!='returned' or e['binding_status']!='BOUND_EXISTING_SPAN' for e in actual):
            return UNKNOWN,'callback_receipt_scope'
        ev=rec.events
        if len(ev)!=9 or ev[:2]!=[{'event':'request','model_index':1},{'event':'response','model_index':1}] or ev[-1]!={'event':'request','model_index':2}:
            return UNKNOWN,'causal_scope'
        if any([x['event'] for x in ev[2:-1] if x.get('id')==i]!=['callback_start','callback_result','callback_end'] for i in ids):
            return UNKNOWN,'causal_callback'
        if any(not isinstance(x,dict) or set(x)!={'event','id'} or x['id'] not in ids for x in ev[2:-1]):
            return UNKNOWN,'causal_event_shape'
        if (first['trace_id']!=second['trace_id'] or first['trace_id']!=response['trace_id'] or first['span_id']!=response['span_id']
            or first['span_id']==second['span_id'] or not valid_hex(first['trace_id'],32) or not valid_hex(second['span_id'],16)):
            return UNKNOWN,'trace_boundary'
        for req in (first,second):
            if not isinstance(req['messages'],list) or not all(canonical_projected_message(x) for x in req['messages']):
                return UNKNOWN,'projection_shape'
            if req['message_digest']!=digest([x['message_digest'] for x in req['messages']]) or req['delivery_digest']!=digest([{'id':x['id'],'content_digest':x['content_digest']} for x in req['messages'] if x['role']=='tool']) or req['assistant_semantic_digest']!=request_assistant_semantic(req['messages']):
                return UNKNOWN,'projection_digest'
        prefix=first['messages']; tail=second['messages'][len(prefix):]
        if any(x.get('id') in ids or any(c.get('id') in ids for c in x.get('calls',[])) for x in prefix):
            return UNKNOWN,'prior_id_collision'
        if second['messages'][:len(prefix)]!=prefix or len(tail)!=3 or not assistant_echo_equal(tail[0],response['assistant']) or any(x['role']!='tool' for x in tail[1:]):
            return UNKNOWN,'changed_history_or_echo'
        if {x['id'] for x in tail[1:]}!=ids:
            return UNKNOWN,'delivery_id_coverage'
        delivered={x['id']:x['content_digest'] for x in tail[1:]}
        actual_by={x['native_id']:x for x in actual}
        for c in calls:
            e=actual_by[c['id']]
            if c['name']!=e['tool'] or c['args']!=e['args']:
                return UNKNOWN,'callback_identity'
        if any(delivered[i]!=actual_by[i]['result_sha256'] for i in ids):
            return MISMATCH,'delivered_result'
        # Do not require final/root spans, which have not completed yet.
        if not isinstance(spans,list) or len(spans)!=3 or len({s['span_id'] for s in spans})!=3:
            return UNKNOWN,'telemetry_count'
        if any(s['trace_id']!=first['trace_id'] or not valid_hex(s['span_id'],16) or not valid_hex(s['parent_span_id'],16) or s.get('status')!='ok' for s in spans):
            return UNKNOWN,'telemetry_scope'
        by={s['span_id']:s for s in spans}; chat=by[first['span_id']]; a=chat['attrs']
        if a['sentry.op']!=CHAT or a.get(RID)!=response['response_id'] or not stable_id(response['response_id']):
            return UNKNOWN,'chat_identity'
        tokens=[wire['native_usage']['prompt_tokens'],wire['native_usage']['completion_tokens']]
        if not all(valid_count(x) for x in tokens+response['tokens']+[a.get('gen_ai.usage.input_tokens'),a.get('gen_ai.usage.output_tokens')]) or tokens!=response['tokens'] or tokens!=[a['gen_ai.usage.input_tokens'],a['gen_ai.usage.output_tokens']]:
            return UNKNOWN,'chat_usage'
        if any(a.get(k)!=v for k,v in [(REQ,first['message_digest']),(DEL,first['delivery_digest']),(RQSEM,first['assistant_semantic_digest']),(RPSEM,digest(response['assistant']))]):
            return UNKNOWN,'chat_receipt'
        for e in actual:
            s=by[e['observed_sdk_span_id']]; attrs=s['attrs']
            if not(e['observed_sdk_trace_id']==s['trace_id'] and s['parent_span_id']==chat['parent_span_id'] and attrs['sentry.op']==TOOL and attrs.get('gen_ai.tool.call.id')==e['native_id'] and attrs.get('gen_ai.tool.name')==e['tool'] and attrs.get(RES)==e['result_sha256']):
                return UNKNOWN,'callback_telemetry'
        return ALLOW,'exact_scoped_pre_dispatch'
    except (KeyError,ValueError,TypeError,AttributeError,IndexError,UnicodeError,RecursionError):
        return UNKNOWN,'malformed_evidence'
