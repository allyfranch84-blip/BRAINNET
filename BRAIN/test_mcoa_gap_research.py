"""D2 real HMEM admission/recovery; controlled lookup, no live network."""
from concept_association import evaluate
from mcoa_gap_research import resolve_gaps
from moac_conceptual_memory import ConceptualIndex,PUBLIC_SCOPE
from test_concept_association import public_study

QUESTION='Qual a relação entre Nera e Zota?'
SOURCE={'title':'Zota','url':'https://pt.wikipedia.org/?oldid=124',
        'extract':'Zota é uma ferramenta. Zota contém programação.'}


def setup(tmp_path):
    idx=ConceptualIndex(tmp_path/'hmem.db');public_study(idx)
    reader=ConceptualIndex(idx.db_path,read_only=True)
    state=evaluate(reader,'chat-a','Nera','Zota',lambda:None)
    calls=[]
    def lookup(term):
        calls.append(term)
        return {'status':'SOURCES_FOUND','sources':[SOURCE]}
    def store(source,candidates):
        return idx.ingest_public(PUBLIC_SCOPE,source,candidates,origin_scope='chat-a')['added']
    def run(**kw):
        opts=dict(lookup=lookup,store=store,live=lambda:True,check=lambda:None,emit=lambda *a:None)
        opts.update(kw)
        return resolve_gaps(QUESTION,state,reader,'chat-a',**opts)
    return idx,reader,state,calls,run


def test_missing_concept_causes_lookup_admission_and_recovery(tmp_path):
    idx,reader,state,calls,run=setup(tmp_path)
    updated,receipt,sources=run()
    assert calls==['zota']
    assert receipt['status']=='CONNECTION_CANDIDATES' and receipt['reevaluated']
    assert receipt['units_added']>0
    assert updated['association']['paths'][0]['nodes']==['nera','programação','zota']
    assert not receipt['facts_verified'] and not receipt['action_authorized']
    fresh=ConceptualIndex(idx.db_path,read_only=True)
    assert evaluate(fresh,'chat-a','Nera','Zota',lambda:None)['association']


def test_wrong_source_identity_does_not_store(tmp_path):
    idx,reader,state,calls,run=setup(tmp_path)
    def lookup(term):return {'status':'SOURCES_FOUND','sources':[{**SOURCE,'title':'Outra'}]}
    def forbidden(*a):raise AssertionError('must not store')
    updated,receipt,sources=run(lookup=lookup,store=forbidden)
    assert receipt['status']=='INCOMPLETE' and not receipt['reevaluated'] and not sources
    assert not updated['association']


def test_scope_revocation_before_admission(tmp_path):
    idx,reader,state,calls,run=setup(tmp_path)
    active=[True]
    def lookup(term):
        active[0]=False
        return {'status':'SOURCES_FOUND','sources':[SOURCE]}
    def forbidden(*a):raise AssertionError('must not store')
    updated,receipt,sources=run(lookup=lookup,store=forbidden,live=lambda:active[0])
    assert receipt['status']=='CONTEXT_CHANGED' and not sources
    assert not reader.public_sources('zota')


def test_blocked_or_conflicting_profiles_do_not_trigger_lookup(tmp_path):
    idx,reader,state,calls,run=setup(tmp_path)
    state['profiles'][1]['negative_count']=1
    assert run()[1]['stop_reason']=='STOP_EVIDENCE_REVIEW' and not calls
    state['status']='BLOCKED_EVIDENCE'
    state['profiles'][1]['status']='TRUNCATED'
    assert run()[1]['stop_reason']=='STOP_TRUNCATED' and not calls


def test_public_gate_uses_explicit_terms_not_memory_neighbors(tmp_path):
    idx,reader,state,calls,run=setup(tmp_path)
    state['profiles'][1]['concept']='meu arquivo'
    _,receipt,_=resolve_gaps('Qual a relação entre Nera e meu arquivo?',state,reader,'chat-a',
        lookup=lambda term:calls.append(term),store=lambda *a:0,live=lambda:True,
        check=lambda:None,emit=lambda *a:None)
    assert receipt['status']=='NOT_ELIGIBLE' and not calls


def test_no_connection_is_not_relabelled_success(tmp_path):
    idx,reader,state,calls,run=setup(tmp_path)
    updated,receipt,sources=run(lookup=lambda term:{'status':'SOURCES_FOUND','sources':[
        {**SOURCE,'extract':'Zota é uma ferramenta.'}]})
    assert receipt['status']=='INCOMPLETE' and receipt['reevaluated']
    assert not updated['association'] and sources
