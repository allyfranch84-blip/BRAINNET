"""D1 actual association index, bounded working state, public fallback projection."""
import hashlib
import json
from concept_association import evaluate, associate, state_summary, specialist_context
from moac_conceptual_memory import ConceptualIndex
from test_concept_association import public_study, relation


def test_state_preserves_candidates_and_existing_consumer(tmp_path):
    path=tmp_path/'hmem.db'
    index=ConceptualIndex(path)
    public_study(index);relation(index)
    before=hashlib.sha256(path.read_bytes()).digest()
    reader=ConceptualIndex(path,read_only=True)
    state=evaluate(reader,'chat-a','Nera','Luma',lambda:None)
    assert state['status']=='CONNECTION_CANDIDATES'
    assert state['association']==associate(reader,'chat-a','Nera','Luma',lambda:None)
    assert state['profiles'][0]['edges'][0]['kind']=='facet'
    assert state['profiles'][1]['edges'][0]['kind']=='relation'
    assert not state['facts_verified'] and not state['action_authorized']
    assert specialist_context(state)==''
    assert hashlib.sha256(path.read_bytes()).digest()==before


def test_missing_concept_and_public_projection(tmp_path):
    path=tmp_path/'hmem.db';index=ConceptualIndex(path)
    public_study(index);relation(index)
    state=evaluate(ConceptualIndex(path,read_only=True),'chat-a','Nera','Zota',lambda:None)
    assert state['status']=='INSUFFICIENT_COVERAGE'
    assert state['gaps']==[{'concept':'zota','reason':'NO_USABLE_CANDIDATES'},
                           {'reason':'NO_SUPPORTED_CONNECTION'}]
    prompt=specialist_context(state)
    assert 'Nera auxilia a programação.' in prompt
    assert 'não fatos verificados' in prompt
    assert state_summary(state)['profiles'][1]['candidate_count']==0
    private=evaluate(ConceptualIndex(path,read_only=True),'chat-a','Luma','Zota',lambda:None)
    assert 'Luma utiliza programação.' not in specialist_context(private)
    assert 'user_material' not in specialist_context(private)
    assert 'programação' not in specialist_context(private)
    assert 'chat-a' not in json.dumps(state_summary(private))


def test_no_connection_distinct_from_missing_coverage(tmp_path):
    path=tmp_path/'hmem.db';index=ConceptualIndex(path)
    relation(index)
    text='Zota utiliza madeira.'
    index.ingest('chat-a',kind='document',reference='ac01:user_material:zota',
        label='user_material',text=text,proposals=[{'kind':'relation','roles':{
            'subject':'zota','predicate':'uses','object':'madeira','polarity':'positive'},
            'gloss':'','start':0,'end':len(text)}])
    state=evaluate(ConceptualIndex(path,read_only=True),'chat-a','Luma','Zota',lambda:None)
    assert state['status']=='NO_CONNECTION'
    assert all(p['status']=='CANDIDATES' for p in state['profiles'])
    assert state['association'] is None


def test_conflict_not_reclassified_as_usable_edge(tmp_path):
    path=tmp_path/'hmem.db';index=ConceptualIndex(path)
    public_study(index);relation(index);relation(index,negative=True)
    state=evaluate(ConceptualIndex(path,read_only=True),'chat-a','Nera','Luma',lambda:None)
    assert state['association'] is None
    assert state['profiles'][1]['negative_count']==1
    assert state['profiles'][1]['edges']==[]


def test_truncation_and_ambiguity_not_missing_knowledge():
    class Index:
        def public_sources(self,name,**kwargs):return ({},{}) if name=='nera' else ()
        def recall_evidenced(self,*a,**k):return {'truncated':True,'candidates':[]}
    state=evaluate(Index(),'chat-a','Nera','Zota',lambda:None)
    assert state['status']=='BLOCKED_EVIDENCE'
    assert [p['status'] for p in state['profiles']]==['AMBIGUOUS_SOURCE','TRUNCATED']
    assert state['association'] is None
    assert state['profiles'][1]['negative_count'] is None
