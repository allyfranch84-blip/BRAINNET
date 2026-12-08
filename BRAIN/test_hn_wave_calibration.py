import numpy as np
import pytest
from hn_wave_calibration import calibrate_frequency
from hn_incremental import PhaseProjection
from wave_scope import indexed_task


class ControlledProjection:
    """Exact orthogonal phasors to isolate the ranking mechanism, not encoder."""
    def encode(self,x):
        return np.tile(np.asarray(x,dtype=np.complex64),16)
    def metadata(self):
        return {"version":"controlled-fixture","dimension":32}


def episode(i, *, expected=1, age=1.):
    return dict(id=i,source_group="source-"+i,
        events=[dict(at=0.,producer="hmem",operation="binding",embedding=[1,1])],
        query=[1,-1],candidates=[[1,1],[-1,-1]],expected_index=expected,query_at=age)


def test_frequency_fitted_on_train_and_changes_heldout_ranking():
    p=ControlledProjection()
    r=calibrate_frequency(p,train=[episode("t")],validation=[episode("v",age=1.1)],
                          test=[episode("e",age=.9)])
    assert r["trained_frequency_hz"]==.5
    assert r["selected_frequency_hz"]==.5 and r["candidate_eligible_in_lab"]
    assert r["test_selected"]["phase"]["correct"]==1
    assert r["test_selected"]["decay"]["correct"]==0
    assert r["validation_gain_over_decay"]==1
    assert not r["production_promoted"] and not r["neural_weights_trained"]
    assert not r["coupling_learned"] and not r["action_authorized"]


def test_validation_regression_rejects_and_final_test_cannot_change_selection():
    p=ControlledProjection()
    args=dict(train=[episode("t")],validation=[episode("v",expected=0)])
    a=calibrate_frequency(p,**args,test=[episode("e",expected=0)])
    b=calibrate_frequency(p,**args,test=[episode("e",expected=1)])
    assert a["trained_frequency_hz"]==b["trained_frequency_hz"]==.5
    assert a["selected_frequency_hz"]==b["selected_frequency_hz"]==0.
    assert a["validation_lost_correct"]["decay"]==1
    assert not a["candidate_eligible_in_lab"]
    assert a["test_selected"]["phase"]==a["test_selected"]["decay"]
    assert a["test_selected"]["phase"]["correct"]!=b["test_selected"]["phase"]["correct"]


def test_zero_wins_training_tie():
    r=calibrate_frequency(ControlledProjection(),train=[episode("t",expected=0)],
                          validation=[episode("v",expected=0)],test=[episode("e")])
    assert r["trained_frequency_hz"]==r["selected_frequency_hz"]==0.


def test_source_groups_and_ids_not_shared_between_splits():
    p=ControlledProjection()
    a,b,c=episode("t"),episode("v"),episode("e")
    b["source_group"]=a["source_group"]
    with pytest.raises(ValueError,match="SOURCE_GROUP_LEAKAGE"):
        calibrate_frequency(p,train=[a],validation=[b],test=[c])
    b=episode("t")
    with pytest.raises(ValueError,match="INVALID_EPISODE_ID"):
        calibrate_frequency(p,train=[a],validation=[b],test=[c])


def test_expired_or_throttled_events_not_silently_used():
    p=ControlledProjection()
    args=dict(validation=[episode("v")],test=[episode("e")])
    with pytest.raises(ValueError,match="REPLAY_EMPTY"):
        calibrate_frequency(p,train=[episode("t",age=13.)],**args)
    a=episode("t")
    a["events"].append(dict(a["events"][0],at=.01))
    with pytest.raises(ValueError,match="REPLAY_EVENT_REJECTED"):
        calibrate_frequency(p,train=[a],**args)


def test_real_projection_and_existing_scoped_field():
    p=PhaseProjection(2,128)
    args=dict(train=[episode("t")],validation=[episode("v")],test=[episode("e")])
    r=calibrate_frequency(p,**args)
    assert r["projection"]["version"]=="random-phase-projection-v1"
    assert len(r["train_scores"])==7
    assert r["selected_frequency_hz"] in r["frequency_grid_hz"]
    with indexed_task("unrelated"):
        with pytest.raises(ValueError,match="LAB_REPLAY_REQUIRES_NO_LIVE_TASK"):
            calibrate_frequency(p,**args)
