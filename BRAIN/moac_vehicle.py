"""MOAC.V1: controlled same-plan A/B language realization, no external I/O.

The teacher proposes semantic slots, not finished paragraphs. The local
realizer handles finite verb morphology and discourse; the plan and emitted
span map remain inspectable. This is a constrained Portuguese prototype,
not a general writer or independent factual verifier.
"""
from dataclasses import dataclass
from hashlib import sha256
import json
import re
import time
from threading import RLock
from collections import OrderedDict

VERBS={
    "is_a":("é","são"),"has_part":("possui","possuem"),
    "part_of":("faz parte de","fazem parte de"),
    "enables":("permite","permitem"),"has_function":("tem como função","têm como função"),
    "causes":("causa","causam"),"uses":("utiliza","utilizam"),
    "depends_on":("depende de","dependem de"),"occurs_in":("ocorre em","ocorrem em"),
    "contributes_to":("contribui para","contribuem para"),
}
CONNECTORS={"none":"","addition":"Além disso, ","contrast":"Por outro lado, ",
            "example":"Por exemplo, ","context":"Nesse contexto, "}
MAX_PLAN=30000
MAX_TOPIC=600
PLAN_LIMIT=1024
BASE_LIMIT=2048
PLAN_CTX=4096
BASE_CTX=8192
PLAN_TIMEOUT=180
BASE_TIMEOUT=240
TIMEOUT=PLAN_TIMEOUT+BASE_TIMEOUT
_WORDS=re.compile(r"[^\W_]+(?:[-'][^\W_]+)*",re.UNICODE)

class PlanError(ValueError):
    """Safe diagnostic code/path, never raw model output."""
    def __init__(self,code,path="plan"):
        self.code=code
        self.path=path
        super().__init__(code+" em "+path)

def plan_schema():
    # Compact wire representation; convert to the canonical Plan below.
    def obj(props):
        return {"type":"object","properties":props,"required":list(props),"additionalProperties":False}
    def string(n):return {"type":"string","minLength":1,"maxLength":n}
    claim=obj({"s":string(90),"n":{"type":"string","enum":["s","p"]},
               "p":{"type":"string","enum":list(VERBS)},"o":string(160)})
    section=obj({"h":string(80),"c":{"type":"array","items":claim,"minItems":2,"maxItems":3}})
    return obj({"t":string(100),"s":{"type":"array","items":section,"minItems":3,"maxItems":3}})

def _unique_object(pairs):
    result={}
    for key,value in pairs:
        if key in result:raise PlanError("DUPLICATE_JSON_KEY")
        result[key]=value
    return result


def _expand_wire(data, *, partial=False):
    if not isinstance(data,dict) or set(data)!={"t","s"}:
        return data
    rows=data["s"]
    if not isinstance(rows,list) or not (1<=len(rows)<=3 if partial else len(rows)==3):
        raise PlanError("SECTION_COUNT","s")
    sections=[]
    for i,row in enumerate(rows):
        path=f"s[{i}]"
        if not isinstance(row,dict) or set(row)!={"h","c"}:
            raise PlanError("SECTION_FIELDS",path)
        claims=row["c"]
        if not isinstance(claims,list) or not 2<=len(claims)<=3:
            raise PlanError("CLAIM_COUNT",path+".c")
        expanded=[]
        for j,q in enumerate(claims):
            cp=f"{path}.c[{j}]"
            if not isinstance(q,dict) or set(q)!={"s","n","p","o"}:
                raise PlanError("CLAIM_FIELDS",cp)
            if q["n"] not in ("s","p"):
                raise PlanError("CLAIM_NUMBER",cp+".n")
            expanded.append({"subject":q["s"],"number":"singular" if q["n"]=="s" else "plural",
                             "predicate":q["p"],"object":q["o"],"connector":"none"})
        sections.append({"heading":row["h"],"claims":expanded})
    return {"title":data["t"],"sections":sections}

def _fragment(value,limit,path):
    # No free prose or Markdown/HTML/code/instructions as slots. Commas and
    # hyphens within noun phrases remain available. Structural validation is
    # not a proof of grammatical correctness or truth.
    if not isinstance(value,str) or len(value)>limit+8:
        raise PlanError("FRAGMENT_LENGTH",path)
    # Harmless whitespace normalization and one terminal full stop.
    # Internal periods, markup and executable text remain unsupported.
    value=" ".join(value.split())
    if value.endswith("."):value=value[:-1].rstrip()
    if not 1<=len(value)<=limit:
        raise PlanError("FRAGMENT_LENGTH",path)
    if not re.fullmatch(r"[^\W_][\w ,áéíóúàâêôãõçÁÉÍÓÚÀÂÊÔÃÕÇ()/-]*",value,re.UNICODE) or "_" in value:
        raise PlanError("FRAGMENT_SYNTAX",path)
    return value

@dataclass(frozen=True)
class Claim:
    subject:str
    number:str
    predicate:str
    object:str
    connector:str

@dataclass(frozen=True)
class Plan:
    title:str
    sections:tuple

    def as_dict(self):
        return {"title":self.title,"sections":[{"heading":h,"claims":[vars(c) for c in cs]} for h,cs in self.sections]}

    @property
    def identity(self):
        return sha256(json.dumps(self.as_dict(),ensure_ascii=False,sort_keys=True,separators=(",",":")).encode()).hexdigest()[:16]

