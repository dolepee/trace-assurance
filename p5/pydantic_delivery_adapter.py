"""Scoped adoption components for pinned PydanticAI 2.83.0 / Sentry 3.1.0.
Two serial nonstreaming chat responses, one two-tool batch, text only.
No install, key, SDK init, network or model run on import.
"""
from native_delivery_receipt import LIMIT,strict_wire_json
def isolated_tool_scope(sdk, Hooks):
    """Put before Sentry integration's auto tool hook; no manual span."""
    hooks=Hooks()
    @hooks.on.tool_execute
    async def fork_tool_scope(ctx,*,call,tool_def,args,handler):
        with sdk.isolation_scope():return await handler(args)
    return hooks

def observing_transport(httpx):
    """Use inside an already authorized local-client transport configuration.
    Observe exact outgoing bytes; never rewrite application requests/results.
    """
    class ObservingTransport(httpx.AsyncBaseTransport):
        def __init__(self,inner,recorder,port):
            if type(port) is not int or not 1024<=port<65535:raise ValueError("local port required")
            self.inner=inner;self.recorder=recorder;self.port=port;self.calls=0
        async def handle_async_request(self,request):
            try:
                u=request.url
                if u.scheme!="http" or u.host!="127.0.0.1" or u.port!=self.port or u.path!="/v1/chat/completions" or u.query or request.method!="POST":raise ValueError("scope unsupported")
                self.calls+=1
                if self.calls>2:raise ValueError("two model requests only")
                body=await request.aread()
                if len(body)>LIMIT:raise ValueError("request too large")
                # Decode exact raw body with strict duplicate/nonfinite rejection
                # before any inner dispatch; never rewrite accepted bytes.
                self.recorder.observe_request(self.calls,strict_wire_json(body))
                response=await self.inner.handle_async_request(request)
                raw=await response.aread()
                if len(raw)>LIMIT:raise ValueError("response too large")
                self.recorder.observe_response(self.calls,response.status_code,strict_wire_json(raw))
                return response
            except BaseException:
                # A rejected or interrupted boundary cannot certify this run.
                self.recorder.invalidate()
                raise
        async def aclose(self):await self.inner.aclose()
    return ObservingTransport
