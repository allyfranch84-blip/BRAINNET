import numpy as np
import pytest
from hyperdimensional import FHRRHyperdimensionalEngine
from hn_incremental import PhaseProjection, PrototypeTrial, evaluate_increment


def row(i,label,vector):
    return {"id":i,"label":label,"embedding":vector}


def fixture():
    return dict(old_train=[row("t1","A",[1,0,0]),row("t2","B",[0,1,0])],
                new_train=[row("t3","C",[0,0,1])],
                old_eval=[row("e1","A",[1,.05,0]),row("e2","B",[.05,1,0])],
                new_eval=[row("e3","C",[0,.05,1])])


def setup():
    return PhaseProjection(3,1024),FHRRHyperdimensionalEngine(1024)


def test_reproducible_unit_phasors_and_real_engine():
    p,e=setup()
    a=p.encode([1,2,3])
    b=PhaseProjection(3,1024).encode([1,2,3])
    assert np.array_equal(a,b)
    assert np.allclose(np.abs(a),1)
    assert e.similarity(a,b)==pytest.approx(1.,abs=1e-5)
    assert e.similarity(a,p.encode([-1,-2,-3])) < .5


def test_new_class_without_forgetting_in_both_methods():
    p,e=setup()
    result=evaluate_increment(p,e,**fixture())
    for m in result["methods"].values():
        assert m["old_correct_before"]==m["old_correct_after"]==2
        assert m["new_correct_before"]==0 and m["new_correct_after"]==1
        assert m["candidate_accepted_in_lab"] and m["retained_class_count"]==3
    assert not result["production_promoted"] and not result["temporal_dynamics"]
    assert not result["weights_trained"]


def test_candidate_regression_retains_original():
    p,e=setup()
    f=fixture()
    # New class occupies the neighborhood of a previously correct A sample.
    f["new_train"]=[row("t3","C",[1,.5,0])]
    f["old_eval"][0]=row("e1","A",[1,.51,0])
    f["new_eval"]=[row("e3","C",[1,.52,0])]
    r=evaluate_increment(p,e,**f)
    for m in r["methods"].values():
        assert m["lost_previously_correct"]>=1
        assert not m["candidate_accepted_in_lab"]
        assert m["retained_class_count"]==2


def test_copy_independent_and_ties_abstain():
    p,e=setup()
    for method in ("real","fhrr"):
        a=PrototypeTrial(p,e,method=method)
        a.update("A",[1,0,0])
        b=a.copy()
        b.update("B",[1,0,0])
        assert b.predict([1,0,0]) is None
        assert a.predict([1,0,0])=="A" and list(a.counts)==["A"]


def test_duplicate_ids_and_train_eval_leakage():
    p,e=setup()
    f=fixture()
    f["old_eval"][0]["id"]="t1"
    with pytest.raises(ValueError,match="INVALID_OR_DUPLICATE_SAMPLE"):
        evaluate_increment(p,e,**f)
    f=fixture()
    f["old_eval"][0]["embedding"]=[2,0,0]
    with pytest.raises(ValueError,match="EXACT_TRAIN_EVAL_OVERLAP"):
        evaluate_increment(p,e,**f)


@pytest.mark.parametrize("v", [[0,0,0],[1,np.nan,0],[1,2]])
def test_invalid_embeddings(v):
    p,_=setup()
    with pytest.raises(ValueError):
        p.encode(v)


def test_budget_limits():
    with pytest.raises(ValueError,match="INVALID_PROJECTION_BUDGET"):
        PhaseProjection(2048,16384)
    p,e=setup()
    a=PrototypeTrial(p,e,method="real")
    for i in range(32):
        a.update(str(i),[1,0,0])
    with pytest.raises(ValueError,match="PROTOTYPE_CAPACITY"):
        a.update("overflow",[1,0,0])