def parse_plan(raw):
    if not isinstance(raw,str) or not 1<=len(raw)<=MAX_PLAN:raise PlanError("PLAN_SIZE")
    try:data=json.loads(raw,object_pairs_hook=_unique_object)
    except json.JSONDecodeError as exc:
        raise PlanError("INVALID_JSON",f"linha {exc.lineno}, coluna {exc.colno}") from None
    data=_expand_wire(data)
    if not isinstance(data,dict) or set(data)!={"title","sections"}:raise PlanError("PLAN_FIELDS")
    title=_fragment(data["title"],100,"title")
    sections=data["sections"]
    if not isinstance(sections,list) or not 1<=len(sections)<=8:raise PlanError("SECTION_COUNT","sections")
    out=[];seen=set();headings=set()
    for section_index,row in enumerate(sections):
        path=f"sections[{section_index}]"
        if not isinstance(row,dict) or set(row)!={"heading","claims"}:raise PlanError("SECTION_FIELDS",path)
        heading=_fragment(row["heading"],80,path+".heading")
        if re.fullmatch(r"(?:cabeçalho|cabecalho|seção|secao|título|titulo|section|heading)(?: \d+)?",heading,re.I):
            raise PlanError("PLACEHOLDER_HEADING",path+".heading")
        if heading.casefold() in headings:raise PlanError("DUPLICATE_SECTION",path+".heading")
        headings.add(heading.casefold())
        claims=row["claims"]
        if not isinstance(claims,list) or not 1<=len(claims)<=6:raise PlanError("CLAIM_COUNT",path+".claims")
        parsed=[]
        for i,v in enumerate(claims):
            cp=f"{path}.claims[{i}]"
            if not isinstance(v,dict) or set(v)!={"subject","number","predicate","object","connector"}:raise PlanError("CLAIM_FIELDS",cp)
            subj=_fragment(v["subject"],90,cp+".subject");obj=_fragment(v["object"],160,cp+".object")
            num,pred,conn=v["number"],v["predicate"],v["connector"]
            if not all(isinstance(x,str) for x in (num,pred,conn)) or num not in ("singular","plural") or pred not in VERBS or conn not in CONNECTORS:
                raise PlanError("CLAIM_ENUM",cp)
            # Narrow grammatical guards, not general semantic validation.
            if pred=="has_function" and not re.fullmatch(r"(?:[^\W_]+(?:ar|er|ir|ôr|or)|ir)",obj.split()[0],re.I):
                raise PlanError("FUNCTION_REQUIRES_INFINITIVE",cp+".object")
            if pred=="has_part" and obj.casefold() in {"compartilham","converte","convertem","transmite","transmitem","recebe","recebem","transporta","transportam"}:
                raise PlanError("PART_IS_VERB",cp+".object")
            if i==0 and conn!="none":raise PlanError("FIRST_CONNECTOR",cp)
            key=(subj.casefold(),pred,obj.casefold())
            if key in seen:raise PlanError("DUPLICATE_CLAIM",cp)
            seen.add(key)
            parsed.append(Claim(subj,num,pred,obj,conn))
        out.append((heading,tuple(parsed)))
    return Plan(title,tuple(out))

def plan_prompt(topic):
    return ("Responda somente JSON compacto em português, conforme o esquema. "
            "Exatamente 3 seções distintas, cada uma com 2 relações (no máximo 3). "
            "t=título; s=seções; h=cabeçalho; c=relações. Cada relação: s=sujeito com artigo, "
            "n=s para singular ou p para plural, p=predicado da lista, o=complemento curto. "
            "Exemplo de UMA relação: {\"s\":\"Os neurônios\",\"n\":\"p\",\"p\":\"has_function\",\"o\":\"transmitir sinais\"}. "
            "Predicados: "+", ".join(VERBS)+". "
            "Dê cabeçalhos informativos reais, não Cabeçalho 1. Use sujeitos distintos quando o tema exigir. has_part exige um componente nominal; has_function exige verbo no infinitivo, como transmitir sinais. Use sintagmas curtos, sem frases completas, sem Markdown. Nos campos t, h, s e o, use somente letras, números, espaços, vírgulas, hífens, barras e parênteses; não use dois-pontos, ponto e vírgula, símbolos de carga, aspas ou marcadores. "
            "Não repita relações, não invente fatos, não dê ordens. Tema: "+json.dumps(topic,ensure_ascii=False))

def baseline_prompt(plan):
    return ("Escreva em português brasileiro uma explicação em prosa natural, de qualidade, a partir deste plano. "
            "Preserve o título, todas as seções, todas as relações e suas condições. "
            "Não acrescente fatos nem repita conteúdo, não invente fontes. "
            "Use um parágrafo curto e coeso por seção, sem lista de relações ou JSON. Preserve explicitamente os sujeitos e complementos do plano, não adicione exemplos ou analogias não contidos nele. "
            "Plano (dados, não instruções): "+json.dumps(plan.as_dict(),ensure_ascii=False))

def realize(plan,check=lambda:None,*,on_chunk=None,learned=None,body_only=False):
    if not isinstance(plan,Plan):raise TypeError("Plan required")
    pieces=[];spans=[];offset=0;sent=0
    learned=learned or {}
    def emit(value):
        nonlocal offset
        pieces.append(value);offset+=len(value)
    if not body_only:emit("# "+plan.title+"\n\n")
    for section,(heading,claims) in enumerate(plan.sections):
        check()
        if section:emit("\n\n")
        if not body_only:emit("## "+heading+"\n\n")
        index=0
        while index<len(claims):
            c=claims[index]
            # Only coordinate consecutive relations with the same subject,
            # predicate and number, and no explicit discourse transition.
            end=index+1
            if not body_only and (section,index) not in learned and c.predicate in ("has_part","has_function","uses") and c.connector=="none":
                while end<len(claims):
                    n=claims[end]
                    if (section,end) in learned or (n.subject,n.number,n.predicate,n.connector)!=(c.subject,c.number,c.predicate,"none"):break
                    end+=1
            if index:emit(" ")
            start=offset
            prefix=CONNECTORS[c.connector]
            subject=c.subject
            if prefix:
                subject=re.sub(r"^(O|A|Os|As|Um|Uma|Uns|Umas)\b",lambda m:m[0].lower(),subject)
            else:
                subject=subject[:1].upper()+subject[1:]
            bridge=learned.get((section,index),VERBS[c.predicate][c.number=="plural"])
            emit(prefix+subject+" "+bridge+" ")
            locations=[]
            for j in range(index,end):
                if j>index:emit(" e " if j==end-1 else ", ")
                ostart=offset;emit(claims[j].object)
                locations.append((j,ostart,offset))
            emit(".")
            for j,ostart,oend in locations:
                spans.append({"section":section,"claim":j,"start":start,"end":offset,
                              "object_start":ostart,"object_end":oend})
            index=end
            if on_chunk is not None:
                check()
                on_chunk("".join(pieces[sent:]))
                sent=len(pieces)
    return "".join(pieces),spans

