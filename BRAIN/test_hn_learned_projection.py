import numpy as np
import pytest
from hyperdimensional import FHRRHyperdimensionalEngine
from hn_incremental import PhaseProjection
from hn_learned_projection import (
    LearnedProjection, pair_loss_gradient, fit_projection, compare_adapters
)


def row(i,label,x):
    return {"id":i,"label":label,"embedding":x}


def fixture():
    # Artificial nuisance coordinate shared by both classes.
    return dict(metric_train=[
        row("m1","A",[1,0,2]),row("m2","A",[1,.1,3]),
        row("m3","B",[0,1,2]),row("m4","B",[.1,1,3]),
        row("m5","A",[1,0,-2]),row("m6","B",[0,1,-2])],
        prototype_train=[row("p1","A",[1,.04,2.4]),row("p2","B",[.04,1,-2.4])],
        validation_eval=[row("v1","A",[1,.03,-1.8]),row("v2","B",[.03,1,1.8])],
        test_eval=[row("e1","A",[1,.02,-1.9]),row("e2","B",[.02,1,1.9])])


def test_gradient_matches_finite_difference():
    a=np.array([[1.,2,3],[3,1,2]])
    b=np.array([[2.,1,3],[1,2,3]])
    y=np.array([1.,0.])
    w=np.array([.2,-.4,.1])
    _,g=pair_loss_gradient(w,a,b,y)
    for j in range(3):
        delta=np.zeros(3);delta[j]=1e-5
        plus,_=pair_loss_gradient(w+delta,a,b,y)
        minus,_=pair_loss_gradient(w-delta,a,b,y)
        assert g[j]==pytest.approx((plus-minus)/2e-5,abs=1e-6)


def test_supervised_weights_change_loss_reduces_and_base_is_unchanged():
    p=PhaseProjection(3,512)
    before=p.matrix.copy()
    a,r=fit_projection(p,fixture()["metric_train"])
    b,s=fit_projection(p,fixture()["metric_train"])
    assert r["weights_changed"] and r["optimizer_steps"]>0
    assert r["final_loss"]<r["initial_loss"]
    assert np.array_equal(a.log_scale,b.log_scale)
    assert a.metadata()["weights_sha256"]==b.metadata()["weights_sha256"]
    assert np.array_equal(p.matrix,before)
    assert not a.log_scale.flags.writeable
    assert np.allclose(np.abs(a.encode([1,2,3])),1)


def test_four_arms_and_final_test_does_not_choose_candidate():
    p=PhaseProjection(3,512)
    e=FHRRHyperdimensionalEngine(512)
    f=fixture()
    a=compare_adapters(p,e,**f)
    f["test_eval"][0]["label"]="B"
    f["test_eval"][1]["label"]="A"
    b=compare_adapters(p,e,**f)
    assert set(a["arms"])=={"real_fixed","fhrr_fixed","real_learned","fhrr_learned"}
    assert a["adapter"]["weights_sha256"]==b["adapter"]["weights_sha256"]
    for k in ("real_learned","fhrr_learned"):
        assert a["arms"][k]["eligible_in_lab"]==b["arms"][k]["eligible_in_lab"]
        assert a["arms"][k]["test_correct"]+b["arms"][k]["test_correct"]<=2
    assert not a["production_promoted"] and not a["encoder_trained"]
    assert not a["temporal_dynamics"] and not a["persistent_memory_written"]


def test_no_reuse_of_validation_embeddings_in_final_test():
    p=PhaseProjection(3,512); e=FHRRHyperdimensionalEngine(512)
    f=fixture()
    f["test_eval"][0]["embedding"]=f["validation_eval"][0]["embedding"]
    with pytest.raises(ValueError,match="EXACT_VALIDATION_TEST_OVERLAP"):
        compare_adapters(p,e,**f)


def test_no_fit_on_validation_or_prototype_id_collision():
    p=PhaseProjection(3,512); e=FHRRHyperdimensionalEngine(512)
    f=fixture()
    f["metric_train"][0]["id"]=f["validation_eval"][0]["id"]
    with pytest.raises(ValueError,match="INVALID_OR_DUPLICATE_SAMPLE"):
        compare_adapters(p,e,**f)


def test_zero_adapter_matches_fixed_phase_map():
    p=PhaseProjection(3,512)
    a=LearnedProjection(p,[0,0,0])
    assert np.allclose(a.encode([1,2,3]),p.encode([1,2,3]),atol=1e-6)


def test_insufficient_pairs_and_budget():
    p=PhaseProjection(3,512)
    rows=fixture()["metric_train"]
    with pytest.raises(ValueError,match="INVALID_TRAIN_BUDGET"):
        fit_projection(p,rows,steps=65)
    rows=[dict(r,label="A") for r in rows]
    with pytest.raises(ValueError,match="INSUFFICIENT_POSITIVE_OR_NEGATIVE_PAIRS"):
        fit_projection(p,rows)
