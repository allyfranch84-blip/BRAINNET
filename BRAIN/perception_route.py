"""Live evidence-stage receipts; no raw pixels, prompt, authority or action."""
import time

def report(bridge,budget,stage,status,summary,model=None):
    emit=getattr(bridge,'_push_event',None)
    task_id=getattr(budget,'task_id',None)
    if not callable(emit) or not isinstance(task_id,str):return
    event={'task_id':task_id,'source':'perception_route','kind':'perception_route',
           'state':status,'stage':stage,'timestamp':time.time(),'summary':summary}
    if isinstance(model,str):event['model']=model
    emit('aios:reasoning',event)
