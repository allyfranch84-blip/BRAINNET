"""Isolated synthetic evidence tests, no LLM, sensors or live database."""
import pytest
from abstract_understanding import (
    AbstractUnderstanding, Observation, Proposal, Relation, Verification,
    relation_vector,
)

def resolve(ident):
    return [{"id": ident, "surface": {"a": "O objeto A", "b": "o componente B",
                                     "c": "o componente C"}.get(ident, ident)}]

def teacher(modality="text", negative=False, scope="lab"):
    return Proposal(Relation("a", "has_part", "b", scope, negative),
                    Observation(modality, "teacher-1"))

def verifier(proposal):
    return Verification(proposal.relation.fingerprint,
                        Observation("structural", "independent-1"), "SUPPORTED")

def test_unlearned_and_verified_writing_without_inference():
    brain = AbstractUnderstanding(resolve, verifier)
    assert brain.write("a", "lab")["status"] == "UNKNOWN"
    assert brain.learn(teacher()) == "SUPPORTED_IN_SCOPE"
    result = brain.write("a", "lab")
    assert result["text"] == "O objeto A possui o componente B."
    assert result["inference_calls"] == 0
    assert result["evidence_ids"] == ["independent-1"]
    assert brain.write("a", "other")["status"] == "UNKNOWN"

@pytest.mark.parametrize("modality", ["text", "audio", "visual", "motor"])
def test_same_abstract_identity_across_modalities(modality):
    brain = AbstractUnderstanding(resolve, verifier)
    assert brain.learn(teacher(modality)) == "SUPPORTED_IN_SCOPE"
    assert brain.learn(teacher("text")) == "ALREADY_SUPPORTED"
    assert brain.write("a", "lab")["text"] == "O objeto A possui o componente B."

@pytest.mark.parametrize("bad", ["same", "wrong", "simulation", "inconclusive", "refuted"])
def test_proposals_cannot_self_certify(bad):
    def verify(p):
        return Verification("0"*64 if bad == "wrong" else p.relation.fingerprint,
            Observation("simulation" if bad == "simulation" else "text",
                        p.origin.evidence_id if bad == "same" else "other"),
            {"inconclusive":"INCONCLUSIVE", "refuted":"REFUTED"}.get(bad, "SUPPORTED"))
    brain = AbstractUnderstanding(resolve, verify)
    assert brain.learn(teacher()) == "NOT_CONSOLIDATED"
    assert brain.write("a", "lab")["status"] == "UNKNOWN"

def test_conflict_abstains_instead_of_overwriting():
    brain = AbstractUnderstanding(resolve, verifier)
    brain.learn(teacher())
    assert brain.learn(teacher(negative=True)) == "CONFLICT"
    assert brain.write("a", "lab")["status"] == "CONFLICT"
    assert not brain.write("a", "lab")["text"]

def test_composes_new_statement_from_relations_not_cached_answers():
    brain = AbstractUnderstanding(resolve, verifier)
    brain.learn(teacher())
    brain.learn(Proposal(Relation("a", "enables", "c", "lab"),
                         Observation("visual", "teacher-2")))
    result = brain.write("a", "lab")
    assert result["text"] == "O objeto A permite o componente C. O objeto A possui o componente B."

def test_unresolved_identity_cannot_learn():
    brain = AbstractUnderstanding(lambda _: [], verifier)
    with pytest.raises(ValueError):
        brain.learn(teacher())

def test_fhrr_preserves_role_and_value_recovery():
    from hyperdimensional import FHRRHyperdimensionalEngine
    vsa = FHRRHyperdimensionalEngine(dimension=10000)
    r = teacher().relation
    vector = relation_vector(r, vsa)
    subject = vsa.unbind(vector, vsa.generate_vector("P61:role:subject"))
    assert vsa.similarity(subject, vsa.generate_vector("P61:value:a")) > .25
    assert vsa.similarity(subject, vsa.generate_vector("P61:value:a")) > vsa.similarity(subject, vsa.generate_vector("P61:value:b"))
    reversed_vector = relation_vector(Relation("b", "has_part", "a", "lab"), vsa)
    assert vsa.similarity(vector, reversed_vector) < .9
