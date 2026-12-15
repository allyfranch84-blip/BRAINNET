from copy import deepcopy
from dataclasses import replace
from wave_perceptual_attention import capture_application, attention_input
from wave_functional_recall import contextual_plan
from test_wave_functional_planner import root, gate, PhasorFixture, candidate
from moac_vehicle import memory_plan, expand_memory_plan, realize, verify_realization


def observed(now=10., app='editor.exe'):
    return {'at':now,'focus_state':'OBSERVED','foreground':4,
            'external_foreground':{'hwnd':4,'pid':5,'started':1.,'app':app,'owned':False,'minimized':False,
                                   'title':'private window title'},
            'channels':{k:{'status':'OBSERVED','started':now-.1,'ended':now-.05} for k in ('spatial','windows')}}


def setup():
    rows=root('programa','interface gráfica','editor de texto')
    return rows,memory_plan('programa',rows)[0]


def apply(rows,plan,cue,reader,question='O que é um programa?',clock=lambda:10.,pressure=None):
    return contextual_plan(plan,rows,'programa',question,PhasorFixture(),auxiliary=gate(pressure),
        planner=memory_plan,clock=clock,perceptual_cue=cue,perceptual_reader=reader)


def test_independent_observed_application_changes_root_presentation():
    rows,plan=setup(); reader=lambda:observed()
    cue=capture_application(reader,clock=lambda:10.)
    chosen,r=apply(rows,plan,cue,reader)
    assert r['status']=='REORDERED_ROOT_PRESENTATION' and r['perceptual_attention']
    assert chosen.sections[1][1][0].object=='editor de texto'
    assert chosen.sections[0]==plan.sections[0]
    assert 'editor' not in repr(r) and 'private' not in repr(r)
    assert not r['action_authorized'] and not r['facts_verified']
    text,spans=realize(chosen)
    assert verify_realization(chosen,text,spans)


def test_explicit_query_has_priority():
    rows,plan=setup(); reader=lambda:observed()
    cue=capture_application(reader,clock=lambda:10.)
    chosen,r=apply(rows,plan,cue,reader,question='programa interface')
    assert chosen is plan and not r['order_changed']


def test_no_independent_cue_and_no_match_do_not_promote():
    rows,plan=setup(); reader=lambda:observed()
    cue=capture_application(reader,clock=lambda:10.)
    chosen,r=apply(rows,plan,cue,reader,question='programa editor')
    assert chosen is plan and r['status']=='PERCEPTUAL_CONTEXT_UNAVAILABLE'
    other=lambda:observed(app='calculadora.exe')
    cue=capture_application(other,clock=lambda:10.)
    assert apply(rows,plan,cue,other)[0] is plan


def test_expiry_even_with_fresh_same_application():
    rows,plan=setup(); cue=capture_application(lambda:observed(),clock=lambda:10.)
    chosen,r=apply(rows,plan,cue,lambda:observed(10.7),clock=lambda:10.7)
    assert chosen is plan and r['status']=='PERCEPTUAL_CONTEXT_UNAVAILABLE'


def test_reused_window_identity_and_change_during_scoring():
    rows,plan=setup(); cue=capture_application(lambda:observed(),clock=lambda:10.)
    replaced=observed(); replaced['external_foreground']['started']=2.
    assert apply(rows,plan,cue,lambda:replaced)[0] is plan
    calls=iter((observed(),replaced))
    chosen,r=apply(rows,plan,cue,lambda:next(calls))
    assert chosen is plan and r['status']=='PERCEPTUAL_CONTEXT_CHANGED'


