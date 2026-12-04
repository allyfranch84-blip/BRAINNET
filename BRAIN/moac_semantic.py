"""MOAC.2A: bounded relation candidates from completed conversational output.

Not a parser of unrestricted Portuguese, a truth verifier, or a new database.
Candidate objects use the existing abstract relation contract. Never promote
model output to factual knowledge; no model calls or external I/O.
"""
from dataclasses import dataclass
import re
import unicodedata
from abstract_understanding import Relation, PREDICATES

MAX_TEXT=4096
MAX_CANDIDATES=8
WORD=r"[^\W\d_]{1,32}"
SUBJECT=rf"{WORD}(?: {WORD}){{0,5}}?"
COMPLEMENT=rf"{WORD}(?: {WORD}){{0,31}}"
VERBS={v:k for k,v in PREDICATES.items()}
VERB="|".join(re.escape(v) for v in sorted(VERBS,key=len,reverse=True))
CLAUSE=re.compile(rf"^({SUBJECT}) (?:(não) )?({VERB}) ({COMPLEMENT})$",re.I)
UNRESOLVED=frozenset(("ele","ela","eles","elas","isso","isto","aquilo","este","esta","esse","essa","estes","estas","esses","essas","o mesmo","a mesma"))
MAX_SENTENCE=240
# Deliberately conservative: don't extract quotations, conditionals, hedged
# statements, personal declarations or clauses with apparent instructions.
EXCLUDED=re.compile(r"\b(?:eu|meu|minha|você|seu|sua|se|talvez|pode|poderia|parece|supostamente|segundo|não sei|deve|ignore|senha|cpf|endereço)\b",re.I)

def canonical(s):
    s=" ".join(unicodedata.normalize("NFC",s).casefold().split())
    return re.sub(r"^(?:o|a|os|as|um|uma|uns|umas) ","",s)

@dataclass(frozen=True)
class Candidate:
    relation: Relation
    subject_surface: str
    object_surface: str
    source: str = "MODEL_OUTPUT_UNVERIFIED"
    source_span: str = ""

    def render(self):
        r=self.relation
        sentence=self.subject_surface+" "+("não " if r.negative else "")+PREDICATES[r.predicate]+" "+self.object_surface+"."
        return sentence[0].upper()+sentence[1:]

def extraction_report(text, scope):
    """Extract explicit bounded clauses with their original textual evidence.

    The object may be a descriptive phrase, not a canonical entity resolved
    in ConceptGraph. is_a is a proposed classification, not a certified
    taxonomic edge. Never infer a pronoun's antecedent here.
    """
    if not isinstance(text,str) or not 0<len(text)<=MAX_TEXT:
        return (), {"reason":"TEXT_OUT_OF_BOUNDS","sentences":0,"unsupported":0,"unresolved":0,"filtered":0}
    out=[];seen=set()
    counters={"sentences":0,"unsupported":0,"unresolved":0,"filtered":0}
    for match in re.finditer(r"([^.!?\n]+)([.!?])",text):
        if match.group(2)!=".":continue
        counters["sentences"]+=1
        original=match.group(1).strip()+"."
        if len(original)>MAX_SENTENCE or EXCLUDED.search(original):
            counters["filtered"]+=1
            continue
        clause=" ".join(match.group(1).split())
        m=CLAUSE.fullmatch(clause)
        if not m:
            counters["unsupported"]+=1
            continue
        subject,negative,verb,obj=m.groups()
        sid,oid=canonical(subject),canonical(obj)
        if sid in UNRESOLVED or oid in UNRESOLVED:
            counters["unresolved"]+=1
            continue
        if not sid or not oid or sid==oid:
            counters["unsupported"]+=1
            continue
        r=Relation(sid,VERBS[verb.casefold()],oid,scope,bool(negative))
        if r.fingerprint in seen:continue
        seen.add(r.fingerprint)
        out.append(Candidate(r,subject,obj,source_span=original))
        if len(out)>=MAX_CANDIDATES:break
    return tuple(out), {"reason":"EXTRACTED" if out else "NO_SUPPORTED_CLAUSE",**counters}

def extract_candidates(text, scope):
    return extraction_report(text,scope)[0]
