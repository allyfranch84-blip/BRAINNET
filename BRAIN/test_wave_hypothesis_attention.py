"""W7d.2 controlled clock and sensor fixtures; real cue adapter and FHRR."""
from dataclasses import replace
from copy import deepcopy
import pytest
from hyperdimensional import FHRRHyperdimensionalEngine
from wave_auxiliary_budget import WaveAuxiliaryBudget
from wave_hypothesis_attention import TemporalHypothesisContext
from wave_perceptual_attention import capture_application
from wave_scope import indexed_task, task_scope
from test_wave_hypothesis import state, edge, run, SCOPE

TASK='w7d-temporal-fixture'


def observed(t=10.,app='editor.exe',birth=1.):
    return {'at':t,'focus_state':'OBSERVED','foreground':4,
            'external_foreground':{'hwnd':4,'pid':5,'started':birth,
                                   'app':app,'owned':False,'minimized':False,
                                   'title':'private fixture'},
            'channels':{k:{'status':'OBSERVED','started':t-.1,'ended':t-.05}
                        for k in ('spatial','windows')}}


def fixture():
    s=state(left=[edge('a','part','haste','1'),edge('a','function','riscar','2')],
            right=[edge('b','part','cabo','3'),edge('b','function','pintar','4'),
                   edge('b','part','editor','5'),edge('b','material','editor','6')])
    return s


def context(t=10.,**kwargs):
    cue=capture_application(observed,clock=lambda:10.)
    assert cue is not None
    fields=dict(task_id=TASK,scope=SCOPE,concepts=('a','b'),question='compare a e b',
                cue=cue,reader=lambda:observed(t),authorize=lambda *_:True)
    fields.update(kwargs)
    return TemporalHypothesisContext(**fields)


def compare(s,ctx,t=10.,engine=None,pressure=None):
    gate=WaveAuxiliaryBudget(clock=lambda:t,task_reader=lambda:None,
                             receipt_reader=lambda:{'state':pressure})
    return run(s,clock=lambda:t,engine=engine,auxiliary=gate.session(),temporal_context=ctx)


def test_decay_changes_static_preference_and_preserves_output():
    s=fixture(); before=deepcopy(s)
    baseline=run(s)
    assert baseline['candidate_count']==2
    assert {m['right_neighbor'] for m in baseline['proposals'][0]['correspondences']}=={'cabo','pintar'}
    with indexed_task(TASK):
        fresh=compare(s,context())
        older=compare(s,context(10.5),10.5)
    f=fresh['temporal_comparison']; o=older['temporal_comparison']
    assert f['status']==o['status']=='SHADOW_COMPARED'
    assert f['static_top_changed'] and f['scalar_top_changed']
    assert o['static_top_changed'] and not o['scalar_top_changed']
    assert o['decay_changes_static_top']
    assert abs(o['weight']/f['weight']-2**(-.5/.3))<1e-9
    assert fresh['proposals']==older['proposals']==baseline['proposals']
    assert not f['production_result_changed'] and s==before
    assert f['fhrr_compared'] is False


def test_same_real_engine_and_bounded_aggregate():
    s=fixture(); engine=FHRRHyperdimensionalEngine(dimension=10000)
    with indexed_task(TASK):
        result=compare(s,context(),engine=engine)
    temporal=result['temporal_comparison']
    assert temporal['status']=='SHADOW_COMPARED' and temporal['fhrr_compared']
    assert type(temporal['fhrr_differs_from_scalar']) is bool
    assert result['proposals']==run(s)['proposals']
    assert not any(temporal[k] for k in ('facts_verified','identity_verified','action_authorized'))
    for value in ('editor','private fixture',SCOPE,TASK):
        assert value not in repr(temporal)


@pytest.mark.parametrize('change',[{'task_id':'other'},{'scope':'other'},
    {'concepts':('b','a')},{'question':'compare editor'},
    {'authorize':lambda *_:False},{'reader':lambda:observed(app='other.exe')}])
def test_task_scope_objective_explicit_query_and_authorization(change):
    s=fixture()
    with indexed_task(TASK):
        result=compare(s,context(**change))
    assert result['time_context']=='TIME_UNAVAILABLE'
    assert result['proposals']==run(s)['proposals']


def test_unbound_expired_pressure_and_no_independent_match():
    s=fixture()
    assert task_scope.get() is None
    assert compare(s,context())['time_context']=='TIME_UNAVAILABLE'
    with indexed_task(TASK):
        assert compare(s,context(10.7),10.7)['time_context']=='TIME_UNAVAILABLE'
        assert compare(s,context(),pressure='CRITICAL')['time_context']=='TIME_UNAVAILABLE'
        cue=capture_application(lambda:observed(app='calc.exe'),clock=lambda:10.)
        ctx=context(cue=cue,reader=lambda:observed(app='calc.exe'))
        assert compare(s,ctx)['time_context']=='NO_EXACT_CUE_MATCH'


def test_context_change_or_revocation_during_scoring():
    s=fixture()
    reads=iter([observed(),observed(birth=2.)])
    allows=iter([True,False])
    with indexed_task(TASK):
        changed=compare(s,context(reader=lambda:next(reads)))
        revoked=compare(s,context(authorize=lambda *_:next(allows)))
    for result in (changed,revoked):
        assert result['time_context']=='CONTEXT_CHANGED'
        assert result['proposals']==run(s)['proposals']
        assert 'weight' not in result['temporal_comparison']


def test_no_gate_no_temporal_processing_and_no_new_candidates():
    s=fixture()
    def forbidden(*_):raise AssertionError('must not read')
    ctx=context(reader=forbidden,authorize=forbidden)
    with indexed_task(TASK):
        result=run(s,temporal_context=ctx)
    assert result==run(s)
    blocked=fixture();blocked['profiles'][1]['negative_count']=1
    with indexed_task(TASK):
        assert compare(blocked,ctx)['status']=='BLOCKED_EVIDENCE'
