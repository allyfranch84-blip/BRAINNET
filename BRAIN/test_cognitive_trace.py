"""Task-local trace contract; no model, device or browser required."""
from cognitive_trace import begin,end,record,append,snapshot,purpose,MAX_EVENTS

def test_task_isolation_and_bounded_trace():
    first,token=begin('task-one')
    try:
        record({'task_id':'task-one','kind':'start','summary':'Interpretar pedido','prompt':'private'})
        record({'task_id':'task-two','summary':'other task'})
        nested,nested_token=begin('task-two')
        try:
            record({'task_id':'task-one','summary':'wrong task'})
            record({'task_id':'task-two','summary':'nested'})
        finally:end(nested_token)
        for i in range(110):
            record({'task_id':'task-one','kind':'step','summary':str(i),'raw':'private'})
    finally:end(token)
    append(first,{'task_id':'task-one','kind':'outcome','summary':'resultado'})
    record({'task_id':'task-one','summary':'outside'})
    receipt=snapshot(first)
    assert len(receipt['events'])==MAX_EVENTS
    assert receipt['dropped']==112-MAX_EVENTS
    assert receipt['events'][0]['kind']=='start'
    assert receipt['events'][-1]['kind']=='outcome'
    assert len(nested['events'])==1
    assert all('raw' not in e and 'prompt' not in e for e in receipt['events'])
    receipt['events'][0]['summary']='mutated'
    assert first['events'][0]['summary']=='Interpretar pedido'

def test_inference_purpose_is_explicit_not_generated():
    assert purpose(None,True)[0]=='intent'
    assert purpose('research_audit')[0]=='research_audit'
    assert purpose(None,False,True)[0]=='visual'
    assert purpose('unknown')[1]=='Inferência sem finalidade específica registrada.'


def test_token_receipts_keep_input_output_independent_and_unknown_absent():
    trace,token=begin('counts')
    try:
        for value in (0,12,None,True,-1,1.5,'12'):
            record({'task_id':'counts','kind':'inference_completed','input_tokens':value,'output_tokens':7,'prompt':'private'})
        record({'task_id':'counts','kind':'inference_completed','input_tokens':5,'output_tokens':False})
        record({'task_id':'foreign','input_tokens':999})
    finally:end(token)
    rows=snapshot(trace)['events']
    assert [row.get('input_tokens') for row in rows]==[0,12,None,None,None,None,None,5]
    assert [row.get('output_tokens') for row in rows]==[7]*7+[None]
    assert all('prompt' not in row for row in rows)