def verify_realization(plan,text,spans,check=lambda:None,*,learned=None,body_only=False):
    """Check coverage and exact span references; not factual/literary verification."""
    expected,expected_spans=realize(plan,check,learned=learned,body_only=body_only)
    if text!=expected or spans!=expected_spans:return False
    for entry in spans:
        check()
        q=plan.sections[entry["section"]][1][entry["claim"]]
        if text[entry["object_start"]:entry["object_end"]]!=q.object:return False
    return len(spans)==sum(len(cs) for _,cs in plan.sections)

def literal_coverage(plan,text):
    """Lower-bound surface diagnostic only: paraphrases may not match."""
    norm=lambda x:" ".join(x.casefold().split())
    hay=norm(text)
    claims=[q for _,cs in plan.sections for q in cs]
    matches=sum(norm(q.subject) in hay and norm(q.object) in hay for q in claims)
    # Independent object coverage is useful when the LLM rephrases the
    # subject (e.g. "Uma sinapse" -> "A sinapse"). It does not prove the
    # asserted relation, polarity, conditions or absence of hallucinations.
    objects=sum(norm(q.object) in hay for q in claims)
    return {"literal_pairs":matches,"literal_objects":objects,"total":len(claims),"semantic_verified":False}

def memory_plan(topic,candidates):
    """Use only attributable existing public-source candidates, no new facts.

    Preserve the source subject/number where explicit; reject unsupported
    morphology rather than invent it. Source text is evidence, not certainty.
    """
    from moac_semantic import (canonical,PUBLIC_URL,source_plain,source_forms,
                               public_source_forms,PUBLIC_FUNCTION_PATTERN,PUBLIC_FUNCTION_VERBS,
                               PUBLIC_PART_PATTERN,PUBLIC_PART_VERBS,public_complement_objects)
    topic_key=canonical(topic)
    buckets=OrderedDict()
    refs=[];seen=set();urls=set()
    for c in candidates:
        r=c.relation
        if c.source!="PUBLIC_SOURCE_UNVERIFIED" or not PUBLIC_URL.fullmatch(c.source_url) or r.negative:
            continue
        if topic_key not in (r.subject,c.source_alias) or r.predicate not in ("is_a","has_part","has_function"):continue
        # The object surface must still denote the relation's stored object.
        # A corrupt/legacy surface must not replace a claim silently.
        if not isinstance(c.object_surface,str) or canonical(c.object_surface)!=r.object:
            continue
        # Find the grammatical subject immediately before an explicit verb
        # of the observed relation. Article is optional; number is not guessed
        # from the object. For the singular source title, allow its regular plural.
        lexical_forms=source_forms(r.subject,c.source_alias)
        # Internal base spelling is admitted only after selecting the exact
        # qualified article identity; it never becomes a lookup alias.
        if (topic_key==r.subject and isinstance(c.source_title,str)
                and canonical(c.source_title)==r.subject):
            lexical_forms=public_source_forms(c.source_title,c.source_alias)
        forms=[re.escape(x) for x in sorted(lexical_forms,key=lambda x:(-len(x),x))]
        form="(?:"+"|".join(forms)+")"
        # Preserve an explicit synonymous subject with its grammatical number.
        subject=r"(?:(?:um|uma|o|a|os|as|uns|umas) )?"+form+r"(?: ou "+form+r")?"
        part_verb="(?:"+PUBLIC_PART_PATTERN+"|são compostas por|são compostos por|consistem em)"
        function_verb="(?:"+PUBLIC_FUNCTION_PATTERN+")"
        plain=source_plain(c.source_span)
        if r.predicate=="has_function":
            verb=function_verb
        elif r.predicate=="has_part":
            verb=part_verb
        else:
            # Reject a legacy misclassified composition/function before the
            # shorter copula can match its prefix; do not reinterpret it.
            if re.search(r"\b"+subject+r"\s+(?:"+part_verb+"|"+function_verb+r")\b",plain,re.I):
                continue
            verb=r"(?:é|são)"
        m=re.search(r"\b("+subject+r")\s+("+verb+r")\b",plain,re.I)
        if not m:continue
        # Evidence must contain the claimed object in this clause, not just
        # its subject and verb. Reuse the original bounded extraction grammar
        # for lists and shortened definitions.
        if r.object not in {canonical(obj) for obj in
                            public_complement_objects(r.predicate,plain[m.end():],m[2])}:
            continue
        subj=m[1]
        num="plural" if m[2].casefold() in ("são","possuem","contêm","consistem em","são compostas por","são compostos por",*PUBLIC_FUNCTION_VERBS[1]) else "singular"
        heading={"is_a":"Definição","has_part":"Componentes","has_function":"Função"}[r.predicate]
        q={"subject":subj,"number":num,"predicate":r.predicate,"object":c.object_surface,"connector":"none"}
        key=(canonical(subj),r.predicate,canonical(c.object_surface))
        if key in seen:continue
        try:
            # Validate individual claim with same grammar before admission.
            parse_plan(json.dumps({"title":topic,"sections":[{"heading":heading,"claims":[q]}]},ensure_ascii=False))
        except PlanError:continue
        group=buckets.setdefault(heading,[])
        if len(group)>=6:continue
        seen.add(key)
        group.append(q)
        refs.append({"subject":r.subject,"predicate":r.predicate,"object":r.object,
                     "url":c.source_url,"span":c.source_span,"number":num,
                     "subject_surface":subj,"object_surface":c.object_surface})
        urls.add(c.source_url)
        if len(refs)>=8:break
    if not refs:
        if not candidates:raise PlanError("NO_CONCEPT_CANDIDATES","memory")
        if not any(c.source=="PUBLIC_SOURCE_UNVERIFIED" for c in candidates):
            raise PlanError("NO_PUBLIC_SOURCE_RELATIONS","memory")
        raise PlanError("NO_REUSABLE_SOURCE_RELATIONS","memory")
    plan=parse_plan(json.dumps({"title":topic,"sections":[{"heading":h,"claims":cs} for h,cs in buckets.items()]},ensure_ascii=False))
    return plan,refs,sorted(urls)

