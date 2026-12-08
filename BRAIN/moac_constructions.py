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


def persist_construction_examples(index, examples):
    """Explicit acquisition into the existing conceptual index, by scope."""
    from dataclasses import asdict
    import json
    groups=defaultdict(list)
    for example in examples:groups[example.relation.scope].append(asdict(example))
    for scope,rows in groups.items():
        text=json.dumps(rows,ensure_ascii=False)
        index.ingest('experiment',kind='fiction',reference='constructions:'+scope,
            label='Experimental aligned constructions',text=text,proposals=[{
                'kind':'relation','roles':{'subject':'construction_examples','predicate':'represents','object':scope},
                'gloss':'Experimental annotations, not verified facts','start':0,'end':len(text)}])


def load_construction_examples(index):
    """Reconstruct competence from stored evidence, without a corpus file."""
    import json
    result=[]
    for unit in index.query('experiment','construction_examples',role='subject',limit=32):
        rows=json.loads(index.evidence('experiment',unit['unit_id']))
        for row in rows:
            row['relation']=Relation(**row['relation'])
            result.append(AlignedExample(**row))
    return result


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


def teacher_aligned_examples(report, scope, language, evidence_ref):
    """Share evidence-aligned roles with reading/writing frame induction.

    Conditional or negative propositions cannot be generalized by the current
    unconditional frame learner. This returns examples, not verified facts.
    """
    examples=[]
    for row in report.get('proposals',[]):
        if row.get('negative') or row.get('conditions') or row.get('context'):
            continue
        relation=Relation(row['subject'],row['predicate'],row['object'],scope)
        # Number cannot safely be guessed from spelling. Require an explicit
        # alignment annotation before this adapter can learn concordance.
        number=row.get('number')
        if number not in ('singular','plural'):continue
        example=AlignedExample(relation,language,number,row['subject'],row['object'],
            row['evidence'],evidence_ref)
        if frame_of(example) is not None:examples.append(example)
    return examples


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


def interpret_frames(text, language, scope, examples):
    """Invert the learned frames; unknown referents remain local hypotheses.

    No ontology identity is inferred from a surface string. Unsupported
    operators/word order abstain; competing predicates remain candidates.
    """
    if not isinstance(text,str) or not 1<=len(text)<=400:
        return {'status':'ABSTAIN','reason':'TEXT_LIMIT','candidates':[]}
    normalized=' '.join(text.strip().rstrip('.').split())
    if set(normalized.casefold().split())&_NEGATIVE:
        return {'status':'ABSTAIN','reason':'UNSUPPORTED_POLARITY','candidates':[]}
    candidates=[]
    for (ctx,lang,predicate,number,bridge),support in learn_frames(examples).items():
        if ctx!=scope or lang!=language:continue
        needle=' '+bridge+' '
        start=0
        while True:
            at=normalized.casefold().find(needle,start)
            if at<0:break
            start=at+len(needle)
            subject,obj=normalized[:at],normalized[start:]
            if not _NOMINAL.fullmatch(subject) or not _NOMINAL.fullmatch(obj):continue
            candidates.append({'subject_surface':subject,'object_surface':obj,
                'predicate':predicate,'number':number,'scope':scope,'language':language,
                'negative':False,'conditions':[], 'bridge':bridge,
                'identity_status':'UNRESOLVED_REFERENTS','evidence':text,
                'support':[r[2] for r in support]})
    status='INTERPRETED' if len(candidates)==1 else 'AMBIGUOUS' if candidates else 'ABSTAIN'
    return {'status':status,'candidates':candidates,'facts_verified':False,
            'agreement_verified':False}


def realize_interpretation(candidate, examples):
    """Write with the very same learned frame and freshly observed surfaces."""
    key=tuple(candidate[k] for k in ('scope','language','predicate','number','bridge'))
    if key not in learn_frames(examples) or candidate.get('negative') or candidate.get('conditions'):
        return None
    s,o=candidate['subject_surface'],candidate['object_surface']
    if not _NOMINAL.fullmatch(s) or not _NOMINAL.fullmatch(o):return None
    return s+' '+candidate['bridge']+' '+o+'.'


