from moac_conceptual_memory import ConceptualIndex
from workspace_concept_projection import build_graph
from moac_focus import CognitiveFocus
from moac_semantic import Candidate
from abstract_understanding import Relation
from unittest.mock import Mock
import sqlite3

def test_projection_readonly_and_archived_scope(tmp_path):
    path=tmp_path/'hmem.db';pdag=tmp_path/'pdag.db'
    i=ConceptualIndex(path)
    g=build_graph(i,None,['a'],pdag_path=pdag,active='a')
    assert not path.exists() and not pdag.exists() and not g['nodes']
    i.ingest('b',kind='document',reference='fixture',label='Fixture',text='A contém B',proposals=[
        {'kind':'relation','roles':{'subject':'A','predicate':'has_part','object':'B'},'gloss':'','start':0,'end':10}])
    with sqlite3.connect(pdag) as c:
        c.execute('CREATE TABLE concepts (id TEXT,is_primario INTEGER,definicao TEXT)')
        c.executemany('INSERT INTO concepts VALUES (?,?,?)',[('a',1,'A'),('a_b',0,'Composição')])
        c.execute('CREATE TABLE concept_sources (concept_id TEXT,evidence_json TEXT)')
        c.execute('INSERT INTO concept_sources VALUES (?,?)',('a_b','{"parents":["a"]}'))
    f=Mock()
    f.graph_candidates.side_effect=lambda scope,limit: (Candidate(Relation('x','is_a','y','candidate:fixture'),'x','y'),) if scope=='a' else ()
    f.snapshot.return_value={}
    g=build_graph(i,f,['a','b'],pdag_path=pdag,active='a')
    assert g['layers']=={'durable':2,'session':2,'registered':1,'abstraction':1,'derived':0}
    assert not g['facts_verified']
    assert {e['layer'] for e in g['edges']}=={'durable','session','abstraction'}
    active=build_graph(i,f,['a','b'],pdag_path=pdag,active='a',all_chats=False)
    assert active['layers']['durable']==0 and active['layers']['registered']==1
