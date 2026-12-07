"""Identity nomination against temporary persistent H-MEM, no user data."""
from concept_identity import nominate,reusable,render
from moac_conceptual_memory import ConceptualIndex, PUBLIC_SCOPE

def fixture(index,title,url,alias=None):
    from moac_semantic import canonical
    claims=[
        ('definition','linguagem','É uma linguagem experimental.','O assunto é uma linguagem experimental.'),
        ('function','computação','Auxilia tarefas computacionais.','A linguagem auxilia tarefas computacionais.'),
        ('property','sintaxe','Possui sintaxe simples.','A sintaxe da linguagem é simples.'),
        ('domain','ensino','Pode ser usada no ensino.','A linguagem pode ser usada no ensino.')]
    text=' '.join(c[3] for c in claims)
    units=[{'kind':'state','roles':{'entity':canonical(title),'state':'public_study_proposal',
              'facet':facet,'value':value},'gloss':claim,'start':text.index(ev),'end':text.index(ev)+len(ev)}
           for facet,value,claim,ev in claims]
    keys=[canonical(title)]
    if alias:keys.append(canonical(alias))
    index.ingest(PUBLIC_SCOPE,kind='public',reference=url,label=title,text=text,
                 proposals=units,origin_scope='fixture',lookup_keys=keys)

def test_persistent_spelling_and_qualified_title(tmp_path):
    path=tmp_path/'hmem.db'
    fixture(ConceptualIndex(path),'Python (linguagem de programação)','https://pt.wikipedia.org/?oldid=123')
    index=ConceptualIndex(path,read_only=True)
    for term,match in [('Python','QUALIFIED_TITLE'),('Phyton','SPELLING_HYPOTHESIS')]:
        receipt=nominate(index,term)
        assert receipt['status']=='CANDIDATE'
        assert receipt['candidate']['match']==match
        assert not receipt['identity_verified']
        assert reusable(receipt['candidate'])
        assert 'Hipótese de identidade' in render(receipt['candidate'])
    assert not index.public_sources('phyton')  # never inserts a guessed alias

def test_ambiguity_and_redirect(tmp_path):
    path=tmp_path/'hmem.db';idx=ConceptualIndex(path)
    fixture(idx,'Python (linguagem de programação)','https://pt.wikipedia.org/?oldid=123')
    fixture(idx,'Python (mitologia)','https://pt.wikipedia.org/?oldid=456')
    index=ConceptualIndex(path,read_only=True)
    assert nominate(index,'Python')['status']=='AMBIGUOUS'
    assert nominate(index,'Phyton')['status']=='AMBIGUOUS'
    fixture(idx,'Linguagem Nera','https://pt.wikipedia.org/?oldid=789','Nera')
    candidate=nominate(index,'Nera')['candidate']
    assert candidate['match']=='EXACT_KEY'
    assert candidate['title']=='Linguagem Nera'
    assert nominate(index,'Zota')['status']=='NO_MATCH'

def test_incomplete_index_refuses_nomination():
    class Index:
        def public_identity_keys(self,term):
            return {'status':'SEARCH_INCOMPLETE','keys':[]}
        def public_sources(self,term):
            raise AssertionError('must not query')
    assert nominate(Index(),'Python')['status']=='SEARCH_INCOMPLETE'
