"""Mixed-source association contract, using the existing temporary H-MEM."""
from concept_association import associate,render
from moac_conceptual_memory import ConceptualIndex,PUBLIC_SCOPE

def public_study(index):
    text='Nera é uma linguagem experimental. Nera auxilia a programação.'
    evidence='Nera auxilia a programação.'
    index.ingest(PUBLIC_SCOPE,kind='public',reference='https://pt.wikipedia.org/?oldid=123',
        label='Nera',text=text,lookup_keys=['nera'],origin_scope='fixture',
        proposals=[{'kind':'state','roles':{'entity':'nera','state':'public_study_proposal','facet':'function','value':'programação'},
                    'gloss':'Nera auxilia tarefas de programação.','start':text.index(evidence),'end':len(text)}])

def relation(index,negative=False):
    text='Luma não utiliza programação.' if negative else 'Luma utiliza programação.'
    index.ingest('chat-a',kind='document',reference='ac01:user_material:'+('negative' if negative else 'positive'),
        label='user_material',text=text,
        proposals=[{'kind':'relation','roles':{'subject':'luma','predicate':'uses','object':'programação',
                    'polarity':'negative' if negative else 'positive'},'gloss':'','start':0,'end':len(text)}])

def test_mixed_association_and_trace(tmp_path):
    path=tmp_path/'hmem.db';index=ConceptualIndex(path)
    public_study(index);relation(index)
    events=[]
    receipt=associate(ConceptualIndex(path,read_only=True),'chat-a','Nera','Luma',lambda:None,
                      lambda s,m:events.append((s,m)))
    assert receipt['paths'][0]['nodes']==['nera','programação','luma']
    assert [e['kind'] for e in receipt['paths'][0]['edges']]==['facet','relation']
    assert not receipt['facts_verified'] and not receipt['action_authorized']
    assert 'Nera auxilia a programação.' in render(receipt)
    assert 'Luma utiliza programação.' in render(receipt)
    assert any(s=='association_candidate' for s,m in events)
    assert associate(ConceptualIndex(path,read_only=True),'chat-b','Nera','Luma',lambda:None) is None
    relation(index,negative=True)
    assert associate(ConceptualIndex(path,read_only=True),'chat-a','Nera','Luma',lambda:None) is None

def test_truncated_neighborhood_not_used():
    class Index:
        def public_sources(self,name,**kwargs):return ()
        def recall_evidenced(self,*a,**k):return {'truncated':True,'candidates':[]}
    events=[]
    assert associate(Index(),'chat-a','Nera','Luma',lambda:None,lambda s,m:events.append(s)) is None
    assert 'association_rejected' in events
