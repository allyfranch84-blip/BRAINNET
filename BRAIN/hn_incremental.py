"""HN01/HN02: bounded lab experiment of neural embeddings and incremental FHRR.
No weights training, persistence, new memory index, motor access or WAVES dynamics.
The existing FHRR engine is injected by the laboratory, never the live kernel.
"""
import math
import time
import numpy as np


class PhaseProjection:
    """Fixed random projection of unit real vectors into unit complex phasors."""
    def __init__(self, input_dim, dimension, *, seed=42):
        if (type(input_dim) is not int or type(dimension) is not int
                or not 1 <= input_dim <= 2048 or not 32 <= dimension <= 16384
                or input_dim * dimension > 4_194_304
                or type(seed) is not int or not 0 <= seed < 2**32):
            raise ValueError("INVALID_PROJECTION_BUDGET")
        self.input_dim, self.dimension, self.seed = input_dim, dimension, seed
        self.matrix = np.random.default_rng(seed).standard_normal(
            (input_dim, dimension), dtype=np.float32)
        self.matrix.setflags(write=False)

    def unit(self, value):
        a = np.asarray(value, dtype=np.float64)
        if a.shape != (self.input_dim,) or not np.isfinite(a).all():
            raise ValueError("INVALID_EMBEDDING")
        norm = np.linalg.norm(a)
        if not np.isfinite(norm) or norm <= 1e-12:
            raise ValueError("INVALID_EMBEDDING_NORM")
        return (a / norm).astype(np.float32)

    def encode(self, value):
        phases = self.unit(value) @ self.matrix
        return np.exp(1j * phases).astype(np.complex64)

    def metadata(self):
        return {"version": "random-phase-projection-v1", "input_dim": self.input_dim,
                "dimension": self.dimension, "seed": self.seed,
                "matrix_bytes": self.matrix.nbytes}


class PrototypeTrial:
    """Incremental prototype sums, only in laboratory RAM.
    Both comparison methods see the same explicitly labelled training stream.
    """
    def __init__(self, projection, engine, *, method):
        if method not in ("real", "fhrr") or engine.dim != projection.dimension:
            raise ValueError("INCOMPATIBLE_ENGINE")
        self.projection, self.engine, self.method = projection, engine, method
        self.sums, self.counts = {}, {}

    def copy(self):
        other = PrototypeTrial(self.projection, self.engine, method=self.method)
        other.sums = {k: v.copy() for k,v in self.sums.items()}
        other.counts = dict(self.counts)
        return other

    def _encode(self, value):
        return self.projection.unit(value) if self.method == "real" else self.projection.encode(value)

    def update(self, label, value):
        if not isinstance(label, str) or not 1 <= len(label) <= 80 or not label.strip():
            raise ValueError("INVALID_LABEL")
        if sum(self.counts.values()) >= 256 or (label not in self.sums and len(self.sums) >= 32):
            raise ValueError("PROTOTYPE_CAPACITY")
        v = self._encode(value)
        self.sums[label] = self.sums[label] + v if label in self.sums else v.copy()
        self.counts[label] = self.counts.get(label, 0) + 1

    def predict(self, value):
        v = self._encode(value)
        scores = []
        for label, total in self.sums.items():
            if self.method == "real":
                norm = float(np.linalg.norm(total))
                if norm <= 1e-8:
                    continue
                score = float(np.dot(v, total/norm))
            else:
                # Cancellation of an accumulated component carries no phase evidence.
                valid = np.abs(total) > 1e-8
                if not valid.any():
                    continue
                proto = np.zeros(total.shape, dtype=np.complex64)
                proto[valid] = total[valid] / np.abs(total[valid])
                score = self.engine.similarity(v, proto)
            if math.isfinite(score):
                scores.append((label, score))
        scores.sort(key=lambda x: (-x[1], x[0]))
        # Exact/near ties have no unique prediction. No calibrated confidence.
        if not scores or (len(scores) > 1 and scores[0][1]-scores[1][1] <= 1e-6):
            return None
        return scores[0][0]


