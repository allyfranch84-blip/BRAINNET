"""AC-01: source-grounded concept candidates in the existing H-MEM index.

No new database, action, factual promotion, or neural weights. The teacher
proposes roles; literal evidence is authoritative only for source integrity.
"""
import hashlib
import json
from moac_vehicle import VERBS as PREDICATES
from moac_semantic import canonical, extraction_report, teacher_acquisition_unit
from moac_conceptual_memory import PUBLIC_SCOPE

MAX_CHUNK=1200
MAX_CHUNKS=2
TEACHER_TOKENS=1024

def schema():
    s={'type':'string','maxLength':600}
    return {'type':'object','additionalProperties':False,'required':['relations'],
            'properties':{'relations':{'type':'array','maxItems':4,'items':{
                'type':'object','additionalProperties':False,
                'required':['subject','predicate','object','evidence','negative','number','conditions','context'],
                'properties':{'subject':{'type':'string','maxLength':160},
                    'object':{'type':'string','maxLength':160},
                    'predicate':{'type':'string','enum':list(PREDICATES)},
                    'evidence':s,'negative':{'type':'boolean'},
                    'number':{'type':'string','enum':['singular','plural']},
                    'conditions':{'type':'array','maxItems':4,'items':s},
                    'context':s}}}}}

def source_material(text,result):
    """Use only original supplied material or trusted observed document blocks."""
    if not isinstance(result,dict) or result.get('dispatched') is not False:return ()
    if result.get('status')=='OBSERVED':
        evidence=result.get('document_evidence')
        if not isinstance(evidence,dict) or evidence.get('status')!='OBSERVED':return ()
        blocks=evidence.get('blocks')
        if not isinstance(blocks,list):return ()
        # Each block is a literal sample, not a verified fact. Do not stitch
        # partial sentences into fabricated statements.
        body='\n'.join(b['text'] for b in blocks[:18] if isinstance(b,dict)
                        and isinstance(b.get('text'),str) and 0<len(b['text'])<=600)
        return chunks(body,'browser_observation')
    if not isinstance(text,str) or text.lstrip().startswith('/'):return ()
    cog=result.get('cog01')
    anchored=(isinstance(cog,dict) and cog.get('source_sha256')==hashlib.sha256(text.encode('utf-8')).hexdigest()
              and any(isinstance(row,dict) and row.get('kind')=='evidence' for row in cog.get('records',[])))
    if result.get('supplied_material') is True or anchored:
        return chunks(text,'user_material')
    return ()

def chunks(text,origin):
    if not isinstance(text,str) or not text.strip() or len(text)>32000:return ()
    if len(text)<=MAX_CHUNK:return ((origin,text),)
    # Sample two bounded source passages. Do not claim full-document coverage.
    return ((origin,text[:MAX_CHUNK]),(origin,text[-MAX_CHUNK:]))

def reference(origin,text):
    return 'ac01:'+origin+':'+hashlib.sha256(text.encode('utf-8')).hexdigest()

def units(text,scope,teacher=None):
    """Keep qualifiers in original evidence, never erase negation."""
    out=[];seen=set()
    def add(subject,predicate,obj,negative,span,start,end,origin,qualifier=''):
        if predicate not in PREDICATES or type(negative) is not bool:return
        subject_id,object_id=canonical(subject),canonical(obj)
        if not subject_id or not object_id or subject_id==object_id:return
        if not all(0<len(v)<=256 and not any(ord(c)<32 for c in v)
                   for v in (subject,obj,subject_id,object_id)):return
        if not 0<=start<end<=len(text) or text[start:end]!=span:return
        key=(subject_id,predicate,object_id,negative,start,end)
        if key in seen:return
        seen.add(key)
        roles={'subject':subject_id,'predicate':predicate,'object':object_id,
               'subject_surface':subject,'object_surface':obj,
               'polarity':'negative' if negative else 'positive','acquisition':origin}
        if qualifier:roles['qualifier']=qualifier[:256]
        out.append({'kind':'relation','roles':roles,'gloss':'','start':start,'end':end})
    candidates,_=extraction_report(text,scope)
    for c in candidates:
        span=c.source_span
        start=text.find(span)
        if start>=0 and text.count(span)==1:
            add(c.subject_surface,c.relation.predicate,c.object_surface,c.relation.negative,
                span,start,start+len(span),'literal_clause')
    teacher_state='NOT_REQUESTED'
    if teacher is not None:
        try:
            report=teacher_acquisition_unit(text,teacher,predicates=PREDICATES)
            teacher_state='PROPOSED'
            for row in report['proposals']:
                evidence=row['evidence']
                if text.count(evidence)!=1:continue
                # Condition text stays in the evidence. Mark qualified edges
                # so structural comparison cannot treat them as unconditional.
                qualifier=' | '.join([*row['conditions'],row['context']]).strip(' |')
                if any(ord(c)<32 for c in qualifier):qualifier='qualified'
                add(row['subject'],row['predicate'],row['object'],row['negative'],
                    evidence,row['start'],row['end'],'teacher_proposal',qualifier)
        except (ValueError,TypeError,KeyError):
            teacher_state='INVALID_PROPOSAL'
    return out[:12],teacher_state