def test_invalid_snapshot_and_privacy_boundary():
    for mutate in (lambda s:s['external_foreground'].update(owned=True),
                   lambda s:s['external_foreground'].update(minimized=True),
                   lambda s:s['channels']['spatial'].update(status='STALE'),
                   lambda s:s['channels']['windows'].update(status='PARTIAL'),
                   lambda s:s.update(foreground=99),
                   lambda s:s['external_foreground'].update(app='C:\\secret\\editor.exe')):
        s=observed(); mutate(s)
        assert capture_application(lambda:s,clock=lambda:10.) is None
    cue=capture_application(lambda:observed(),clock=lambda:10.)
    assert cue.words==frozenset({'editor'}) and 'private' not in repr(cue)


def test_decay_keeps_original_acquisition_time():
    cue=capture_application(lambda:observed(),clock=lambda:10.)
    a=attention_input(cue,lambda:observed(), 'programa',clock=lambda:10.)
    b=attention_input(cue,lambda:observed(10.3),'programa',clock=lambda:10.3)
    assert abs(b[1]/a[1]-.5)<1e-6


def test_gate_pressure_and_scope_mismatch_preserve_baseline():
    rows,plan=setup(); reader=lambda:observed()
    cue=capture_application(reader,clock=lambda:10.)
    assert apply(rows,plan,cue,reader,pressure='CRITICAL')[0] is plan
    mixed=(rows[0],rows[1],replace(rows[2],relation=replace(rows[2].relation,scope='other')))
    assert apply(mixed,plan,cue,reader)[0] is plan


def test_no_change_to_expansion_or_source_set():
    rows,_=setup(); reader=lambda:observed(); cue=capture_application(reader,clock=lambda:10.)
    children={'interface gráfica':(candidate('interface gráfica','is_a','componente',source=2),)}
    plan,refs,urls,expansion=expand_memory_plan('programa',rows,lambda x:children.get(x,()),max_lookups=2)
    chosen,r=apply(rows,plan,cue,reader)
    assert r['order_changed'] and chosen.sections[2:]==plan.sections[2:]
    assert urls==['https://pt.wikipedia.org/?oldid=1','https://pt.wikipedia.org/?oldid=2']
    assert any(ref['subject']=='interface gráfica' for ref in refs)
    assert not r['expansion_order_changed']


def test_frozen_context_comparison_against_same_lexical_cue():
    from wave_functional_recall import _words
    cases=(('editor.exe','interface gráfica','editor de texto',True),
           ('terminal.exe','menu principal','terminal de comandos',True),
           ('paint.exe','barra lateral','editor paint',True),
           ('calculadora.exe','interface gráfica','editor de texto',False),
           ('browser.exe','menu principal','terminal de comandos',False),
           ('editor.exe','editor visual','editor de texto',False))
    for app,a,b,expected in cases:
        rows=root('programa',a,b); plan=memory_plan('programa',rows)[0]
        reader=lambda:observed(app=app)
        cue=capture_application(reader,clock=lambda:10.)
        chosen,r=apply(rows,plan,cue,reader)
        lexical=len(cue.words&_words(b))>len(cue.words&_words(a))
        assert r['order_changed']==lexical==expected
        assert chosen.sections[1][1][0].object==(b if expected else a)


