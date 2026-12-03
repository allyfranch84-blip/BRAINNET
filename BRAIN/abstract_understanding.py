"""P61.1A: a bounded, modality-independent relation contract.

No inference, network, persistence, sensors or actuation. The caller owns
identity resolution and independent verification. This is not a trust boundary:
only trusted host code may supply the verifier; model output is a proposal.
"""
from dataclasses import dataclass
import hashlib
import json
import re
from threading import RLock

MODALITIES = frozenset(("text", "audio", "visual", "structural", "motor", "simulation"))
PREDICATES = {
    "is_a": "é",
    "has_part": "possui",
    "part_of": "faz parte de",
    "causes": "causa",
    "enables": "permite",
    "has_function": "tem como função",
}
MAX_RELATIONS = 256


def _text(value, limit):
    if (not isinstance(value, str) or not value.strip() or len(value) > limit
            or any(ord(c) < 32 for c in value)):
        raise ValueError("Texto conceitual inválido.")
    return value.strip()


def _ref(value):
    if not isinstance(value, str) or not re.fullmatch(r"[A-Za-z0-9_.:-]{1,128}", value):
        raise ValueError("Referência de evidência inválida.")
    return value


@dataclass(frozen=True)
class Observation:
    """Reference only; no raw image, waveform, transcript or private payload."""
    modality: str
    evidence_id: str

    def __post_init__(self):
        if self.modality not in MODALITIES:
            raise ValueError("Modalidade desconhecida.")
        _ref(self.evidence_id)


@dataclass(frozen=True)
class Relation:
    """Canonical concept IDs, not labels inferred from a particular sensor."""
    subject: str
    predicate: str
    object: str
    scope: str
    negative: bool = False

    def __post_init__(self):
        for value in (self.subject, self.object, self.scope):
            if _text(value, 256) != value:
                raise ValueError("Identidade ou escopo não canônico.")
        if self.predicate not in PREDICATES or type(self.negative) is not bool:
            raise ValueError("Relação inválida.")

    @property
    def key(self):
        return (self.subject, self.predicate, self.object, self.scope)

    @property
    def fingerprint(self):
        raw = json.dumps((*self.key, self.negative), ensure_ascii=False,
                         separators=(",", ":")).encode("utf-8")
        return hashlib.sha256(raw).hexdigest()


@dataclass(frozen=True)
class Proposal:
    relation: Relation
    origin: Observation

    def __post_init__(self):
        if not isinstance(self.relation, Relation) or not isinstance(self.origin, Observation):
            raise ValueError("Proposta inválida.")


@dataclass(frozen=True)
class Verification:
    """Receipt from a trusted, independent verifier, not a model's self-rating."""
    fingerprint: str
    evidence: Observation
    outcome: str

    def __post_init__(self):
        if not isinstance(self.fingerprint, str) or not re.fullmatch(r"[0-9a-f]{64}", self.fingerprint):
            raise ValueError("Identidade de relação inválida.")
        if not isinstance(self.evidence, Observation) or self.outcome not in ("SUPPORTED", "REFUTED", "INCONCLUSIVE"):
            raise ValueError("Recibo inválido.")


def relation_vector(relation, vsa):
    """Use existing FHRR, bundling bound role/value pairs rather than a product
    of all pairs. Exact relation and evidence remain the source of truth.
    """
    if not isinstance(relation, Relation):
        raise ValueError("Relação inválida.")
    pairs = zip(("subject", "predicate", "object", "scope", "polarity"),
                (*relation.key, "negative" if relation.negative else "positive"))
    return vsa.bundle([vsa.bind(vsa.generate_vector("P61:role:" + role),
                                vsa.generate_vector("P61:value:" + value))
                       for role, value in pairs])


class AbstractUnderstanding:
    """Transient overlay; use the existing ConceptGraph.details as resolver.

    Resolver returns concept rows with canonical 'id' and optional 'surface'
    (a reviewed Portuguese noun phrase). This initial implementation does not
    resolve aliases, classify speech or images, or verify real-world facts.
    """
    def __init__(self, resolve, verify):
        if not callable(resolve) or not callable(verify):
            raise TypeError("Adaptadores obrigatórios.")
        self._resolve = resolve
        self._verify = verify
        self._accepted = {}
        self._conflicts = set()
        self._lock = RLock()

    def _surface(self, ident):
        rows = self._resolve(ident)
        if not isinstance(rows, list) or len(rows) != 1 or not isinstance(rows[0], dict) or rows[0].get("id") != ident:
            raise ValueError("Conceito não resolvido de forma única.")
        return _text(rows[0].get("surface", ident), 256)

    def learn(self, proposal):
        if not isinstance(proposal, Proposal):
            raise TypeError("Proposta obrigatória.")
        relation = proposal.relation
        self._surface(relation.subject)
        self._surface(relation.object)
        receipt = self._verify(proposal)
        if (not isinstance(receipt, Verification)
                or receipt.fingerprint != relation.fingerprint
                or receipt.evidence.evidence_id == proposal.origin.evidence_id
                or receipt.evidence.modality == "simulation"
                or receipt.outcome != "SUPPORTED"):
            return "NOT_CONSOLIDATED"
        # Independence of evidence and verifier authority are upstream
        # obligations; distinct IDs alone are not proof of independence.
        with self._lock:
            previous = self._accepted.get(relation.key)
            if previous is not None:
                if previous[0].negative != relation.negative:
                    self._conflicts.add(relation.key)
                    return "CONFLICT"
                return "CONFLICT" if relation.key in self._conflicts else "ALREADY_SUPPORTED"
            if len(self._accepted) >= MAX_RELATIONS:
                return "CAPACITY_LIMIT"
            self._accepted[relation.key] = (relation, proposal.origin, receipt)
        return "SUPPORTED_IN_SCOPE"

    def write(self, subject, scope):
        """Restricted relational realization, not general language generation."""
        _text(subject, 256)
        _text(scope, 256)
        with self._lock:
            rows = tuple((k, v) for k, v in self._accepted.items()
                         if k[0] == subject and k[3] == scope)
            if any(k in self._conflicts for k, _ in rows):
                return {"status": "CONFLICT", "text": "", "evidence_ids": [],
                        "inference_calls": 0}
        if not rows:
            return {"status": "UNKNOWN", "text": "", "evidence_ids": [],
                    "inference_calls": 0}
        sentences, evidence = [], []
        for _, (r, origin, receipt) in sorted(rows):
            s, o = self._surface(r.subject), self._surface(r.object)
            verb = ("não " if r.negative else "") + PREDICATES[r.predicate]
            sentence = f"{s} {verb} {o}."
            sentences.append(sentence[0].upper() + sentence[1:])
            evidence.append(receipt.evidence.evidence_id)
        return {"status": "SUPPORTED_IN_SCOPE", "scope": scope,
                "text": " ".join(sentences), "evidence_ids": evidence,
                "inference_calls": 0}
