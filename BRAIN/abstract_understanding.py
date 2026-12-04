"""P61.1A: a bounded, modality-independent relation contract.

No inference, network, persistence, sensors or actuation. The caller owns
identity resolution and independent verification. This is not a trust boundary:
only trusted host code may supply the verifier; model output is a proposal.
"""
from dataclasses import dataclass
import hashlib
import json
import re
import time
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
OPERATOR_ARITY = {'not':1,'possible':1,'and':2,'or':2,'if':2,'cause':2,'before':2}

def semantic_operator(operator, children, *, context):
    """Structural proposal only; no entailment or execution authority.

    if(A,B) means sufficient antecedent A; never infer if(B,A).
    possible(A) does not assert A; cause and before stay distinct.
    """
    if operator not in OPERATOR_ARITY or len(children)!=OPERATOR_ARITY[operator]:
        raise ValueError('OPERATOR_ARITY')
    if not isinstance(context,str) or not context or any(not isinstance(c,dict) for c in children):
        raise ValueError('OPERATOR_CONTEXT')
    return {'operator':operator,'children':list(children),'context':context,
            'verification':'PROPOSAL'}
DAY = 86400
DETAIL_TTL = 7 * DAY
VAGUE_TTL = 30 * DAY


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
class GoalFrame:
    """Shared typed goal proposal; never grants authority by itself.

    The capability owns argument validation and independent postconditions.
    No program, prompt, or executable callback is stored in a frame.
    """
    resource_kind: str
    operation: str
    slots: tuple = ()
    missing: tuple = ()
    postconditions: tuple = ()
    origin: str = "USER_LITERAL"

    def __post_init__(self):
        for value in (self.resource_kind,self.operation,self.origin):
            if not isinstance(value,str) or not re.fullmatch(r"[A-Za-z0-9_.:-]{1,80}",value):
                raise ValueError("GOAL_IDENTITY")
        if not isinstance(self.slots,tuple) or len(self.slots)>12:
            raise ValueError("GOAL_SLOTS")
        names=set()
        for item in self.slots:
            if not isinstance(item,tuple) or len(item)!=2:
                raise ValueError("GOAL_SLOT")
            key,value=item
            if not isinstance(key,str) or not re.fullmatch(r"[a-z_]{1,40}",key) or key in names:
                raise ValueError("GOAL_SLOT_NAME")
            if not isinstance(value,str) or len(value)>200000:
                raise ValueError("GOAL_SLOT_VALUE")
            names.add(key)
        for values in (self.missing,self.postconditions):
            if not isinstance(values,tuple) or len(values)>8 or any(not isinstance(v,str) or not re.fullmatch(r"[a-z_]{1,60}",v) for v in values):
                raise ValueError("GOAL_CONDITIONS")
        if names&set(self.missing):
            raise ValueError("GOAL_MISSING_CONFLICT")

    def arguments(self):
        return dict(self.slots)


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


@dataclass(frozen=True)
class PremiseReceipt:
    """Explicit human declaration in a fictitious lab, NOT factual verification."""
    fingerprint: str
    evidence: Observation

    def __post_init__(self):
        if not isinstance(self.fingerprint, str) or not re.fullmatch(r"[0-9a-f]{64}", self.fingerprint):
            raise ValueError("Identidade de premissa inválida.")
        if not isinstance(self.evidence, Observation) or self.evidence.modality != "text":
            raise ValueError("Confirmação textual obrigatória.")