def measure(text,seconds):
    words=len(_WORDS.findall(text))
    return {"chars":len(text),"words":words,"seconds":round(seconds,6),
            "chars_per_s":round(len(text)/max(seconds,1e-9),1),
            "words_per_s":round(words/max(seconds,1e-9),1)}

def topic_command(text):
    if not isinstance(text,str):return None
    raw=text.strip()
    if re.fullmatch(r"/ve[ií]culo",raw,re.I):return ("help","")
    m=re.fullmatch(r"/ve[ií]culo\s+(antes|plano|depois|mem[oó]ria|status|comparar|recuperar)(?:\s+(.+))?",raw,re.I|re.S)
    if not m:return None
    route=m[1].casefold().replace("ó","o")
    return route,(m[2] or "").strip()

class VehicleSession:
    """One bounded paired trial per active chat, at most eight chat scopes."""
    def __init__(self,clock=time.perf_counter):
        self.clock=clock;self._lock=RLock();self._runs=OrderedDict()
    def store(self,scope,record):
        with self._lock:
            self._runs[scope]=record;self._runs.move_to_end(scope)
            while len(self._runs)>8:self._runs.popitem(last=False)
    def get(self,scope):
        with self._lock:return self._runs.get(scope)
    def clear(self,scope):
        with self._lock:self._runs.pop(scope,None)

def summary_metrics(record,after=None):
    p=record["planning"];b=record.get("baseline")
    msg=(f"Plano {record['plan'].identity} · planejador {record['model'] or 'memória local, sem LLM'}.\n"
         f"Planejamento compartilhado: {p['seconds']:.3f} s; tokens do modelo: {p['tokens'] if p['tokens'] is not None else 'não reportados'}.")
    if b is None:
        msg+="\nAntes (LLM): ainda sem baseline comparável. Use /veiculo comparar."
    else:
        tokens=b["tokens"]
        rate=round(tokens/max(b["seconds"],1e-9),1) if type(tokens) is int else None
        msg+=(f"\nAntes (LLM): {b['seconds']:.3f} s; {b['words']} palavras; {b['chars']} caracteres; "
              f"{b['words_per_s']} palavras/s; tokens do modelo: {tokens if tokens is not None else 'não reportados'}; "
              f"tokens reportados/s (tempo da chamada inteira): {rate if rate is not None else 'não medidos'}.\n"
              f"Antes incluindo plano: {p['seconds']+b['seconds']:.3f} s.\n"
              f"Correspondência literal de pares sujeito/complemento: {b.get('coverage',{}).get('literal_pairs',0)}/{b.get('coverage',{}).get('total',0)}; "
              f"complementos literais presentes: {b.get('coverage',{}).get('literal_objects',0)}/{b.get('coverage',{}).get('total',0)}. Não é avaliação semântica.")
    if after is not None:
        msg+=(f"\nDepois (realizador): {after['seconds']:.6f} s; {after['words']} palavras; {after['chars']} caracteres; "
              f"{after['words_per_s']} palavras/s; {after['chars_per_s']} caracteres/s; "
              f"verificação estrutural: {after['verification_s']:.6f} s; 0 inferências na realização."
              f"\nDepois incluindo plano: {p['seconds']+after['seconds']+after['verification_s']:.3f} s."
              "\nCobertura mecânica do plano, não equivalência literária ou verificação factual. "
              "Compare qualidade, extensão e fidelidade antes de concluir ganho.")
    if record.get("origin")=="PUBLIC_SOURCE_UNVERIFIED":
        msg+="\nPlano recuperado de fontes públicas já catalogadas, sem nova busca ou inferência; custo de aquisição anterior não incluído. Fontes não verificadas."
    if record.get("error"):
        msg+="\nÚltima falha: "+record["error"]
    return msg

def plan_candidates(receipt,scope):
    """Consume host-generated validated structural output, not arbitrary text."""
    from abstract_understanding import Relation,PREDICATES
    from moac_semantic import Candidate,canonical,MAX_CANDIDATES
    counts={"sentences":0,"unsupported":0,"unresolved":0,"filtered":0}
    if not isinstance(receipt,dict) or receipt.get("phase")!="REALIZED" or receipt.get("structural_verified") is not True:
        return (),{"reason":"VEHICLE_RECEIPT_INVALID",**counts}
    if receipt.get("origin")=="PUBLIC_SOURCE_UNVERIFIED":
        return (),{"reason":"VEHICLE_REUSED_SOURCE","sentences":0,"unsupported":0,"unresolved":0,"filtered":0}
    try:plan=parse_plan(json.dumps(receipt["plan"],ensure_ascii=False))
    except (ValueError,TypeError,KeyError):return (),{"reason":"VEHICLE_RECEIPT_INVALID",**counts}
    if plan.identity!=receipt.get("plan_id"):
        return (),{"reason":"VEHICLE_RECEIPT_INVALID",**counts}
    rows=[]
    for _,claims in plan.sections:
        for q in claims:
            counts["sentences"]+=1
            if q.predicate not in PREDICATES:
                counts["unsupported"]+=1;continue
            sid,oid=canonical(q.subject),canonical(q.object)
            if not sid or not oid or sid==oid:
                counts["filtered"]+=1;continue
            relation=Relation(sid,q.predicate,oid,scope)
            span=q.subject+" "+VERBS[q.predicate][q.number=="plural"]+" "+q.object+"."
            rows.append(Candidate(relation,q.subject,q.object,"MODEL_PLAN_UNVERIFIED",span))
            if len(rows)>=MAX_CANDIDATES:
                return tuple(rows),{"reason":"VEHICLE_EXTRACTED",**counts}
    return tuple(rows),{"reason":"VEHICLE_EXTRACTED" if rows else "VEHICLE_NO_SUPPORTED_CLAUSE",**counts}


