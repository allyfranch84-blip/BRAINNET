"""Transport-neutral, bounded runtime control; no Git or native input."""
from local_supervisor import mcp_request

RUNTIME_READ=frozenset(('status','capabilities','observe_monitors','observe_browser_structure','observe_browser_drawing','get_task','get_plan','get_failure','metrics','runtime_selftest'))
RUNTIME_EFFECT=frozenset(('move_owned_cursor',))

def dispatch_runtime(request,lifecycle,call=mcp_request):
    tool=request.get('tool')
    schemas={'eval_submit':('trial_id','dialogue_id','mode','text'),'eval_result':('trial_id',),
             'eval_batch_submit':('batch_id','dialogue_id','shared_context','items'),
             'eval_batch_result':('batch_id',)}
    if tool in schemas:
        fields=schemas[tool]
        result=call('tools/call',{'name':tool,'arguments':{key:request[key] for key in fields}})
    elif tool in RUNTIME_READ:
        result=call('tools/call',{'name':tool,'arguments':{}})
    elif tool in RUNTIME_EFFECT and lifecycle is not None:
        result=lifecycle.remote(request)
    else:
        return {'isError':True,'content':[{'type':'text','text':'Runtime tool not allowed.'}]}
    return result