def test_persisted_hmem_perceptual_waves_moac_contract(tmp_path):
    """Real extraction, persistence, read-only recall, FHRR and realization.
    Foreground and clock are controlled fixtures, not a native capture.
    """
    import sqlite3
    from contextlib import closing
    from hyperdimensional import FHRRHyperdimensionalEngine
    from moac_conceptual_memory import ConceptualIndex, PUBLIC_SCOPE
    from moac_semantic import source_candidates
    from wave_auxiliary_budget import WaveAuxiliaryBudget

    path=tmp_path/'attention.sqlite'
    index=ConceptualIndex(path)
    source=dict(title='Programa',url='https://pt.wikipedia.org/?oldid=12345',
        extract='Programa é uma estrutura. Programa possui interface gráfica. Programa possui editor de texto.')
    candidates,_=source_candidates([source],PUBLIC_SCOPE)
    assert len(candidates)==3
    assert index.ingest_public(PUBLIC_SCOPE,source,candidates,
                               origin_scope='fixture')['added']==3
    def dump():
        with closing(sqlite3.connect(path)) as conn:
            return tuple(conn.iterdump())
    before=dump()
    reader=ConceptualIndex(path,read_only=True)
    rows=reader.recall_public(PUBLIC_SCOPE,'programa',PUBLIC_SCOPE)
    assert len(rows)==3
    # Use the actual persisted ordering; choose an independent foreground
    # cue matching its second component to exercise a real reorder.
    parts=[r for r in rows if r.relation.predicate=='has_part']
    assert len(parts)==2
    token=parts[-1].object_surface.split()[0]
    snapshot=lambda:observed(app=token+'.exe')
    clock=lambda:10.
    cue=capture_application(snapshot,clock=clock)
    assert cue is not None
    engine=FHRRHyperdimensionalEngine(dimension=10000)
    auxiliary=WaveAuxiliaryBudget(task_reader=lambda:None,clock=clock)
    baseline,refs,urls,_=expand_memory_plan('programa',rows,
        lambda name:reader.recall_public(PUBLIC_SCOPE,name,PUBLIC_SCOPE))
    chosen,receipt=contextual_plan(baseline,rows,'programa','O que é um programa?',
        engine,auxiliary=auxiliary,planner=memory_plan,clock=clock,
        perceptual_cue=cue,perceptual_reader=snapshot)
    assert receipt['status']=='REORDERED_ROOT_PRESENTATION'
    section=next(cs for h,cs in chosen.sections if h=='Componentes')
    assert section[0].object==parts[-1].object_surface
    assert urls==[source['url']]
    assert not receipt['facts_verified'] and not receipt['action_authorized']
    assert not receipt['expansion_order_changed']
    text,spans=realize(chosen)
    assert verify_realization(chosen,text,spans)
    assert len(refs)==3 and all(r['url']==source['url'] for r in refs)
    assert 'private window title' not in repr(receipt)
    # Same real candidates and engine, but the foreground identity changes.
    changed=lambda:observed(app='calculadora.exe')
    fallback,other=contextual_plan(baseline,rows,'programa','O que é um programa?',
        engine,auxiliary=auxiliary,planner=memory_plan,clock=clock,
        perceptual_cue=cue,perceptual_reader=changed)
    assert fallback is baseline and other['status']=='PERCEPTUAL_CONTEXT_UNAVAILABLE'
    assert dump()==before



def test_absent_optional_cue_does_not_disable_existing_quantized_recall():
    rows,plan=setup()
    kwargs=dict(auxiliary=gate(),planner=memory_plan,clock=lambda:10.,quantized_bits=8)
    baseline,r=contextual_plan(plan,rows,'programa','programa editor',PhasorFixture(),**kwargs)
    def forbidden():raise AssertionError('no new observation without acquired cue')
    chosen,receipt=contextual_plan(plan,rows,'programa','programa editor',PhasorFixture(),
        perceptual_cue=None,perceptual_reader=forbidden,**{**kwargs,'auxiliary':gate()})
    assert chosen==baseline and receipt['status']==r['status']
    assert receipt['perceptual_status']=='NO_CUE_QUANTIZED_FALLBACK'
    assert not receipt['perceptual_attention'] and not receipt['action_authorized']
    assert receipt['quantization']['quantized_scores']>0


def test_acquired_cue_expiry_does_not_fall_back_to_unguarded_promotion():
    rows,plan=setup()
    cue=capture_application(lambda:observed(),clock=lambda:10.)
    chosen,r=contextual_plan(plan,rows,'programa','O que é um programa?',PhasorFixture(),
        auxiliary=gate(),planner=memory_plan,clock=lambda:10.7,quantized_bits=8,
        perceptual_cue=cue,perceptual_reader=lambda:observed(10.7))
    assert chosen is plan and r['status']=='PERCEPTUAL_CONTEXT_UNAVAILABLE'
    assert r['perceptual_attention'] and not r['action_authorized']