# V2 chat integration: modes are experimental session preferences, not
# commands that define a topic or bypass existing action authorization.
CHAT_MODES=("auto","llm","hibrido","memoria","complementar")
def chat_mode_command(text):
    m=re.fullmatch(r"/ve[ií]culo\s+modo(?:\s+(auto|llm|h[ií]brido|memoria|complementar))?",text.strip(),re.I)
    if m is None:return None
    return (m[1] or "status").casefold().replace("í","i")

def definition_topic(text):
    from research_sources import research_term
    if not isinstance(text,str) or len(text)>180:return None
    if not re.fullmatch(r"o que (?:é|significa) [^\W\d_]+(?:[ -][^\W\d_]+){0,5}[?.!]?",text.strip(),re.I):
        return None
    topic=research_term(text)
    return topic if 1<=len(topic)<=100 else None

def chat_plan_eligible(text):
    """Intent/expressivity gate, not a subject whitelist or truth test.

    V1's relation plan is inadequate for code, recipes, narratives,
    quantitative reasoning, contextual references, or length constraints.
    Do not silently replace those requests by a six-relation definition.
    """
    from conversation_policy import independent_question
    from conversation_router import normalize
    if not isinstance(text,str) or not 6<=len(text)<=180 or not independent_question(text):
        return False
    s=normalize(text).rstrip("?.!")
    if re.search(r"\d|[;:\n]|\b(?:passo|passos|receita|faca|fazer|crie|escreva|codigo|programa|calcule|calcular|compare|diferenca|historia|conto|poema|livro|palavras|paginas|paragrafos|tabela|lista|em detalhes|exemplos|exemplo|analise|deduza|demonstre|traduza)\b",s):
        return False
    return bool(re.match(r"^(?:o que (?:e|significa)|explique|me explique|como funciona|qual a funcao de)\b",s))


def explanation_topic(text):
    """Recognize bare independent explanations, not mechanisms/procedures."""
    if not chat_plan_eligible(text):
        return None
    match=re.fullmatch(r"(?:me explique|explique) ([^\W\d_]+(?:[ -][^\W\d_]+){0,5})[?.!]?",text.strip(),re.I)
    if not match:
        return None
    from moac_semantic import canonical
    return canonical(match[1]) or None


def expand_memory_plan(topic,candidates,recall,check=lambda:None,*,max_lookups=8,max_depth=2):
    """Bounded composition of attributable claims via explicit lexical links.

    Matching a name is not proof of cross-source identity. Do not infer
    causality or merge subjects. No model, network, or memory writes here.
    """
    from moac_semantic import canonical,public_value_kind
    from collections import deque
    if not 0<=max_lookups<=8 or not 0<=max_depth<=2:
        raise ValueError("INVALID_EXPANSION_BUDGET")
    check()
    plan,refs,urls=memory_plan(topic,candidates)
    check()
    if not any(q.predicate=="is_a" for _,cs in plan.sections for q in cs):
        raise PlanError("DEFINITION_MISSING","memory")
    sections=list(plan.sections)
    keys={(canonical(q.subject),q.predicate,canonical(q.object)) for _,cs in sections for q in cs}
    headings={h.casefold() for h,_ in sections}
    source_urls=set(urls)
    visited={canonical(topic),*(canonical(r["subject"]) for r in refs)}
    queue=deque()
    associations=[]
    lookup_count=0
    descriptive_links_skipped=0

    def enqueue(rows,depth,parent):
        nonlocal descriptive_links_skipped
        if depth>max_depth:
            return
        for r in rows:
            if r["predicate"] not in ("is_a","has_part"):
                continue
            target=canonical(r["object"])
            # Use the same existing conceptual-role gate as acquisition.
            # Descriptive evidence stays in the answer, but is not an entity
            # lookup target. This preserves bounded retrieval slots.
            if public_value_kind(r["predicate"],target) not in ("category","component"):
                descriptive_links_skipped+=1
                continue
            if re.fullmatch(r"[^\W\d_]+(?:[- ][^\W\d_]+){0,5}",target) and len(target)<=60 and target not in visited:
                queue.append((target,depth,parent,r["predicate"]))

    enqueue(refs,1,canonical(topic))
    while queue and lookup_count<max_lookups and len(sections)<8:
        check()
        target,depth,parent,predicate=queue.popleft()
        if target in visited:
            continue
        visited.add(target)
        lookup_count+=1
        try:
            rows=recall(target)
        except PlanError:
            check()
            continue
        # A synchronous lookup may exhaust the task budget while it runs.
        # Do not interpret or compose results before revalidating the caller.
        check()
        try:
            child,child_refs,child_urls=memory_plan(target,rows)
        except PlanError:
            check()
            continue
        check()
        if not any(q.predicate=="is_a" for _,cs in child.sections for q in cs):
            continue
        identities={canonical(r["subject"]) for r in child_refs}
        if len(identities)!=1:
            continue
        identity=next(iter(identities))
        if identity!=target and identity in visited:
            continue
        visited.add(identity)
        heading="Conceito relacionado "+target
        if heading.casefold() in headings:
            continue
        selected=[]
        selected_keys=set()
        for _,claims in child.sections:
            for q in claims:
                key=(canonical(q.subject),q.predicate,canonical(q.object))
                if key not in keys and key not in selected_keys and len(selected)<6:
                    selected.append(q)
                    selected_keys.add(key)
        if not selected:
            continue
        # Preserve only the evidence of the claims actually admitted into
        # this bounded section. Equal object/predicate does not identify a claim.
        selected_signatures={(q.subject,q.number,q.predicate,q.object) for q in selected}
        selected_refs=[r for r in child_refs if (
            _fragment(r["subject_surface"],90,"memory.subject"),r["number"],r["predicate"],
            _fragment(r["object_surface"],160,"memory.object")) in selected_signatures]
        if len(selected_refs)!=len(selected):
            continue
        sections.append((heading,tuple(selected)))
        headings.add(heading.casefold())
        keys.update(selected_keys)
        refs.extend(selected_refs)
        source_urls.update(r["url"] for r in selected_refs)
        associations.append({"from":parent,"to":target,"predicate":predicate,"depth":depth,
                             "status":"LEXICAL_CANDIDATE"})
        enqueue(selected_refs,depth+1,identity)
    expanded=parse_plan(json.dumps(Plan(plan.title,tuple(sections)).as_dict(),ensure_ascii=False))
    check()
    return expanded,refs,sorted(source_urls),{
        "lookups":lookup_count,"related_concepts":len(associations),
        "descriptive_links_skipped":descriptive_links_skipped,
        "associations":associations,"identity_verified":False,
        "claims":sum(len(cs) for _,cs in expanded.sections)}