def _validate_splits(projection, splits):
    ids, train_vectors, eval_vectors = set(), set(), set()
    for name, rows in splits.items():
        if not isinstance(rows, (list,tuple)) or not 1 <= len(rows) <= 128:
            raise ValueError("INVALID_SPLIT")
        for row in rows:
            if not isinstance(row, dict) or set(row) != {"id","label","embedding"}:
                raise ValueError("INVALID_SAMPLE")
            i, label = row["id"], row["label"]
            if (not isinstance(i,str) or not 1 <= len(i) <= 100 or i in ids
                    or not isinstance(label,str) or not 1 <= len(label) <= 80 or not label.strip()):
                raise ValueError("INVALID_OR_DUPLICATE_SAMPLE")
            ids.add(i)
            vector = projection.unit(row["embedding"]).tobytes()
            (train_vectors if name.endswith("train") else eval_vectors).add(vector)
    if train_vectors & eval_vectors:
        raise ValueError("EXACT_TRAIN_EVAL_OVERLAP")


def evaluate_increment(projection, engine, *, old_train, new_train, old_eval, new_eval,
                       old_test=None, new_test=None):
    """Compare retention and acquisition with held-out samples.
    A candidate is accepted in this experiment only if no previously correct
    old item is lost and new validation accuracy increases. Optional separate
    test partitions report the frozen decision; they never select a candidate.
    Without them, results are validation-only. No production promotion.
    """
    splits = dict(old_train=old_train, new_train=new_train, old_eval=old_eval, new_eval=new_eval)
    has_test = old_test is not None or new_test is not None
    if has_test:
        if old_test is None or new_test is None:
            raise ValueError("BOTH_FINAL_TEST_SPLITS_REQUIRED")
        splits.update(old_test=old_test, new_test=new_test)
    _validate_splits(projection, splits)
    if has_test:
        validation_vectors = {projection.unit(r["embedding"]).tobytes()
                              for r in (*old_eval, *new_eval)}
        final_vectors = {projection.unit(r["embedding"]).tobytes()
                         for r in (*old_test, *new_test)}
        if validation_vectors & final_vectors:
            raise ValueError("EXACT_VALIDATION_TEST_OVERLAP")
    old_labels = {r["label"] for r in old_train}
    new_labels = {r["label"] for r in new_train} - old_labels
    if (not new_labels or not {r["label"] for r in old_eval} <= old_labels
            or not {r["label"] for r in new_eval} <= new_labels
            or (has_test and (not {r["label"] for r in old_test} <= old_labels
                             or not {r["label"] for r in new_test} <= new_labels))):
        raise ValueError("INVALID_CLASS_INCREMENT")
    def correctness(model, rows):
        return [model.predict(r["embedding"]) == r["label"] for r in rows]
    results = {}
    for method in ("real", "fhrr"):
        started = time.perf_counter()
        original = PrototypeTrial(projection, engine, method=method)
        for r in old_train:
            original.update(r["label"], r["embedding"])
        old_before = correctness(original, old_eval)
        new_before = correctness(original, new_eval)
        candidate = original.copy()
        for r in new_train:
            candidate.update(r["label"], r["embedding"])
        old_after = correctness(candidate, old_eval)
        new_after = correctness(candidate, new_eval)
        lost = sum(a and not b for a,b in zip(old_before,old_after))
        gain = sum(new_after) - sum(new_before)
        accepted = lost == 0 and gain > 0
        selected = candidate if accepted else original
        results[method] = {"old_correct_before": sum(old_before), "old_correct_after": sum(old_after),
                           "old_total": len(old_eval), "lost_previously_correct": lost,
                           "new_correct_before": sum(new_before), "new_correct_after": sum(new_after),
                           "new_total": len(new_eval), "candidate_accepted_in_lab": accepted,
                           "retained_class_count": len(selected.sums),
                           "retained_training_count": sum(selected.counts.values()),
                           "seconds": time.perf_counter()-started}
        if has_test:
            test_started = time.perf_counter()
            def report_final(rows):
                before = correctness(original, rows)
                after = correctness(candidate, rows)
                # Selection is frozen before this partition is evaluated.
                return {"total": len(rows), "original_correct": sum(before),
                        "candidate_correct": sum(after),
                        "selected_correct": sum(after if accepted else before),
                        "lost_previously_correct": sum(a and not b for a,b in zip(before,after))}
            results[method]["final_test"] = {
                "old": report_final(old_test), "new": report_final(new_test),
                "selected": "candidate" if accepted else "original",
                "seconds": time.perf_counter()-test_started}
    return {"schema":"brainnet.hn_increment_experiment.v1", "projection":projection.metadata(),
            "methods":results, "independent_test_supplied":has_test,
            "selection_partition":"validation", "weights_trained":False, "temporal_dynamics":False,
            "production_promoted":False, "persistent_memory_written":False,
            "semantic_identity_verified":False, "action_authorized":False}
