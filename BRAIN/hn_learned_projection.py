"""HN03: supervised metric adapter for existing HN01/02 prototypes.
One trainable diagonal layer, shared by real and FHRR representations.
Lab only: no encoder training, persistence, sensor, action or live-kernel hook.
"""
import hashlib
import math
import time
import numpy as np
from hn_incremental import PrototypeTrial, _validate_splits


class LearnedProjection:
    """A frozen positive feature scale followed by the existing phase map."""
    def __init__(self, base, log_scale):
        values = np.asarray(log_scale, dtype=np.float64)
        if values.shape != (base.input_dim,) or not np.isfinite(values).all() or np.max(np.abs(values)) > 2.0:
            raise ValueError("INVALID_ADAPTER_WEIGHTS")
        self.base = base
        self.input_dim, self.dimension = base.input_dim, base.dimension
        self.log_scale = values.copy()
        self.log_scale.setflags(write=False)
        self.scale = np.exp(self.log_scale).astype(np.float32)
        self.scale.setflags(write=False)

    def unit(self, value):
        x = self.base.unit(value) * self.scale
        return x / np.linalg.norm(x)

    def encode(self, value):
        return np.exp(1j * (self.unit(value) @ self.base.matrix)).astype(np.complex64)

    def metadata(self):
        return {"version": "learned-diagonal-metric-v1", "base": self.base.metadata(),
                "trainable_parameters": self.input_dim,
                "weights_sha256": hashlib.sha256(self.log_scale.astype("<f8").tobytes()).hexdigest(),
                "weight_bytes": self.log_scale.nbytes + self.scale.nbytes}


def pair_loss_gradient(log_scale, left, right, targets, *, regularization=.01):
    """Squared cosine error and analytic gradient through L2 normalization.
    Same class target +1, different class target 0 (not factual identity).
    """
    w = np.exp(log_scale)
    a, b = left*w, right*w
    a = a / np.linalg.norm(a, axis=1, keepdims=True)
    b = b / np.linalg.norm(b, axis=1, keepdims=True)
    cosine = np.sum(a*b, axis=1)
    residual = cosine-targets
    dc = 2*a*b-cosine[:,None]*(a*a+b*b)
    loss = float(np.mean(residual**2)+regularization*np.mean(log_scale**2))
    grad = np.mean(2*residual[:,None]*dc, axis=0)+2*regularization*log_scale/log_scale.size
    return loss, grad


def fit_projection(base, rows, *, steps=40, rate=.4):
    """Deterministic bounded supervised training, train partition only."""
    if type(steps) is not int or not 1 <= steps <= 64 or not math.isfinite(rate) or not 0 < rate <= 1:
        raise ValueError("INVALID_TRAIN_BUDGET")
    if not isinstance(rows,(tuple,list)) or not 4 <= len(rows) <= 128:
        raise ValueError("INVALID_TRAIN_SIZE")
    _validate_splits(base, {"metric_train":rows})
    vectors = np.stack([base.unit(r["embedding"]) for r in rows]).astype(np.float64)
    labels = [r["label"] for r in rows]
    # Balanced pair sample; deterministic order, not selected from evaluation.
    pos, neg = [], []
    for i in range(len(rows)):
        for j in range(i+1,len(rows)):
            (pos if labels[i]==labels[j] else neg).append((i,j))
    n = min(len(pos),len(neg),128)
    if n < 2:
        raise ValueError("INSUFFICIENT_POSITIVE_OR_NEGATIVE_PAIRS")
    rng = np.random.default_rng(42)
    pairs = [pos[i] for i in rng.choice(len(pos),n,replace=False)]
    pairs += [neg[i] for i in rng.choice(len(neg),n,replace=False)]
    l,r = np.asarray(pairs).T
    a,b = vectors[l],vectors[r]
    targets = np.r_[np.ones(n),np.zeros(n)]
    weights = np.zeros(base.input_dim,dtype=np.float64)
    start,_ = pair_loss_gradient(weights,a,b,targets)
    history = [start]
    for _ in range(steps):
        _,grad = pair_loss_gradient(weights,a,b,targets)
        candidate = np.clip(weights-rate*grad,-2,2)
        loss,_ = pair_loss_gradient(candidate,a,b,targets)
        if not np.isfinite(loss):
            raise ValueError("NONFINITE_TRAINING")
        if loss > history[-1]:
            break
        weights = candidate
        history.append(loss)
    adapter = LearnedProjection(base,weights)
    return adapter, {"initial_loss":start,"final_loss":history[-1],
                     "optimizer_steps":len(history)-1,"pair_count":2*n,
                     "weights_changed":bool(np.any(weights!=0))}


def compare_adapters(base, engine, *, metric_train, prototype_train, validation_eval, test_eval,
                     steps=40, rate=.4):
    """Compare four arms; validation decides lab eligibility, test only reports.
    All prototypes are rebuilt under each projection; never reuse stale sums.
    """
    _validate_splits(base,dict(metric_train=metric_train,prototype_train=prototype_train,
                                validation_eval=validation_eval,test_eval=test_eval))
    val_vectors = {base.unit(r["embedding"]).tobytes() for r in validation_eval}
    test_vectors = {base.unit(r["embedding"]).tobytes() for r in test_eval}
    if val_vectors & test_vectors:
        raise ValueError("EXACT_VALIDATION_TEST_OVERLAP")
    classes = {r["label"] for r in prototype_train}
    if not classes or not {r["label"] for r in (*validation_eval,*test_eval)} <= classes:
        raise ValueError("INVALID_EVALUATION_CLASSES")
    t = time.perf_counter()
    learned, training = fit_projection(base,metric_train,steps=steps,rate=rate)
    training["seconds"] = time.perf_counter()-t
    results, val_flags = {},{}
    for name,proj,method in (("real_fixed",base,"real"),("fhrr_fixed",base,"fhrr"),
                             ("real_learned",learned,"real"),("fhrr_learned",learned,"fhrr")):
        t=time.perf_counter()
        model=PrototypeTrial(proj,engine,method=method)
        for row in prototype_train:
            model.update(row["label"],row["embedding"])
        def evaluate(rows):
            predicted=[model.predict(r["embedding"]) for r in rows]
            flags=[p==r["label"] for p,r in zip(predicted,rows)]
            return flags,sum(p is None for p in predicted)
        v,va=evaluate(validation_eval)
        val_flags[name]=v
        results[name]={"validation_correct":sum(v),"validation_abstained":va,
                       "prototype_payload_bytes":sum(x.nbytes for x in model.sums.values()),
                       "validation_seconds_including_prototypes":time.perf_counter()-t}
        # Test is diagnostic only; never used to choose or fit weights.
        t=time.perf_counter()
        te,ta=evaluate(test_eval)
        results[name].update(test_correct=sum(te),test_abstained=ta,
                             test_seconds=time.perf_counter()-t)
    for method in ("real","fhrr"):
        fixed,adaptive=method+"_fixed",method+"_learned"
        old,new=val_flags[fixed],val_flags[adaptive]
        lost=sum(a and not b for a,b in zip(old,new))
        results[adaptive].update(validation_lost_correct=lost,
            eligible_in_lab=training["weights_changed"] and lost==0 and sum(new)>sum(old))
    return {"schema":"brainnet.hn03.lab.v1","adapter":learned.metadata(),"training":training,
            "validation_total":len(validation_eval),"test_total":len(test_eval),"arms":results,
            "encoder_trained":False,"production_promoted":False,"temporal_dynamics":False,
            "persistent_memory_written":False,"action_authorized":False}