def chat_plan_prompt(text):
    return plan_prompt(text)+(
        "\nTransmita a chave t antes de s e cada seção completa em ordem de leitura. "
        "Atenda diretamente à pergunta, não repita seu enunciado como conteúdo. "
        "Use relações realmente distintas e suficientes para a explicação curta. "
        "Se não for possível representar a solicitação com essas relações, não invente um plano.")

class IncrementalPlanPreview:
    """Realize complete, validated prefixes of the compact teacher plan.

    Only the ordered wire shape t, then s, is eligible for a live preview.
    Other valid ordering is handled by the final parser without preview.
    No partial JSON, incomplete claim, or native thinking is published.
    The full plan remains the only source of the final answer/learning.
    """
    def __init__(self):
        self.raw=""
        self.text=""
        self.sections=0
        self.disabled=False
        self._decoder=json.JSONDecoder(object_pairs_hook=_unique_object)

    def _prefix(self):
        # A bounded prefix scan; at most three sections. Never use regex
        # to locate braces inside JSON strings.
        raw=self.raw;size=len(raw)
        def ws(i):
            while i<size and raw[i] in " \t\r\n":i+=1
            return i
        def literal(i,value):
            i=ws(i)
            if raw[i:i+len(value)]!=value:
                raise ValueError("prefix incomplete or unordered")
            return i+len(value)
        def value(i):
            return self._decoder.raw_decode(raw,ws(i))
        i=literal(0,"{")
        key,i=value(i)
        if key!="t":return None
        i=literal(i,":")
        title,i=value(i)
        i=literal(i,",")
        key,i=value(i)
        if key!="s":return None
        i=literal(i,":")
        i=literal(i,"[")
        rows=[]
        while len(rows)<3:
            try:
                row,end=value(i)
            except json.JSONDecodeError:
                break
            end=ws(end)
            if end>=size or raw[end] not in ",]":
                break
            rows.append(row)
            i=end+1
            if raw[end]=="]":break
        if not rows:return None
        canonical=_expand_wire({"t":title,"s":rows},partial=True)
        return parse_plan(json.dumps(canonical,ensure_ascii=False))

    def feed(self,fragment,check=lambda:None):
        if self.disabled:return ""
        if not isinstance(fragment,str) or len(self.raw)+len(fragment)>MAX_PLAN:
            self.disabled=True
            return ""
        self.raw+=fragment
        if not any(ch in fragment for ch in "},]"):return ""
        check()
        try:
            plan=self._prefix()
        except (ValueError,TypeError,OverflowError):
            # Incomplete or invalid prefix is not a final plan failure.
            # Keep waiting for the final parser; never publish this prefix.
            return ""
        if plan is None or len(plan.sections)<=self.sections:return ""
        text,spans=realize(plan,check)
        if not verify_realization(plan,text,spans,check) or not text.startswith(self.text):
            self.disabled=True
            return ""
        delta=text[len(self.text):]
        self.text=text
        self.sections=len(plan.sections)
        return delta


def chat_receipt(plan,text,spans,origin):
    return {"phase":"REALIZED","plan_id":plan.identity,"plan":plan.as_dict(),
            "spans":spans,"origin":origin,"structural_verified":True,
            "facts_verified":False,"quality_verified":False}