@dataclass(frozen=True)
class StatementReceipt:
    """User declaration, not an independent verification."""
    fingerprint: str
    evidence: Observation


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
    def __init__(self, resolve, verify, *, clock=time.monotonic):
        if not callable(resolve) or not callable(verify):
            raise TypeError("Adaptadores obrigatórios.")
        self._resolve = resolve
        self._verify = verify
        self._accepted = {}
        self._conflicts = set()
        self._clock = clock
        self._usage = {}
        self._vague = {}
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
        if relation.scope.startswith(('lab:', 'declared:')):
            return 'NOT_CONSOLIDATED'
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
        return self._record(proposal, receipt, "SUPPORTED_IN_SCOPE")

    def assume(self, proposal, confirmation):
        """Accept a stated fictional premise, never a real-world fact."""
        if not isinstance(proposal, Proposal) or not isinstance(confirmation, PremiseReceipt):
            raise TypeError("Proposta e confirmação obrigatórias.")
        relation = proposal.relation
        if (not relation.scope.startswith("lab:")
                or confirmation.fingerprint != relation.fingerprint
                or confirmation.evidence.evidence_id == proposal.origin.evidence_id):
            return "NOT_CONSOLIDATED"
        self._surface(relation.subject)
        self._surface(relation.object)
        return self._record(proposal, confirmation, "ASSUMED_IN_SCOPE")

    def observe_declaration(self, proposal):
        """Acquire directly from the user; neither scope is a verified fact."""
        if not isinstance(proposal, Proposal) or proposal.origin.modality != 'text':
            raise ValueError('Declaração textual obrigatória.')
        r = proposal.relation
        if r.scope.startswith('lab:'):
            receipt = PremiseReceipt(r.fingerprint, proposal.origin)
            status = 'ASSUMED_IN_SCOPE'
        elif r.scope.startswith('declared:'):
            receipt = StatementReceipt(r.fingerprint, proposal.origin)
            status = 'DECLARED_IN_SCOPE'
        else:
            return 'NOT_CONSOLIDATED'
        self._surface(r.subject)
        self._surface(r.object)
        return self._record(proposal, receipt, status)

    def _sweep_locked(self, now):
        # Only declarations and fictional premises. Preserve conflicts and
        # verified facts; never mutate H-MEM, P-DAG or other stores here.
        for key, (last, count) in list(self._usage.items()):
            if key in self._conflicts:
                continue
            ttl = DETAIL_TTL * (1 + min(count, 4))
            if now - last < ttl:
                continue
            coarse = (key[0], key[1], key[3])
            if now - (last + ttl) < VAGUE_TTL:
                self._vague[coarse] = max(self._vague.get(coarse, last + ttl), last + ttl)
            self._accepted.pop(key, None)
            self._usage.pop(key, None)
        for key, since in list(self._vague.items()):
            if now - since >= VAGUE_TTL:
                del self._vague[key]
        while len(self._vague) > MAX_RELATIONS:
            del self._vague[min(self._vague, key=lambda k: (self._vague[k], k))]

    def retention_status(self):
        with self._lock:
            self._sweep_locked(self._clock())
            return {'detailed': len(self._usage), 'vague': len(self._vague),
                    'conflicts': sum(k in self._usage for k in self._conflicts)}

    def has_topic(self, subject, scope):
        with self._lock:
            self._sweep_locked(self._clock())
            return (any(k[0] == subject and k[3] == scope for k in self._accepted)
                    or any(k[0] == subject and k[2] == scope for k in self._vague))

    def retained_identities(self):
        with self._lock:
            self._sweep_locked(self._clock())
            return {x for k in self._accepted for x in (k[0], k[2])} | {k[0] for k in self._vague}

    def _record(self, proposal, receipt, status):
        relation = proposal.relation
        with self._lock:
            now = self._clock()
            self._sweep_locked(now)
            previous = self._accepted.get(relation.key)
            if previous is not None:
                if previous[0].negative != relation.negative:
                    self._conflicts.add(relation.key)
                    return "CONFLICT"
                if relation.key in self._usage and relation.key not in self._conflicts:
                    _, count = self._usage[relation.key]
                    self._usage[relation.key] = (now, min(count + 1, 4))
                return "CONFLICT" if relation.key in self._conflicts else {"ASSUMED_IN_SCOPE":"ALREADY_ASSUMED", "DECLARED_IN_SCOPE":"ALREADY_DECLARED"}.get(status, "ALREADY_SUPPORTED")
            if len(self._accepted) >= MAX_RELATIONS:
                return "CAPACITY_LIMIT"
            self._accepted[relation.key] = (relation, proposal.origin, receipt)
            if isinstance(receipt, (PremiseReceipt, StatementReceipt)):
                self._usage[relation.key] = (now, 0)
        return status

    def write(self, subject, scope, predicate=None):
        """Restricted relational realization, not general language generation."""
        _text(subject, 256)
        _text(scope, 256)
        if predicate is not None and predicate not in PREDICATES:
            raise ValueError('Predicado inválido.')
        with self._lock:
            now = self._clock()
            self._sweep_locked(now)
            vague = any(k[0] == subject and k[2] == scope and (predicate is None or k[1] == predicate) for k in self._vague)
            rows = tuple((k, v) for k, v in self._accepted.items()
                         if k[0] == subject and k[3] == scope and (predicate is None or k[1] == predicate))
            if any(k in self._conflicts for k, _ in rows):
                return {"status": "CONFLICT", "text": "", "evidence_ids": [],
                        "inference_calls": 0}
            for key, _ in rows:
                if key in self._usage:
                    _, count = self._usage[key]
                    self._usage[key] = (now, min(count + 1, 4))
        if not rows:
            return {"status": "VAGUE" if vague else "UNKNOWN", "text": "", "evidence_ids": [],
                    "inference_calls": 0}
        sentences, evidence = [], []
        for _, (r, origin, receipt) in sorted(rows):
            s, o = self._surface(r.subject), self._surface(r.object)
            verb = ("não " if r.negative else "") + PREDICATES[r.predicate]
            sentence = f"{s} {verb} {o}."
            sentences.append(sentence[0].upper() + sentence[1:])
            evidence.append(receipt.evidence.evidence_id)
        return {"status": ("ASSUMED_IN_SCOPE" if scope.startswith("lab:") else "DECLARED_IN_SCOPE" if scope.startswith("declared:") else "SUPPORTED_IN_SCOPE"), "scope": scope,
                "text": " ".join(sentences), "evidence_ids": evidence, "vague": vague,
                "inference_calls": 0}
