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
    source_url: str = ""
    source_title: str = ""
    source_alias: str = ""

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


# The public-source adapter deliberately uses the existing Relation/Candidate
# contract. Source title anchors the subject but does not prove the claim.
PUBLIC_URL=re.compile(r"https://pt\.wikipedia\.org/\?(?:oldid|curid)=[1-9][0-9]{0,19}")
SOURCE_ORIGIN="PUBLIC_SOURCE_UNVERIFIED"

def source_plain(span):
    """Remove balanced parenthetical material for parsing, not evidence."""
    plain=span
    for _ in range(8):
        new=re.sub(r"\([^()]*\)"," ",plain)
        if new==plain:break
        plain=new
    return " ".join(plain.split()) if "(" not in plain and ")" not in plain else ""

def source_forms(title,alias=""):
    forms={canonical(x) for x in (title,alias) if x}
    forms.update(x+"s" for x in tuple(forms) if x[-1:] in "aeiouáéíóú")
    return forms

def source_subject_matches(subject,forms):
    # An explicit "X ou Y" heading is acceptable only if both forms were
    # already grounded in the article identity or redirect.
    return all(canonical(x) in forms for x in re.split(r"\s+ou\s+",subject,flags=re.I))

def source_candidates(rows, scope):
    """Bounded, attributable extraction from retrieved article records only.

    Source relevance is provisional. No search, model, source voting or
    factual promotion. Extract an explicit definition or component list of
    the article's subject; never assign a different subject by proximity.
    """
    if not isinstance(rows,list) or not rows:
        return (), {"reason":"SOURCE_RECEIPT_MISSING","sentences":0,"unsupported":0,"unresolved":0,"filtered":0}
    out=[];seen=set()
    counters={"sentences":0,"unsupported":0,"unresolved":0,"filtered":0}
    def append(subject,predicate,obj,span,title,url,alias=""):
        sid,oid=canonical(subject),canonical(obj)
        if not sid or not oid or sid==oid or len(oid)>256 or any(ord(c)<32 for c in oid):return
        relation=Relation(sid,predicate,oid,scope)
        key=(relation.fingerprint,url)
        if key in seen or len(out)>=MAX_CANDIDATES:return
        seen.add(key)
        out.append(Candidate(relation,subject,obj,SOURCE_ORIGIN,span,url,title,alias))
    for row in rows[:1]:
        if not isinstance(row,dict):continue
        title,body,url=(row.get(key) for key in ("title","extract","url"))
        if (not isinstance(title,str) or not 1<=len(title)<=100
                or not re.fullmatch(PHRASE_TITLE,title)
                or not isinstance(body,str) or not 1<=len(body)<=2400
                or not isinstance(url,str) or not PUBLIC_URL.fullmatch(url)):
            counters["filtered"]+=1
            continue
        sid=canonical(title)
        alias=row.get("resolved_from","") if row.get("identity_resolution")=="MEDIAWIKI_REDIRECT" else ""
        if not isinstance(alias,str) or not re.fullmatch(PHRASE_TITLE,alias):alias=""
        alias=canonical(alias) if alias else ""
        forms=source_forms(title,alias)
        # A truncated final parenthesis must not invalidate complete earlier
        # sentences. Reject unmatched closing delimiters in each span.
        # For original evidence use sentence boundaries outside parentheses.
        spans=[];start=0;depth=0
        for i,ch in enumerate(body):
            if ch=="(":depth+=1
            elif ch==")":depth=max(0,depth-1)
            elif ch in ".!?" and depth==0:
                if ch==".":spans.append(body[start:i+1].strip())
                start=i+1
        for span in spans[:16]:
            counters["sentences"]+=1
            if len(span)>600:
                counters["filtered"]+=1;continue
            plain=source_plain(span).rstrip(".").strip()
            if not plain or EXCLUDED.search(plain):
                counters["filtered"]+=1;continue
            # Exact article-subject match; optional introductory article.
            defn=re.fullmatch(rf"({SUBJECT}) (?:é|são) (.+)",plain,re.I)
            if defn and source_subject_matches(defn.group(1),forms):
                obj=defn.group(2)
                # Do not turn subordinate clauses or qualifications into
                # independent assertions. Store the complete description.
                if len(obj)<=256 and len(obj.split())<=40 and ":" not in obj and ";" not in obj:
                    append(sid,"is_a",obj,span,title,url,alias)
                    continue
            parts=re.fullmatch(rf"(?:[^,:]{{1,100}}, )?({SUBJECT}) (?:é composta por|é composto por|consiste em|possui|contém) (?:[^:;]{{1,100}}): (.+)",plain,re.I)
            if parts and source_subject_matches(parts.group(1),forms):
                names=[x.strip() for x in re.split(r",\s*| e ",parts.group(2))]
                if 2<=len(names)<=8 and all(re.fullmatch(r"[^\W\d_]+(?:[- ][^\W\d_]+)*",n) and len(n)<=100 for n in names):
                    for name in names:append(sid,"has_part",name,span,title,url,alias)
                    continue
            # A neutral, explicit containment construction can be
            # aligned to the same conceptual predicate as possui/possuem.
            contains=re.fullmatch(rf"({SUBJECT}) (?:contém|contêm|possuem) ({COMPLEMENT})",plain,re.I)
            if contains and source_subject_matches(contains.group(1),forms):
                append(sid,"has_part",contains.group(2),span,title,url,alias)
                continue
            # Existing explicit-clause extractor remains reusable.
            rows2,_=extraction_report(plain+".",scope)
            supported=[c for c in rows2 if c.relation.subject in forms]
            if supported:
                for c in supported:
                    if c.relation.negative:
                        continue # negative source adapter not yet normalized
                    append(sid,c.relation.predicate,c.object_surface,span,title,url,alias)
            else:counters["unsupported"]+=1
            if len(out)>=MAX_CANDIDATES:break
    return tuple(out), {"reason":"SOURCE_EXTRACTED" if out else "SOURCE_NO_SUPPORTED_CLAUSE",**counters}

PHRASE_TITLE=rf"{WORD}(?: {WORD}){{0,5}}"


def moac_status_intent(text):
    """Local identity/status only; never interpret a model's guess as telemetry."""
    if not isinstance(text,str) or len(text)>160:return False
    q=unicodedata.normalize("NFD",text.casefold())
    q=" ".join("".join(c for c in q if not unicodedata.combining(c)).strip().rstrip("?.!").split())
    if q in ("/moac","/moac status","moac","o que e moac","o que e o moac",
             "o que significa moac","o que significa o moac","qual o significado do moac"):
        return True
    if not re.fullmatch(r"[a-z ]+",q):return False
    words=q.split()
    allowed={"qual","e","o","a","do","da","de","moac","estado","status","situacao",
             "mostre","exiba","informe","me","como","esta","atual","agora"}
    return "moac" in words and set(words)<=allowed and (
        bool(set(words)&{"estado","status","situacao"}) or {"como","esta"}<=set(words))
