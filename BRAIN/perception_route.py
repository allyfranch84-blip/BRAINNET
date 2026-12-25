"""Live evidence-stage receipts; no raw pixels, prompt, authority or action."""
import time

def report(bridge,budget,stage,status,summary,model=None,*,backend=None,duration_ms=None,input_tokens=None,output_tokens=None):
    emit=getattr(bridge,'_push_event',None)
    task_id=getattr(budget,'task_id',None)
    if not callable(emit) or not isinstance(task_id,str):return
    event={'task_id':task_id,'source':'perception_route','kind':'perception_route',
           'state':status,'stage':stage,'timestamp':time.time(),'summary':summary}
    if isinstance(model,str):event['model']=model
    if isinstance(backend,str):event['backend']=backend
    for key,value in (('duration_ms',duration_ms),('input_tokens',input_tokens),('output_tokens',output_tokens)):
        if type(value) is int and value>=0:event[key]=value
    emit('aios:reasoning',event)
