from workspace_notes import Notes
from moac_conceptual_memory import ConceptualIndex
import pytest

def test_graph_and_revision_delete(tmp_path):
    db=Notes(tmp_path/'notes.db')
    a=db.save(None,'A','[[B]]',0);b=db.save(None,'B','',0)
    assert db.graph()['edges']==[{'source':a['id'],'target':b['id'],'label':'vínculo','status':'EXPLICIT_LINK'}]
    with pytest.raises(ValueError):db.delete(b['id'],2)
    assert db.delete(b['id'],1)
    assert db.graph()['unresolved']==1
    assert db.get(a['id'])['body']=='[[B]]'

def test_concept_projection_scope(tmp_path):
    i=ConceptualIndex(tmp_path/'hmem.db')
    i.ingest('a',kind='document',reference='test',label='Test',text='A contém B',proposals=[
        {'kind':'relation','roles':{'subject':'A','predicate':'has_part','object':'B'},'gloss':'','start':0,'end':10}])
    g=i.graph('a')
    assert len(g['nodes'])==2 and g['edges'][0]['status']=='PROPOSED'
    assert not g['facts_verified'] and not i.graph('b')['nodes']


def test_memory_notes_idempotence_relevance_delete(tmp_path):
    db=Notes(tmp_path/'notes.db')
    n,created=db.remember('Prefiro exemplos de circuitos elétricos','EXPLICIT_USER','a')
    assert created
    m,created=db.remember('Prefiro exemplos de circuitos elétricos','EXPLICIT_USER','a')
    assert not created and n['id']==m['id']
    assert db.relevant_memories('Exemplos de circuitos elétricos')[0]['id']==n['id']
    assert db.relevant_memories('receita de arroz')==[]
    db.delete(n['id'],n['revision'])
    assert not db.relevant_memories('Exemplos de circuitos elétricos')

def test_associations_do_not_write(tmp_path):
    db=Notes(tmp_path/'notes.db')
    a=db.save(None,'Circuitos','Resistores capacitores',0)
    b=db.save(None,'Eletrônica','Resistores capacitores',0)
    assert any(e['status']=='CANDIDATE' for e in db.graph()['edges'])
    assert not db.get(a['id'])['links'] and not db.get(b['id'])['links']
