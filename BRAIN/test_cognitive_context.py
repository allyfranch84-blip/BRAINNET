"""No live UI, network, or persistent database access."""
import numpy as np
from cognitive_context import CognitiveContext
from hyperdimensional import FHRRHyperdimensionalEngine

def window(app,hwnd,pid,birth=1.):
    return {'app':app+'.exe','hwnd':hwnd,'pid':pid,'started':birth,'owned':False,'minimized':False}

def snapshot(*windows,status='OBSERVED'):
    return {'windows':list(windows),'channels':{'windows':{'status':status}}}

def record(memory,w,step,status='EFFECT_VERIFIED'):
    return memory.record('task',[step],{'status':status},w)

def test_multicontext_survives_opening_another_app_and_resolves_purpose():
    memory=CognitiveContext(FHRRHyperdimensionalEngine(dimension=256))
    whatsapp=window('WhatsApp',1,10)
    thorium=window('thorium',2,20)
    paint=window('mspaint',3,30)
    record(memory,paint,{'action':'move_to','target':'Ampliar'})
    record(memory,thorium,{'action':'move_to','target':'Nova guia'})
    state=snapshot(whatsapp,thorium,paint)
    context=memory.prompt_context(state)
    assert {r['app'] for r in context['recent_operations']}=={'thorium','mspaint'}
    result=memory.resolve_purpose(state,'communication')
    assert result['status']=='CANDIDATE' and result['candidates'][0]['app']=='whatsapp'
    assert result['action_authorized'] is False and result['candidates'][0]['ui_verified'] is False

def test_ambiguity_and_stale_inventory_do_not_resolve():
    memory=CognitiveContext(FHRRHyperdimensionalEngine(dimension=256))
    state=snapshot(window('WhatsApp',1,10),window('Telegram',2,20))
    assert memory.resolve_purpose(state,'communication')['status']=='AMBIGUOUS'
    assert memory.resolve_purpose(snapshot(*state['windows'],status='STALE'),'communication')['status']=='UNKNOWN'

def test_recycled_window_identity_never_revives_old_target():
    memory=CognitiveContext(FHRRHyperdimensionalEngine(dimension=256))
    w=window('mspaint',1,10)
    record(memory,w,{'action':'move_to','target':'Ampliar'})
    assert memory.prompt_context(snapshot(w))['recent_operations']
    assert not memory.prompt_context(snapshot(window('mspaint',1,10,birth=2.)))['recent_operations']

def test_tree_is_bounded_and_receipts_keep_effect_distinction():
    memory=CognitiveContext(FHRRHyperdimensionalEngine(dimension=10_000))
    w=window('mspaint',1,10)
    other=window('notepad',2,20)
    for i in range(51):
        record(memory,w if i%2 else other,{'action':'click_target','target':'Salvar','button':'left','count':1},'INPUT_SENT')
    stats=memory.stats()
    assert stats['events']==50 and stats['leaf_bytes']==4_000_000
    tree=memory.tree()
    assert tree['root'].shape==(10_000,) and np.isfinite(tree['root']).all()
    assert sum(n['count'] for n in tree['nodes'])==50
    assert all(not r['effect_verified'] for r in memory.prompt_context(snapshot(w,other))['recent_operations'])

def test_context_query_does_not_accept_action_fields():
    import pytest
    from motor_intent import validate_plan
    assert validate_plan({'status':'execute','steps':[{'action':'inspect_context','purpose':'communication'}]})
    with pytest.raises(ValueError):
        validate_plan({'status':'execute','steps':[{'action':'inspect_context','purpose':'communication','target':'Andre'}]})


def test_planner_never_receives_old_executable_operations():
    memory=CognitiveContext(FHRRHyperdimensionalEngine(dimension=256))
    paint=window('mspaint',1,10)
    notepad=window('notepad',2,20)
    record(memory,paint,{'action':'move_to','target':'Ampliar'})
    record(memory,notepad,{'action':'open_app','target':'notepad'})
    state=snapshot(paint,notepad)
    facts,ref=memory.planner_context(state,'Abra o Bloco de Notas',paint)
    assert 'recent_operations' not in facts and 'reference_candidate' not in facts and ref is None
    facts,ref=memory.planner_context(state,'Clique nesse botão no Paint',notepad)
    assert ref=={'app':'mspaint','target':'Ampliar','source':'verified_cursor_location'}
    assert 'recent_operations' not in facts
    facts,ref=memory.planner_context(state,'Clique nesse botão',notepad)
    assert ref is None