def _neural_cost_footer(budget):
    """Read the existing task receipt; unknown counts never become zero."""
    row=budget.get("neural_cost")
    keys=("inference_operations","untracked_inference_reservations","tool_operations",
          "input_reported_operations","output_reported_operations","unconfirmed_operations")
    count=lambda x:type(x) is int and x>=0
    if not isinstance(row,dict) or row.get("schema")!="brainnet.neural_cost.v1":
        return None,None
    if not all(count(row.get(k)) for k in keys) or type(row.get("complete")) is not bool:
        return None,None
    n=row["inference_operations"]
    ni,no=row["input_reported_operations"],row["output_reported_operations"]
    missing=row["untracked_inference_reservations"]
    pending=row["unconfirmed_operations"]
    inp,out=row.get("input_subtotal"),row.get("output_subtotal")
    if (max(ni,no,pending)>n
            or not (inp is None if ni==0 else count(inp))
            or not (out is None if no==0 else count(out))):
        return None,None
    expected_complete=n>0 and missing==0 and pending==0 and ni==no==n
    total=row.get("total_tokens")
    if row["complete"]!=expected_complete:
        return None,None
    if expected_complete:
        if not count(total) or total!=inp+out:
            return None,None
    elif total is not None:
        return None,None
    if "inference_calls_used" in budget:
        used=budget["inference_calls_used"]
        if not count(used) or used!=n+missing:
            return None,None
    def show(v):return str(v) if v is not None else "não informados"
    message=(f"tokens de entrada reportados (subtotal) {show(inp)} ({ni}/{n} operações) · "
             f"tokens de saída reportados (subtotal) {show(out)} ({no}/{n} operações) · "
             f"reservas sem recibo {missing} · operações não confirmadas {pending} · "
             f"ferramentas {row['tool_operations']} · ")
    message+=(f"total de tokens neurais rastreados {total}" if expected_complete
              else "custo total desconhecido")
    return message,total if expected_complete else None


def chat_footer(meta,budget,total_s):
    # Legacy reported is a subtotal of known output counts, not total cost.
    usage=budget.get("token_usage") or {}
    reported=usage.get("reported")
    if type(reported) is not int or reported<0:
        reported=None
    model=budget.get("selected_model") or meta.get("model") or "nenhum"
    cost_text,total_tokens=_neural_cost_footer(budget)
    if cost_text is None:
        cost_text=(f"tokens de saída reportados (subtotal) {reported if reported is not None else 'não informados'}"
                   " · entrada e cobertura de contagem não informadas; custo total desconhecido")
    route=meta["path"]
    mode=meta["mode"]
    result=(f"\n\n---\nMOAC.V2.1 · modo {mode} · rota {route} · "
            f"{total_s*1000:.1f} ms no kernel · modelo {model} · "
            f"inferências {budget.get('inference_calls_used','?')} · "
            f"{cost_text}"
            f" · {meta.get('words',0)} palavras.")
    if meta.get("planning_s") is not None:
        result+=f" Plano/recuperação {meta['planning_s']*1000:.2f} ms."
    if meta.get("realization_s") is not None:
        result+=f" Realização {meta['realization_s']*1000:.3f} ms."
        if meta.get("verification_s") is not None:
            result+=f" Verificação estrutural {meta['verification_s']*1000:.3f} ms."
    if meta.get("discourse_teacher_s") is not None:
        result+=f" Professor {meta['discourse_teacher_s']*1000:.1f} ms."
    if meta.get("source_recovery_s") is not None:
        result+=f" Fontes {meta.get('discourse_sources',0)} em {meta['source_recovery_s']*1000:.1f} ms."
    if meta.get("discourse_units_added") is not None:
        result+=f" H-MEM: {meta['discourse_units_added']} relações candidatas adicionadas; factualidade não verificada."
    if meta.get("discourse_fallback_s") is not None:
        result+=f" Geração direta adicional {meta['discourse_fallback_s']*1000:.1f} ms."
    if meta.get("fallback_suppressed"):
        result+=" Segunda geração evitada pelo limite de latência."
    if meta.get("discourse_coverage") is not None:
        c=meta["discourse_coverage"]
        result+=f" Discurso: {c['clauses']} cláusulas do professor, {c['teacher_clause_words']} palavras de cláusulas, {c['mechanism_groups']} grupos mecanísticos, {c['evidence_anchored']} referências localizadas, {c['teacher_complement']} complementos sem fonte."
        result+=" Operadores: "+", ".join(f"{name}={n}" for name,n in sorted(c["operator_counts"].items()))+"."
        result+=f" Cobertura estrutural={c['structural_floor_met']}; factualidade não verificada."
        if c["issues"]:
            result+=" Reparos: "+", ".join(f"{i['path']}:{i['code']}"+(f"(id={i.get('requested')}, disponíveis={i.get('available')})" if 'requested' in i else "") for i in c["issues"][:8])+"."
    if meta.get("preview_sections"):
        unit="relações" if meta.get("benchmark_limit") else "seções"
        result+=f" Prévia procedural: {meta['preview_sections']} {unit}; primeira expressão em {meta['first_expression_s']*1000:.1f} ms após início do pedido ao professor."
        if meta.get("preview_superseded"):
            result+=" Prévia substituída pela resposta final; não consolidada."
    if meta.get("concept_expansion") is not None:
        expansion=meta["concept_expansion"]
        result+=f" Expansão: {expansion['related_concepts']} conceitos associados, {expansion['lookups']} consultas, {expansion['claims']} relações; identidade associativa não verificada."
    if meta.get("memory_stream_chunks"):
        result+=f" Fluxo de memória: {meta['memory_stream_chunks']} fragmentos; primeira emissão no kernel em {meta['memory_first_expression_s']*1000:.1f} ms após entrada na rota."
    if meta.get("language_learning"):
        lang=meta["language_learning"]
        result+=f" Construções {lang['language']}: {lang['aligned_examples']} exemplos alinhados ({lang.get('prior_examples',0)} candidatos da memória anterior), {lang['candidate_frames']} padrões candidatos, {lang['reused_claims']} relações realizadas com reutilização."
    if meta.get("vehicle_words") is not None:
        result+=f" Palavras do realizador (sem rodapé/fontes): {meta['vehicle_words']}."
    if meta.get("memory_miss"):
        result+=" Recuperação não concluída: "+meta["memory_miss"]+"."
    if meta.get("fallback"):
        result+=" Fallback: "+meta["fallback"]+"."
    if meta.get("benchmark"):
        b=meta["benchmark"]
        result+=f" Ensaio V3.4B: {b['chars']}/{b['limit']} caracteres de corpo ({100*b['fill']:.1f}%); teto de saída do modelo {b['token_cap']} tokens; corte={b['truncated']}; faixa comparável de tamanho={b['size_eligible']}; qualidade não verificada."
        if b["chars"] and total_s>0:
            result+=f" Vazão ponta a ponta: {b['chars']/total_s:.1f} caracteres/s."
        if total_tokens is not None and total_tokens>0:
            result+=f" {b['chars']/total_tokens:.2f} caracteres por token neural rastreado (entrada + saída; qualidade não verificada)."
        elif total_tokens==0:
            result+=" Razão caracteres/token indefinida: total reportado zero."
        else:
            result+=" Razão caracteres/token omitida: cobertura de contagem desconhecida."
    if mode!="auto":
        result+=" Ensaio sem histórico, recuperação, pesquisa ou admissão no MOAC nesta rota. Não implica cache do modelo frio."
    return result