def acquire(index,scope,materials,check,teacher=None):
    if not isinstance(scope,str) or not scope or scope==PUBLIC_SCOPE:
        return {'status':'SCOPE_REQUIRED','added':0,'facts_verified':False,'action_authorized':False}
    added=0;proposed=0;cached=0;receipts=[]
    for origin,text in materials[:MAX_CHUNKS]:
        check()
        ref=reference(origin,text)
        if index.has_document_reference(scope,ref):
            cached+=1
            continue
        proposals,state=units(text,scope,teacher)
        check()
        if proposals:
            receipt=index.ingest(scope,kind='document',reference=ref,label=origin,text=text,proposals=proposals)
            added+=receipt['added'];proposed+=len(proposals)
            receipts.append({'source_id':receipt['source_id'],'units':len(proposals),'teacher':state})
    return {'status':'CANDIDATES_STORED' if proposed else 'ALREADY_INDEXED' if cached else 'NO_RELATIONS',
            'added':added,'proposed':proposed,'cached_sources':cached,'sources':receipts,
            'facts_verified':False,'action_authorized':False}

def recall(index,scope,topic,check,*,other=None):
    """Exact role recall; find explicit edges or a shared neighboring concept.

    Never infer causation or a new fact from a shared neighbor. Output literal
    source excerpts and expose qualification/negative edges, not fabricated text.
    """
    if not isinstance(scope,str) or not scope or scope==PUBLIC_SCOPE:return None
    def neighborhood(name):
        found={}
        name=canonical(name)
        for space,kind in ((scope,'document'),(PUBLIC_SCOPE,'public')):
            for role in ('subject','object'):
                check()
                for row in index.query(space,name,role=role,limit=16,source_kind=kind):
                    if row['kind']!='relation':continue
                    if space==scope and not row['reference'].startswith('ac01:'):continue
                    roles=row['roles']
                    if not all(isinstance(roles.get(k),str) for k in ('subject','predicate','object')):continue
                    if roles['predicate'] not in PREDICATES:continue
                    span=index.evidence(space,row['unit_id'])
                    if not span:continue
                    found[(space,row['unit_id'])]={'subject':roles['subject'],'predicate':roles['predicate'],
                        'object':roles['object'],'evidence':span,'source':row['label'],
                        'polarity':roles.get('polarity','positive'),'qualified':bool(roles.get('qualifier')),
                        'scope':space,'unit_id':row['unit_id']}
        return list(found.values())
    a=canonical(topic)
    left=neighborhood(a)
    if other is None:
        # Do not take the quick route in the presence of a contrary classification.
        if any(r['subject']==a and r['predicate']=='is_a' and r['polarity']=='negative' for r in left):return None
        rows=[r for r in left if r['subject']==a and r['predicate']=='is_a'
              and r['polarity']=='positive' and not r['qualified']]
        # Require at least one new scoped candidate; preserve public baseline.
        if not any(r['scope']==scope for r in rows):return None
        return {'kind':'definition','edges':rows[:4]}
    b=canonical(other);right=neighborhood(b)
    def neighbor(row,node):
        return row['object'] if row['subject']==node else row['subject'] if row['object']==node else None
    candidates=[]; connections=[]
    for row in left:
        if neighbor(row,a)==b and row['polarity']=='positive' and not row['qualified']:
            candidates.append(row)
            connections.append([a,b])
    for l in left:
        if l['polarity']!='positive' or l['qualified']:continue
        n=neighbor(l,a)
        if not n or n in (a,b):continue
        for rr in right:
            if rr['polarity']=='positive' and not rr['qualified'] and neighbor(rr,b)==n:
                candidates.extend([l,rr])
                connections.append([a,n,b])
                break
        if len({(r['scope'],r['unit_id']) for r in candidates})>=4:break
    unique={(r['scope'],r['unit_id']):r for r in candidates}
    rows=list(unique.values())[:4]
    if not any(r['scope']==scope for r in rows):return None
    return {'kind':'association','edges':rows,'connections':connections[:4]}

def render(receipt):
    from moac_public_study import escaped
    label='Relações recuperadas da memória' if receipt['kind']=='association' else 'Definição recuperada da memória'
    lines=[label+':']
    for path in receipt.get('connections',[]):
        lines.append('Conexão estrutural candidata: '+' ↔ '.join(escaped(n) for n in path)+'.')
    for r in receipt['edges']:
        lines.append('- '+escaped(r['evidence'])+' (origem: '+escaped(r['source'])+')')
    lines.append('\n*Propostas vinculadas às fontes. A integridade do trecho não confirma a verdade da relação; uma associação não implica causalidade.*')
    return '\n'.join(lines)
