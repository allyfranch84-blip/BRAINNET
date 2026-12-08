"""MOAC V3.4B: bounded independent GUI benchmark, no fallback.

Character limit applies to the answer body, not diagnostics. Token cap is
identical across routes; actual output lengths and token counts must be
reported separately. No claim of quality equivalence or cold model cache.
"""
import json
import re
from moac_vehicle import Plan,PlanError,parse_plan,realize,_unique_object

DEFAULT_CHARS=800
MIN_CHARS=400
MAX_CHARS=2000
PREDICATES={"is":"is_a","part":"has_part","in":"part_of","allows":"enables",
            "fn":"has_function","cause":"causes","use":"uses","needs":"depends_on",
            "at":"occurs_in","helps":"contributes_to"}
MAX_RELATIONS=8


def limit_command(text):
    m=re.fullmatch(r"/ve[ií]culo\s+teste\s+limite(?:\s+(off|auto|\d{1,5}))?",text.strip(),re.I)
    if not m:return None
    value=(m[1] or "status").lower()
    if value in ("off","status"):return value
    if value=="auto":return DEFAULT_CHARS
    return int(value)


def token_cap(limit):
    if type(limit) is not int or not MIN_CHARS<=limit<=MAX_CHARS:
        raise ValueError("INVALID_BENCHMARK_LIMIT")
    return max(192,min(1024,(limit+1)//2+64))


def schema():
    def obj(props):
        return {"type":"object","properties":props,"required":list(props),"additionalProperties":False}
    def string(n):
        return {"type":"string","minLength":1,"maxLength":n}
    row=obj({"s":string(90),"n":{"type":"string","enum":["s","p"]},
             "p":{"type":"string","enum":list(PREDICATES)},"o":string(160)})
    return obj({"r":{"type":"array","items":row,"minItems":2,"maxItems":MAX_RELATIONS}})


def plan_prompt(question,limit):
    return ("Responda somente JSON compacto, sem título ou cabeçalhos. "
            "A chave r contém de 2 a 8 relações conceituais distintas em ordem de explicação. "
            "Cada relação tem s=sujeito com artigo, n=s singular ou p plural, "
            "p=predicado, o=complemento. Predicados: is=é, part=possui, in=faz parte de, "
            "allows=permite, fn=tem como função, cause=causa, use=utiliza, "
            "needs=depende de, at=ocorre em, helps=contribui para. "
            "fn exige infinitivo. Use complementos curtos, sem frases completas ou Markdown. "
            "Cubra o mecanismo e as condições essenciais, sem inventar fatos. "
            f"O texto realizado em português deve ter aproximadamente {int(limit*.9)} a {limit} caracteres. "
            "Não repita ideias só para atingir tamanho. Pergunta: "+json.dumps(question,ensure_ascii=False))


def direct_prompt(question,limit):
    return ("Responda em português claro, em prosa, sem títulos, fontes, listas ou blocos de código. "
            f"Objetivo: entre {int(limit*.8)} e {limit} caracteres no corpo, nunca ultrapasse {limit}. "
            "Explique mecanismo e condições essenciais, não invente fatos, não repita ideias. "
            "Se não souber, diga. Pergunta: "+json.dumps(question,ensure_ascii=False))


def rows_plan(rows,*,partial=False):
    if not isinstance(rows,list) or not (1 if partial else 2)<=len(rows)<=MAX_RELATIONS:
        raise PlanError("BENCHMARK_RELATION_COUNT")
    sections=[]
    for i,q in enumerate(rows):
        if not isinstance(q,dict) or set(q)!={"s","n","p","o"}:
            raise PlanError("BENCHMARK_RELATION_FIELDS")
        if not isinstance(q["n"],str) or not isinstance(q["p"],str) or q["n"] not in ("s","p") or q["p"] not in PREDICATES:
            raise PlanError("BENCHMARK_RELATION_ENUM")
        if i%6==0:
            sections.append({"heading":"Mecanismo" if i==0 else "Detalhes","claims":[]})
        sections[-1]["claims"].append({"subject":q["s"],"number":"singular" if q["n"]=="s" else "plural",
             "predicate":PREDICATES[q["p"]],"object":q["o"],"connector":"none"})
    return parse_plan(json.dumps({"title":"Explicação","sections":sections},ensure_ascii=False))


def parse_compact(raw):
    try:data=json.loads(raw,object_pairs_hook=_unique_object)
    except (ValueError,TypeError) as exc:raise PlanError("BENCHMARK_INVALID_JSON") from exc
    if not isinstance(data,dict) or set(data)!={"r"}:
        raise PlanError("BENCHMARK_PLAN_FIELDS")
    return rows_plan(data["r"])


def recover_compact(raw):
    """Retain independently validated propositions; never invent replacements."""
    data=json.loads(raw,object_pairs_hook=_unique_object)
    if not isinstance(data,dict) or set(data)!={'r'} or not isinstance(data['r'],list) or len(data['r'])>MAX_RELATIONS:
        raise PlanError('BENCHMARK_PLAN_FIELDS')
    valid=[]; rejected=[]; repairs=[]
    for index,row in enumerate(data['r']):
        candidate=dict(row) if isinstance(row,dict) else row
        if isinstance(candidate,dict) and candidate.get('p')=='fn' and isinstance(candidate.get('o'),str):
            # Only strip the explicit grammatical wrapper; no verb conjugation.
            match=re.fullmatch(r'tem como função (.+)',candidate['o'],re.I)
            if match:
                candidate['o']=match[1]
                repairs.append(index)
        try:
            rows_plan([candidate],partial=True)
            rows_plan(valid+[candidate],partial=True)
            valid.append(candidate)
        except (ValueError,TypeError) as exc:
            rejected.append({'index':index,'code':getattr(exc,'code',type(exc).__name__)})
    if not valid:raise PlanError('NO_VALID_RELATIONS')
    return rows_plan(valid,partial=True),{'total':len(data['r']),'retained':len(valid),
        'rejected':rejected,'repairs':repairs,'incomplete':bool(rejected)}


def fit_plan(plan,limit,check=lambda:None):
    """Keep complete body-only relations, using existing realization spans.

    Body-only realization does not coordinate adjacent claims: each span end
    is the exact length of the corresponding prefix. Final realization and
    verification remain the responsibility of the consumer.
    """
    check()
    _,spans=realize(plan,check,body_only=True)
    ends={(span["section"],span["claim"]):span["end"] for span in spans}
    sections=[]
    for section,(heading,claims) in enumerate(plan.sections):
        kept=[]
        for index,claim in enumerate(claims):
            check()
            if ends[(section,index)]>limit:
                if kept:sections.append((heading,tuple(kept)))
                if not sections:raise PlanError("BENCHMARK_FIRST_RELATION_TOO_LONG")
                return Plan(plan.title,tuple(sections)),True
            kept.append(claim)
        sections.append((heading,tuple(kept)))
    check()
    return plan,False


def fit_text(text,limit):
    """Bound direct output body; explicitly flag any lost text."""
    text=text.strip()
    if len(text)<=limit:return text,False
    prefix=text[:limit]
    # Prefer a complete sentence, otherwise a complete word. No silent cut.
    matches=list(re.finditer(r"[.!?](?=\s|$)",prefix))
    if matches:
        return prefix[:matches[-1].end()].rstrip(),True
    cut=prefix.rfind(" ")
    return (prefix[:cut] if cut>0 else prefix).rstrip(),True


class CompactPreview:
    """Decode only complete JSON rows, before the professor finishes."""
    def __init__(self,limit):
        self.limit=limit
        self.raw=""
        self.text=""
        self.sections=0 # completed relation count, exposed separately
        self._realized_prefix_rows=0
        self.disabled=False
        self.decoder=json.JSONDecoder(object_pairs_hook=_unique_object)

    def feed(self,fragment,check=lambda:None):
        if self.disabled:return ""
        if not isinstance(fragment,str) or len(self.raw)+len(fragment)>30000:
            self.disabled=True
            return ""
        self.raw+=fragment
        if not any(c in fragment for c in "},]"):return ""
        m=re.match(r'\s*\{\s*"r"\s*:\s*\[',self.raw)
        if not m:return ""
        i=m.end();rows=[]
        while len(rows)<MAX_RELATIONS:
            try:
                while i<len(self.raw) and self.raw[i].isspace():i+=1
                row,end=self.decoder.raw_decode(self.raw,i)
                while end<len(self.raw) and self.raw[end].isspace():end+=1
                if end>=len(self.raw) or self.raw[end] not in ",]":break
                rows.append(row)
                i=end+1
                if self.raw[end]=="]":break
            except (ValueError,TypeError):break
        if not rows:return ""
        check()
        # The append-only JSON prefix cannot change a complete delimited row.
        # Do not fit and realize the same admitted prefix again when a later
        # row is incomplete. Preserve the deadline check and final parser.
        if len(rows)<=self._realized_prefix_rows:
            return ""
        try:
            plan,_=fit_plan(rows_plan(rows,partial=True),self.limit,check)
            text,_=realize(plan,check,body_only=True)
        except (ValueError,TypeError):return ""
        count=sum(len(cs) for _,cs in plan.sections)
        if not text.startswith(self.text):
            self.disabled=True
            return ""
        delta=text[len(self.text):]
        self.text=text
        self.sections=count
        self._realized_prefix_rows=len(rows)
        return delta


def receipt(limit,body,*,truncated=False,valid=True):
    chars=len(body)
    return {"limit":limit,"chars":chars,"token_cap":token_cap(limit),
            "fill":chars/limit,"truncated":bool(truncated),
            "size_eligible":bool(valid and not truncated and int(limit*.8)<=chars<=limit),
            "quality_verified":False}