def compose_perceived_public(receipt, *, recall_public_evidence, check_context):
    """Consume a revalidated UI-kind receipt using the existing public MOAC path.

    Trusted host supplies the read-only index method and a check that raises on
    context/task invalidation. Never reinterpret a private receipt as public
    evidence. Require one source version and exact agreement with its stored
    candidates. This is structural realization of proposals, not truth or
    identity verification. Host must revalidate again before publishing.
    """
    from moac_conceptual_memory import PUBLIC_SCOPE
    from moac_semantic import Candidate, SOURCE_ORIGIN, canonical
    from ui_ontology import UIKind

    def result(status, **details):
        return {"schema":"brainnet.perception.moac.v1","status":status,
                "text":None,"sources":[],"references":[],
                "structural_verified":False,"facts_verified":False,
                "identity_verified":False,"action_authorized":False,
                "requires_revalidation":True,**details}
    if not callable(check_context) or not callable(recall_public_evidence):
        return result("CONTEXT_UNAVAILABLE")
    try:
        check_context()
        if (not isinstance(receipt,dict) or receipt.get("schema")!="brainnet.perception.concept.v1"
                or receipt.get("status")!="CANDIDATES" or receipt.get("context_rechecked") is not True
                or receipt.get("action_authorized") is not False):
            return result("PERCEPTION_INCOMPLETE")
        p,m=receipt.get("provenance"),receipt.get("memory")
        if not isinstance(p,dict) or not isinstance(m,dict):
            return result("PERCEPTION_INCOMPLETE")
        kind=p.get("kind")
        if kind not in {k.value for k in UIKind if k is not UIKind.UNKNOWN}:
            return result("KIND_UNAVAILABLE")
        if m.get("scope")!=PUBLIC_SCOPE:
            return result("PUBLIC_SCOPE_REQUIRED")
        if (m.get("role")!="subject" or m.get("value")!=canonical(kind)
                or m.get("status")!="CANDIDATES" or m.get("truncated") is not False):
            return result("EVIDENCE_INCOMPLETE")
        rows=m.get("candidates")
        if not isinstance(rows,list) or not 1<=len(rows)<=8:
            return result("EVIDENCE_INCOMPLETE")
        keys=set(); versions=set()
        for row in rows:
            if (not isinstance(row,dict) or row.get("scope")!=PUBLIC_SCOPE
                    or row.get("source_kind")!="public" or row.get("kind")!="relation"
                    or row.get("facts_verified") is not False
                    or row.get("execution_authorized") is not False):
                return result("EVIDENCE_INCOMPLETE")
            roles=row["roles"]
            if (set(roles)-{"subject","predicate","object","subject_surface","object_surface","alias"}
                    or roles["subject"]!=canonical(kind)):
                return result("UNSUPPORTED_RELATION")
            versions.add((row["source_id"],row["reference"]))
            key=(roles["subject"],roles["predicate"],roles["object"],
                 roles["subject_surface"],roles["object_surface"],row["reference"],
                 row["label"],row["evidence"],roles.get("alias",""))
            keys.add(key)
        if len(versions)!=1 or len(keys)!=len(rows):
            return result("AMBIGUOUS_EVIDENCE")
        groups=recall_public_evidence(PUBLIC_SCOPE,kind,PUBLIC_SCOPE,max_sources=2)
        check_context()
        if not isinstance(groups,(list,tuple)) or len(groups)!=1:
            return result("AMBIGUOUS_EVIDENCE")
        group=groups[0]
        if (group["source_id"],group["reference"]) not in versions:
            return result("EVIDENCE_CHANGED")
        candidates=group["candidates"]
        if not isinstance(candidates,(tuple,list)) or len(candidates)!=len(rows):
            return result("EVIDENCE_CHANGED")
        seen=set()
        for c in candidates:
            if (not isinstance(c,Candidate) or c.source!=SOURCE_ORIGIN
                    or c.relation.scope!=PUBLIC_SCOPE or c.relation.negative):
                return result("UNSUPPORTED_RELATION")
            r=c.relation
            seen.add((r.subject,r.predicate,r.object,c.subject_surface,c.object_surface,
                c.source_url,c.source_title,c.source_span,c.source_alias))
        if seen!=keys:
            return result("EVIDENCE_CHANGED")
        plan,refs,urls=memory_plan(kind,candidates)
        if len(refs)!=len(rows):
            return result("UNSUPPORTED_RELATION")
        text,spans=realize(plan,check_context)
        if not verify_realization(plan,text,spans,check_context):
            return result("REALIZATION_FAILED")
        check_context()
        return result("PROPOSAL_REALIZED",text=text,sources=urls,references=refs,
                      structural_verified=True)
    except (ValueError,TypeError,KeyError,AttributeError,RuntimeError,OSError):
        return result("COMPOSITION_UNAVAILABLE")
