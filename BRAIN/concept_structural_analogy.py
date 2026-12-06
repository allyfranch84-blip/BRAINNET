"""R03: bounded structural analogy over existing episode proposals.

FHRR is an advisory similarity, not a probability or identity resolver.
Only host-selected, same-scope contextual IDs are compared. No writes,
LLM, new store, automatic relation admission or execution authority.
"""
import math
from moac_conceptual_memory import normalized
from abstract_understanding import PREDICATES


def _features(receipt, scope, subject):
    if (receipt["scope"] != scope or receipt["role"] != "subject"
            or receipt["value"] != subject):
        raise ValueError("RECALL_CONTEXT_MISMATCH")
    if receipt["status"] == "TRUNCATED" or receipt["truncated"]:
        return None
    if receipt["status"] not in ("CANDIDATES", "NO_MATCH"):
        raise ValueError("INVALID_RECALL_STATUS")
    features = {}
    for row in receipt["candidates"]:
        roles = row["roles"]
        if (row["scope"] != scope or roles["subject"] != subject
                or roles["predicate"] not in PREDICATES
                or roles["polarity"] not in ("positive", "negative")):
            raise ValueError("INVALID_RELATION_CONTEXT")
        key = (roles["predicate"], roles["object"], roles["polarity"])
        features.setdefault(key, []).append(row["unit_id"])
    return features


def _signature(features, vsa):
    # Bind the complete predicate/object/polarity tuple. Binding each role
    # separately and bundling would reward common predicates alone.
    vectors = []
    for predicate, obj, polarity in sorted(features):
        p = vsa.generate_vector("R03:predicate:" + predicate)
        o = vsa.generate_vector("R03:object:" + obj)
        n = vsa.generate_vector("R03:polarity:" + polarity)
        vectors.append(vsa.bind(vsa.bind(p, o), n))
    return vsa.bundle(vectors)


def compare_concepts(memory, scope, target, source, *, limit=16):
    """Return analogy hypotheses, retaining evidence IDs and uncertainty.

    Explicit same-scope host access is a prerequisite, not enforced authority.
    Only positive exact shared features count as anchors; any explicit
    polarity conflict abstains. The two-anchor floor is a conservative
    heuristic, not calibrated semantic accuracy. No automatic persistence.
    """
    for ident in (target, source):
        if (not isinstance(ident, str) or not ident or len(ident) > 256
                or normalized(ident) != ident):
            raise ValueError("INVALID_CONTEXTUAL_ID")
    if target == source:
        raise ValueError("DISTINCT_CONCEPTS_REQUIRED")
    if type(limit) is not int or not 2 <= limit <= 31:
        raise ValueError("INVALID_LIMIT")
    result = {"scope": scope, "target": target, "source": source,
              "status": "INSUFFICIENT_EVIDENCE", "shared": [],
              "hypotheses": [], "fhrr_similarity": None,
              "identity_verified": False, "facts_verified": False,
              "execution_authorized": False}
    t = _features(memory.recall_episode_concepts(
        scope, target, role="subject", limit=limit), scope, target)
    s = _features(memory.recall_episode_concepts(
        scope, source, role="subject", limit=limit), scope, source)
    if t is None or s is None:
        return {**result, "status": "TRUNCATED"}
    if not t or not s:
        return result
    all_keys = set(t) | set(s)
    if any((p, o, "negative") in all_keys
           for p, o, n in all_keys if n == "positive"):
        return {**result, "status": "CONFLICT"}
    shared = sorted(k for k in set(t) & set(s) if k[2] == "positive")
    result["shared"] = [{"predicate": p, "object": o,
                         "target_units": t[(p,o,n)], "source_units": s[(p,o,n)]}
                        for p,o,n in shared]
    if len(shared) < 2:
        return result
    # No score threshold: calibration on independent data is still needed.
    if memory.vsa is not None:
        score = float(memory.vsa.similarity(_signature(t, memory.vsa),
                                           _signature(s, memory.vsa)))
        if not math.isfinite(score) or not -1.001 <= score <= 1.001:
            raise ValueError("INVALID_SIMILARITY")
        result["fhrr_similarity"] = score
    missing = sorted(k for k in set(s) - set(t) if k[2] == "positive")
    result["hypotheses"] = [
        {"subject": target, "predicate": p, "object": o,
         "status": "ANALOGY_HYPOTHESIS", "source_units": s[(p,o,n)],
         "facts_verified": False, "execution_authorized": False}
        for p,o,n in missing[:8]]
    result["status"] = "HYPOTHESES" if missing else "NO_NEW_RELATION"
    result["hypotheses_truncated"] = len(missing) > 8
    return result