# The live Portuguese realizer only admits finite, gender-invariant
def learn_operator_frames(annotations):
    """Induce literal boundaries around annotated clause spans, not words.

    A frame needs two distinct aligned examples; no language-specific regex.
    Parenthesized controlled language keeps scope explicit in this experiment.
    """
    from abstract_understanding import OPERATOR_ARITY
    groups=defaultdict(set)
    for row in annotations:
        op=row['operator'];parts=row['parts'];text=row['text']
        if op not in OPERATOR_ARITY or len(parts)!=OPERATOR_ARITY[op]:continue
        constants=[];offset=0;valid=True
        for part in parts:
            at=text.find(part,offset)
            if at<0 or not part:valid=False;break
            constants.append(text[offset:at]);offset=at+len(part)
        if not valid:continue
        constants.append(text[offset:])
        key=(row['language'],op,tuple(constants))
        groups[key].add(tuple(parts))
    return [dict(language=lang,operator=op,constants=list(constants))
            for (lang,op,constants),pairs in groups.items() if len(pairs)>=2]


def interpret_composed(text,language,scope,examples,operators,*,depth=0):
    """Bounded inversion of shared learned boundaries and lexical frames."""
    from abstract_understanding import semantic_operator
    if not isinstance(text,str) or len(text)>1200 or depth>6:
        return {'status':'ABSTAIN','candidates':[]}
    def balanced(value):
        count=0
        for ch in value:
            count+=(ch=='(')-(ch==')')
            if count<0:return False
        return count==0
    candidates=[]
    for frame in operators:
        if frame['language']!=language:continue
        constants=frame['constants']
        pattern='^'+('(.*?)'.join(re.escape(c) for c in constants))+'$'
        match=re.fullmatch(pattern,text,flags=re.DOTALL)
        if not match or not all(balanced(p) for p in match.groups()):continue
        children=[]
        for part in match.groups():
            parsed=interpret_composed(part,language,scope,examples,operators,depth=depth+1)
            if parsed['status']!='INTERPRETED':break
            children.append(parsed['candidates'][0])
        else:
            candidates.append(semantic_operator(frame['operator'],children,context=scope))
    if not candidates:
        parsed=interpret_frames(text,language,scope,examples)
        candidates=[{'relation':{k:c[k] for k in ('subject_surface','predicate','object_surface','negative')},
            'context':scope,'verification':'PROPOSAL'} for c in parsed['candidates']]
    return {'status':'INTERPRETED' if len(candidates)==1 else 'AMBIGUOUS' if candidates else 'ABSTAIN',
            'candidates':candidates}


def realize_composed(node,language,operators,leaf_writer):
    if 'relation' in node:return leaf_writer(node['relation'])
    frames=[f for f in operators if f['language']==language and f['operator']==node.get('operator')]
    if len(frames)!=1:return None
    parts=[realize_composed(c,language,operators,leaf_writer) for c in node['children']]
    if any(p is None for p in parts):return None
    constants=frames[0]['constants'];result=constants[0]
    for part,end in zip(parts,constants[1:]):result+=part+end
    return result


# The live Portuguese realizer only admits finite, gender-invariant
# alternatives already compatible with the current predicate contract.
# This is a safety guard, not the source of learned evidence.
# Reuse the acquisition/realization contract for gender-invariant functions.
from moac_semantic import PUBLIC_FUNCTION_VERBS

PT_SAFE={
    ("is_a","singular"):{"é"},("is_a","plural"):{"são"},
    ("has_part","singular"):{"possui","contém"},
    ("has_part","plural"):{"possuem","contêm"},
    ("has_function","singular"):set(PUBLIC_FUNCTION_VERBS[0]),
    ("has_function","plural"):set(PUBLIC_FUNCTION_VERBS[1]),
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