def test_recall_definition_goal_recomposes_from_memory_not_generated_text():
    memory=CognitiveContext(FHRRHyperdimensionalEngine(dimension=256))
    source={'role':'user','id':'q','text':'Me conte o significado de dobradiça'}
    result={'status':'CONVERSATION','dispatched':False,'reply':'DO_NOT_CACHE',
            'intent_translation':{'effect':'explain','concept_target':'dobradiça'},
            'chat_vehicle':{'path':'CONCEPT_ACQUISITION_RECALL'},
            'concept_recall':{'kind':'definition','edges':[{'unit_id':'u'}]}}
    assert memory.remember_cognitive_turn('chat','task',source,result)
    assert memory.recalled_definition_goal('chat',source['text'],[source])=='dobradiça'
    assert memory.recalled_definition_goal('other',source['text'],[source]) is None
    assert memory.recalled_definition_goal('chat',source['text'],[]) is None
    assert memory.recalled_definition_goal('chat',source['text']+'!',[source]) is None
    other={'role':'user','id':'q2','text':'Me conte o significado de motor'}
    memory.remember_cognitive_turn('chat','task2',other,{**result,'intent_translation':{'effect':'explain','concept_target':'motor'},'chat_vehicle':{'path':'LLM_FALLBACK'}})
    assert memory.recalled_definition_goal('chat',other['text'],[other]) is None


def test_turboquant_context_uses_compact_scoped_cache_and_exact_guard(monkeypatch):
    import hashlib
    import cognitive_context
    monkeypatch.setenv('BRAINNET_TURBOQUANT_CONTEXT','1')
    class Engine:
        dim=256
        def generate_vector(self,label):
            # Deliberately deterministic fixture: alpha and contexto align,
            # beta is orthogonal. Actual semantic quality is not asserted.
            if label.endswith('beta'):
                return np.full(self.dim,1j,dtype=np.complex64)
            return np.ones(self.dim,dtype=np.complex64)
    m=CognitiveContext(Engine())
    def archived(i,text):
        return ({'role':'user','id':i,'text':text},
                {'source_sha256':hashlib.sha256(text.encode()).hexdigest(),
                 'anchors':[{'start':0,'end':len(text),'kind':'constraint'}]})
    a=archived('a','alpha');b=archived('b','beta')
    latest=archived('c','registro')
    # Use a deterministic cooperative clock for the integration path.
    original=m._turboquant_older
    monkeypatch.setattr(m,'_turboquant_older',lambda *a,**kw:original(*a,**kw,clock=lambda:0.))
    # Both candidates match exactly one query word. The recency baseline is b.
    out=m.working_context('chat',[],'alpha beta contexto',archived=[a,b,latest])
    r=out['turboquant_context']
    assert r['packets']==2 and r['payload_bytes']==2*8*32
    assert r['payload_bytes']<r['equivalent_raw_payload_bytes']
    assert out['turns'][0]['source_id']=='c'
    assert not out['action_authorized'] and not r['kv_replaced']
    # A changed result can only follow the exact guard.
    if r['source_changed']:
        assert r['exact_checks']==2 and out['turns'][1]['source_id']=='a'
    again=m.working_context('chat',[],'alpha beta contexto',archived=[a,b,latest])
    assert again['turboquant_context']['cache_hits']==2
    other=m.working_context('other',[],'alpha beta contexto',archived=[a,b,latest])
    assert other['turboquant_context']['cache_hits']==0
    assert m._working_tq[0]=='other'
    # Corrupted or removed source cannot be selected from an old packet.
    removed=m.working_context('other',[],'alpha beta contexto',archived=[b,latest])
    assert all(t['source_id']!='a' for t in removed['turns'])
    assert all(k[0]!='a' for k in m._working_tq[2])


def test_turboquant_context_timeout_keeps_lexical_baseline(monkeypatch):
    import hashlib
    monkeypatch.setenv('BRAINNET_TURBOQUANT_CONTEXT','1')
    m=CognitiveContext(FHRRHyperdimensionalEngine(dimension=256))
    def row(i,text):
        return ({'role':'user','id':i,'text':text},
                {'source_sha256':hashlib.sha256(text.encode()).hexdigest(),'anchors':[]})
    original=m._turboquant_older
    ticks=iter([0.,1.,1.])
    monkeypatch.setattr(m,'_turboquant_older',lambda *a,**kw:original(*a,**kw,clock=lambda:next(ticks)))
    r=m.working_context('chat',[],'alpha beta',archived=[row('a','alpha'),row('b','beta'),row('c','latest')])
    assert r['turns'][1]['source_id']=='b'
    assert r['turboquant_context']['status']=='BASELINE_FALLBACK'



