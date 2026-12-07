"""Real H-MEM retrieval receipts, bounded projection and task isolation."""
from concept_activity import ConceptActivity,selected_units
from moac_conceptual_memory import ConceptualIndex,PUBLIC_SCOPE
from concept_acquisition import recall,render
from concept_association import associate
from test_concept_association import public_study,relation
from pathlib import Path
import ast

SCOPE='chat-a'
UID='a'*64

def result(rows):
    return dict(status='CONVERSATION',chat_vehicle={'path':'CONCEPT_ACQUISITION_RECALL'},
                concept_recall={'edges':rows})

def test_actual_definition_receipt_matches_original_graph(tmp_path):
    index=ConceptualIndex(tmp_path/'hmem.db')
    body='Luma é uma linguagem.'
    index.ingest(SCOPE,kind='document',reference='ac01:fixture',label='fixture',text=body,
        proposals=[dict(kind='relation',roles=dict(subject='luma',predicate='is_a',object='linguagem'),
                        gloss='',start=0,end=len(body))])
    rec=recall(index,SCOPE,'Luma',lambda:None)
    assert rec and body in render(rec)
    graph=index.graph(SCOPE)
    a=ConceptActivity(clock=lambda:1.)
    a.begin('task',SCOPE)
    assert a.complete('task',SCOPE,result(rec['edges']),finished=True)==1
    row=a.snapshot(SCOPE,'active_chat',True)
    assert row['refs']==[dict(scope=SCOPE,unit_id=graph['edges'][0]['evidence_id'],state='RESPONSE_PREMISE')]
    assert not row['facts_verified']
    assert body not in str(row)
    assert a.snapshot(SCOPE,'semantic_public',True)['refs']==[]

def test_real_mixed_association_does_not_guess_facet_identity(tmp_path):
    index=ConceptualIndex(tmp_path/'hmem.db')
    public_study(index);relation(index)
    rec=associate(ConceptualIndex(index.db_path,read_only=True),SCOPE,'Nera','Luma',lambda:None)
    r=dict(status='CONVERSATION',chat_vehicle={'path':'CONCEPT_INTEGRATED_ASSOCIATION'},concept_association=rec)
    refs=selected_units(r,SCOPE)
    assert len(refs)==1 and refs[0]['scope']==SCOPE
    assert refs[0]['unit_id']==rec['paths'][0]['edges'][1]['unit_id']

def test_scope_expiry_and_latest_task_only():
    clock=[1.]
    a=ConceptActivity(clock=lambda:clock[0])
    rows=[dict(scope=SCOPE,unit_id=UID),dict(scope=PUBLIC_SCOPE,unit_id='b'*64),
          dict(scope='chat-b',unit_id='c'*64),dict(scope=SCOPE,unit_id='invalid')]
    a.begin('one',SCOPE)
    assert a.complete('one',SCOPE,result(rows),finished=True)==2
    assert len(a.snapshot(SCOPE,'archive',True)['refs'])==2
    assert len(a.snapshot(SCOPE,'semantic_public',True)['refs'])==1
    assert len(a.snapshot(SCOPE,'active_chat',True)['refs'])==1
    assert a.snapshot('chat-b','archive',True)['refs']==[]
    assert a.snapshot(SCOPE,'archive',False)['refs']==[]
    clock[0]=46.
    assert not a.snapshot(SCOPE,'archive',True)['refs']
    a.begin('two',SCOPE)
    assert a.complete('one',SCOPE,result(rows),finished=True)==0
    assert a.complete('two',SCOPE,result(rows),finished=False)==0
    assert not a.snapshot(SCOPE,'archive',True)['refs']

def test_no_text_matching_or_unselected_route():
    r=result([dict(scope=SCOPE,unit_id=UID)])
    r['chat_vehicle']['path']='LLM_DIRECT'
    assert selected_units(r,SCOPE)==[]
    assert selected_units(dict(status='CONVERSATION',reply=UID),SCOPE)==[]

def test_bridge_hook_uses_existing_completion_and_trace():
    tree=ast.parse(Path(__file__).with_name('BRAINNET.py').read_text(encoding='utf-8-sig'))
    methods=[n for n in ast.walk(tree) if isinstance(n,ast.FunctionDef)]
    producer=next(n for n in methods if n.name=='_send_command_observed')
    src=ast.unparse(producer)
    assert 'self._concept_activity.begin(task_budget.task_id, command_chat_scope)' in src
    assert 'self._concept_activity.complete' in src and 'task_phase == \'FINISHED\'' in src
    assert 'response_premises' in src and 'trace_append(cognitive_trace, event)' in src
    assert any(n.name=='workspace_concept_activity' for n in methods)
