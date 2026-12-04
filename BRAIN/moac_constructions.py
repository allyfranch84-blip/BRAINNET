"""MOAC.V3.4A: induce reusable surface constructions from aligned evidence.

A relation ID is not a word. Language and grammatical number are explicit;
a frame is a candidate, not a proof of grammar or factual truth. No model,
network, private corpus scan or new database. Callers own scope and alignment.
"""
from dataclasses import dataclass
from collections import defaultdict
from itertools import islice,chain
import re
from abstract_understanding import Relation

_NOMINAL=re.compile(r"[^\W\d_]+(?:[ -][^\W\d_]+){0,14}",re.UNICODE)
_MIDDLE=re.compile(r"[^\W\d_]+(?: [^\W\d_]+){0,4}",re.UNICODE)
_NEGATIVE={"não","not","never","nunca","sem","without","no"}


@dataclass(frozen=True)
class AlignedExample:
    relation: Relation
    language: str
    number: str
    subject_surface: str
    object_surface: str
    sentence: str
    evidence_ref: str


def frame_of(example):
    """Exact complete S + bridge + O alignment; reject ambiguous boundaries."""
    if not isinstance(example,AlignedExample):
        return None
    r=example.relation
    if r.negative or example.number not in ("singular","plural"):
        return None
    if not re.fullmatch(r"[a-z]{2,8}(?:-[A-Z]{2})?",example.language):
        return None
    s,o=example.subject_surface,example.object_surface
    if not all(isinstance(x,str) and len(x)<=160 and _NOMINAL.fullmatch(x) for x in (s,o)):
        return None
    if not isinstance(example.sentence,str) or len(example.sentence)>400 or not example.evidence_ref:
        return None
    match=re.fullmatch(re.escape(s)+r" (.+) "+re.escape(o)+r"\.",example.sentence,re.I)
    if not match:
        return None
    bridge=match[1].casefold()
    if not _MIDDLE.fullmatch(bridge) or set(bridge.split())&_NEGATIVE:
        return None
    return bridge


def learn_frames(examples):
    """Group candidate constructions by scope/language/predicate/number.

    Duplicate examples cannot inflate support. No source text copied into
    the learned bridge beyond the short connecting construction.
    """
    groups=defaultdict(dict)
    for e in islice(examples,128):
        middle=frame_of(e)
        if middle is None:
            continue
        r=e.relation
        key=(r.scope,e.language,r.predicate,e.number,middle)
        groups[key].setdefault((r.subject,r.object),e.evidence_ref)
    return {key:tuple((s,o,ref) for (s,o),ref in sorted(rows.items()))
            for key,rows in groups.items()
            if len({s for s,o in rows})>=2 and len({o for s,o in rows})>=2}


def choose_frame(frames,relation,language,number,*,allowed=None):
    """Require support from two independent concept pairs, excluding target."""
    options=[]
    for (scope,lang,predicate,num,bridge),rows in frames.items():
        if (scope,lang,predicate,num)!=(relation.scope,language,relation.predicate,number):
            continue
        if allowed is not None and bridge not in allowed:
            continue
        heldout=[(s,o,ref) for s,o,ref in rows if s!=relation.subject and o!=relation.object]
        if len({s for s,o,ref in heldout})<2 or len({o for s,o,ref in heldout})<2:
            continue
        options.append((len(heldout),bridge,tuple(ref for s,o,ref in heldout)))
    if not options:
        return None
    support,bridge,evidence=sorted(options,key=lambda x:(-x[0],x[1]))[0]
    return {"bridge":bridge,"support":support,"evidence":evidence}


def realize_relation(relation,language,number,examples):
    """Experimental language transfer with an evidence-aligned role lexicon.

    Unknown or conflicting surface forms cause abstention. The supplied
    semantic relation is a proposal; this does not infer or certify facts.
    """
    if relation.negative:
        return None
    examples=list(islice(examples,128))
    frames=learn_frames(examples)
    frame=choose_frame(frames,relation,language,number)
    if frame is None:
        return None
    subjects=set()
    objects=set()
    for e in examples:
        if frame_of(e) is None or e.language!=language or e.relation.scope!=relation.scope:
            continue
        if e.relation.subject==relation.subject and e.number==number:
            subjects.add(e.subject_surface)
        if e.relation.object==relation.object:
            objects.add(e.object_surface)
    if len(subjects)!=1 or len(objects)!=1:
        return None
    s,o=next(iter(subjects)),next(iter(objects))
    return {"text":s+" "+frame["bridge"]+" "+o+".","frame":frame,
            "language":language,"grammar_verified":False,"facts_verified":False}


# The live Portuguese realizer only admits finite, gender-invariant
# alternatives already compatible with the current predicate contract.
# This is a safety guard, not the source of learned evidence.
PT_SAFE={
    ("is_a","singular"):{"é"},("is_a","plural"):{"são"},
    ("has_part","singular"):{"possui","contém"},
    ("has_part","plural"):{"possuem","contêm"},
    ("has_function","singular"):{"tem como função"},
    ("has_function","plural"):{"têm como função"},
}


def learn_portuguese_plan(plan,refs,scope,*,training_refs=()):
    """Derive constructions from actual source-aligned claims, no new model."""
    from moac_semantic import source_plain,canonical
    if not isinstance(scope,str) or not scope:
        return {},{}
    examples=[]
    for r in islice(chain(refs,training_refs),128):
        try:
            rel=Relation(r["subject"],r["predicate"],r["object"],scope)
            e=AlignedExample(rel,"pt",r["number"],r["subject_surface"],
                r["object_surface"],source_plain(r["span"]),r["url"])
            if frame_of(e) is not None:
                examples.append(e)
        except (KeyError,TypeError,ValueError):
            continue
    frames=learn_frames(examples)
    selected={}
    used=[]
    for i,(_,claims) in enumerate(plan.sections):
        for j,c in enumerate(claims):
            allowed=PT_SAFE.get((c.predicate,c.number))
            if not allowed:
                continue
            identities={r["subject"] for r in refs if
                        r.get("subject_surface")==c.subject and
                        r.get("predicate")==c.predicate and
                        r.get("object_surface")==c.object}
            # Do not count a plural/alias of the target itself as independent
            # support. Keep canonical source identity rather than surface.
            if len(identities)!=1:
                continue
            try:
                rel=Relation(next(iter(identities)),c.predicate,canonical(c.object),scope)
            except ValueError:
                continue
            frame=choose_frame(frames,rel,"pt",c.number,allowed=allowed)
            if frame is not None:
                selected[(i,j)]=frame["bridge"]
                used.append({"section":i,"claim":j,**frame})
    return selected,{"aligned_examples":len(examples),"candidate_frames":len(frames),
                     "reused_claims":len(selected),"language":"pt",
                     "used":used,"grammar_verified":False}
