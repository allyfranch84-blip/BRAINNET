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
PHRASE=rf"{WORD}(?: {WORD}){{0,5}}"
VERBS={v:k for k,v in PREDICATES.items()}
VERB="|".join(re.escape(v) for v in sorted(VERBS,key=len,reverse=True))
CLAUSE=re.compile(rf"^({PHRASE}) (?:(não) )?({VERB}) ({PHRASE})$",re.I)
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

    def render(self):
        r=self.relation
        sentence=self.subject_surface+" "+("não " if r.negative else "")+PREDICATES[r.predicate]+" "+self.object_surface+"."
        return sentence[0].upper()+sentence[1:]

def extract_candidates(text, scope):
    if not isinstance(text,str) or not 0<len(text)<=MAX_TEXT:
        return ()
    out=[];seen=set()
    # Full sentence only; split on sentence punctuation or newline. Fragments
    # lacking terminal punctuation are not admitted.
    for match in re.finditer(r"(?:^|(?<=[.!?\n]))\s*([^.!?\n]{1,240})\.",text):
        clause=" ".join(match.group(1).split())
        if EXCLUDED.search(clause):
            continue
        m=CLAUSE.fullmatch(clause)
        if not m:continue
        subject,negative,verb,obj=m.groups()
        sid,oid=canonical(subject),canonical(obj)
        if not sid or not oid or sid==oid:continue
        r=Relation(sid,VERBS[verb.casefold()],oid,scope,bool(negative))
        if r.fingerprint in seen:continue
        seen.add(r.fingerprint)
        out.append(Candidate(r,subject,obj))
        if len(out)>=MAX_CANDIDATES:break
    return tuple(out)