def test_context_uses_existing_auxiliary_gate_and_does_not_create_cache_under_pressure(monkeypatch):
    import hashlib
    from types import SimpleNamespace
    from wave_auxiliary_budget import WaveAuxiliaryBudget
    from cognitive_context import conversational_working_context
    class Engine:
        dim=256
        def __init__(self):
            self.wave_monitor=SimpleNamespace(auxiliary=WaveAuxiliaryBudget(
                task_reader=lambda:None,receipt_reader=lambda:{'state':'CRITICAL'}))
        def generate_vector(self,label):
            raise AssertionError('resource gate must prevent vector generation')
    m=CognitiveContext(Engine())
    def row(i,text):
        return ({'role':'user','id':i,'text':text},
                {'source_sha256':hashlib.sha256(text.encode()).hexdigest(),'anchors':[]})
    archive=[row('a','alpha'),row('b','beta'),row('c','latest')]
    bridge=SimpleNamespace(_cognitive_context=m,_active_workspace_chat='chat',_chat_history=[])
    result=conversational_working_context(bridge,'alpha beta',archive_reader=lambda s:archive,turboquant=True)
    assert result['turns'][1]['source_id']=='b'
    assert result['turboquant_context']['status']=='RESOURCE_GATE_FALLBACK'
    assert m._working_tq is None
    assert m.engine.wave_monitor.auxiliary.snapshot()['counts']['pressure']==1
    disabled=conversational_working_context(bridge,'alpha beta',archive_reader=lambda s:archive,turboquant=False)
    assert 'turboquant_context' not in disabled


def test_context_automatic_path_calls_same_turboquant_with_bounded_slice(monkeypatch):
    import hashlib
    from types import SimpleNamespace
    from wave_auxiliary_budget import WaveAuxiliaryBudget
    from cognitive_context import conversational_working_context
    m=CognitiveContext(FHRRHyperdimensionalEngine(dimension=256))
    m.engine.wave_monitor.auxiliary.task_reader=lambda:None
    m.engine.wave_monitor.auxiliary.receipt_reader=lambda:None
    def row(i,text):
        return ({'role':'user','id':i,'text':text},
                {'source_sha256':hashlib.sha256(text.encode()).hexdigest(),'anchors':[]})
    archive=[row('a','alpha'),row('b','beta'),row('c','latest')]
    bridge=SimpleNamespace(_cognitive_context=m,_active_workspace_chat='chat',_chat_history=[])
    original=m._turboquant_older
    calls=[]
    def run(*a,**kw):
        calls.append(kw['slice_seconds'])
        return original(*a,**kw,clock=lambda:0.)
    monkeypatch.setattr(m,'_turboquant_older',run)
    out=conversational_working_context(bridge,'alpha beta',archive_reader=lambda s:archive,turboquant=True)
    assert calls==[.025] and out['turboquant_context']['packets']==2
    assert m.engine.wave_monitor.auxiliary.snapshot()['counts']['completed']==1
    assert not out['action_authorized']

def test_upstream_first_look_prioritizes_observed_product_name_without_authority():
    memory=CognitiveContext(FHRRHyperdimensionalEngine(dimension=256))
    paint={**window('mspaint',3,30),'product_labels':['Microsoft Paint','Paint']}
    others=[window('discord',1,10),window('chrome',2,20)]
    facts,ref=memory.planner_context(snapshot(*others,paint),'Clique no botão Salvar do Paint')
    assert facts['open_apps']==['mspaint.exe']
    assert facts['named_app_candidate']=={'app':'mspaint.exe','source':'OBSERVED_APP_NAME','action_authorized':False}
    assert facts['purpose_hypotheses']=={'mspaint':['graphics']} and ref is None
    assert not any('hwnd' in str(v) for v in facts.values())

def test_upstream_first_look_rejects_ambiguous_stale_and_broader_names():
    memory=CognitiveContext(FHRRHyperdimensionalEngine(dimension=256))
    paint={**window('mspaint',3,30),'product_labels':['Paint']}
    other={**window('PaintDotNet',4,40),'product_labels':['Paint.NET']}
    for state,text in [(snapshot(paint,other),'Abra o Paint e Paint.NET'),
                       (snapshot(paint),'Abra o Paint.NET'),
                       (snapshot(paint,status='UNAVAILABLE'),'Abra o Paint'),
                       (snapshot(paint,status='PARTIAL'),'Abra o Paint'),
                       (snapshot(paint,{**paint,'hwnd':5}),'Abra o Paint'),
                       (snapshot({**paint,'owned':True}),'Abra o Paint')]:
        facts,_=memory.planner_context(state,text)
        assert 'named_app_candidate' not in facts and 'open_apps' not in facts
    facts,_=memory.planner_context(snapshot(paint,other),'Abra o Paint.NET')
    assert facts['named_app_candidate']['app']=='PaintDotNet.exe'

def test_upstream_first_look_does_not_change_execution_grounding():
    from intent_grounding import ground_plan
    import pytest
    memory=CognitiveContext(FHRRHyperdimensionalEngine(dimension=256))
    paint={**window('mspaint',3,30),'product_labels':['Paint']}
    facts,ref=memory.planner_context(snapshot(paint),'Como funciona o Paint?')
    assert not facts['named_app_candidate']['action_authorized']
    with pytest.raises(ValueError,match='OPEN_APP_NOT_GROUNDED'):
        ground_plan('Como funciona o Paint?',{'status':'execute','steps':[{'action':'open_app','target':'paint'}]},reference=ref)
