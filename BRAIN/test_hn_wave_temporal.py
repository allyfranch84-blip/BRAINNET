import numpy as np
import pytest
from active_wave_field import ActiveWaveField
from wave_scope import ScopedWaveField, indexed_task, wave_origin
from hn_incremental import PhaseProjection


def test_same_snapshot_phase_zero_equals_decay_and_preserves_original():
    now=[10.]
    f=ActiveWaveField(clock=lambda:now[0])
    v=np.ones(8,dtype=np.complex64)
    assert f.ingest("binding",v,sequence=1,captured_at=10.)
    now[0]=12.
    before=f.context_vector().copy()
    arms=f.temporal_contexts(0.)
    assert np.allclose(arms["static"],2*arms["decay"])
    assert np.allclose(arms["decay"],arms["phase"])
    assert np.allclose(before,f.context_vector())
    arms=f.temporal_contexts(.25)
    assert np.allclose(arms["phase"],-arms["decay"])
    assert f.snapshot()["sequence"]==1
    assert np.allclose(before,f.context_vector())


def test_phase_changes_actual_candidate_ranking_in_same_task():
    now=[10.]
    f=ScopedWaveField(clock=lambda:now[0])
    with indexed_task("a"),wave_origin("hmem"):
        assert f.observe("binding",np.array([1,0]))
        now[0]+=1.
        r=f.compare_temporal(task_id="a",query=[0,1],candidates=[[1,0],[-1,0]],frequency_hz=.5)
        assert r["status"]=="EXPERIMENTAL"
        assert r["arms"]["query_only"]["top_index"] is None
        assert r["arms"]["static"]["top_index"]==0
        assert r["arms"]["decay"]["top_index"]==0
        assert r["arms"]["phase"]["top_index"]==1
        assert r["phase_changes_top"]
        assert not r["production_result_changed"] and not r["action_authorized"]


def test_zero_phase_ablation_task_isolation_and_expiry():
    now=[10.]
    f=ScopedWaveField(clock=lambda:now[0])
    kwargs=dict(query=[0,1],candidates=[[1,0],[-1,0]],frequency_hz=0.)
    with indexed_task("a"),wave_origin("hmem"):
        assert f.observe("binding",[1,0])
    with indexed_task("b"),wave_origin("hmem"):
        assert f.observe("binding",[-1,0])
        assert f.compare_temporal(task_id="a",**kwargs)["status"]=="SCOPE_REQUIRED"
        r=f.compare_temporal(task_id="b",**kwargs)
        assert r["arms"]["phase"]["top_index"]==1
    assert f.compare_temporal(task_id="a",**kwargs)["status"]=="SCOPE_REQUIRED"
    with indexed_task("a"):
        r=f.compare_temporal(task_id="a",**kwargs)
        assert r["producer_count"]==1
        assert r["arms"]["decay"]==r["arms"]["phase"]
        assert r["arms"]["phase"]["top_index"]==0
        now[0]+=13
        assert f.compare_temporal(task_id="a",**kwargs)["status"]=="EMPTY"


@pytest.mark.parametrize("freq",[float("nan"),5.,[.1,.2,.3]])
def test_invalid_frequency_fails_closed(freq):
    now=[10.]
    f=ScopedWaveField(clock=lambda:now[0])
    with indexed_task("a"):
        assert f.observe("binding",[1,0])
        r=f.compare_temporal(task_id="a",query=[0,1],candidates=[[1,0],[-1,0]],frequency_hz=freq)
        assert r["status"]=="INVALID_INPUT"
        assert not r["action_authorized"] and "arms" not in r


def test_hn_projection_is_accepted_by_existing_field():
    now=[10.]
    p=PhaseProjection(3,128)
    f=ScopedWaveField(clock=lambda:now[0])
    candidates=[p.encode([1,0,0]),p.encode([0,1,0])]
    with indexed_task("a"),wave_origin("reasoning"):
        assert f.observe("binding",candidates[0])
        now[0]+=.75
        r=f.compare_temporal(task_id="a",query=p.encode([1,1,0]),candidates=candidates,
                             frequency_hz=np.linspace(0,.5,128))
        assert r["status"]=="EXPERIMENTAL"
        assert all(np.isfinite(a["scores"]).all() for a in r["arms"].values())
        assert not r["frequency_learned"] and not r["semantic_identity_verified"]
