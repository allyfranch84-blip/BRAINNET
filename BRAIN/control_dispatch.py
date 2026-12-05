"""Transport-neutral, bounded runtime control; no Git or native input."""
from local_supervisor import mcp_request

RUNTIME_READ=frozenset(('status','capabilities','observe_monitors','get_task','get_plan','get_failure','metrics'))
RUNTIME_EFFECT=frozenset(('move_owned_cursor',))

def dispatch_runtime(request,lifecycle,call=mcp_request):
    tool=request.get('tool')
    if tool in RUNTIME_READ:
        result=call('tools/call',{'name':tool,'arguments':{}})
    elif tool in RUNTIME_EFFECT and lifecycle is not None:
        result=lifecycle.remote(request)
    else:
        return {'isError':True,'content':[{'type':'text','text':'Runtime tool not allowed.'}]}
    return result
