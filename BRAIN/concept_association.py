"""AC-03: read-time integration of source-grounded relation and study units.

The existing H-MEM index remains authoritative for evidence. A facet is NOT
converted to an asserted predicate. No new facts, aliases, vectors or writes.
"""
from moac_semantic import canonical,valid_public_record,PUBLIC_URL
from moac_conceptual_memory import PUBLIC_SCOPE
from moac_public_study import escaped

CONNECTING_FACETS=frozenset(('definition','domain','function','structure','mechanism','participant'))

def associate(index,scope,left,right,check,emit=lambda stage,message:None):
    if not isinstance(scope,str) or not scope or scope==PUBLIC_SCOPE:return None
    a,b=canonical(left),canonical(right)
    if not a or not b or a==b:return None
    emit('association_plan','Consultar relações e facetas com evidência para os dois conceitos; procurar conexões explícitas.')
    def profile(name):
        check()
        sources=index.public_sources(name)
        if len(sources)>1:
            emit('association_rejected','Identidade ou versão de fonte ambígua; associação integrada não selecionada.')
            return None
        out=[]
        if len(sources)==1 and valid_public_record(sources[0]):
            source=sources[0]
            # Only exact title/redirect already in the public index; never
            # treat a spelling guess as a confirmed semantic identity.
            for c in source.get('claims',[])[:8]:
                if c.get('facet') not in CONNECTING_FACETS:continue
                if not all(isinstance(c.get(k),str) and c[k] for k in ('value','claim','evidence')):continue
                if c['evidence'] not in source['extract']:continue
                value=canonical(c['value'])
                if value and value!=name:
                    out.append({'node':name,'neighbor':value,'kind':'facet','role':c['facet'],
                        'source_id':source['source_id'],'reference':source['url'],'label':source['title'],
                        'evidence':c['evidence'],'claim':c['claim'],'scope':PUBLIC_SCOPE})
        relations=[]
        for space,kind in ((scope,'document'),(PUBLIC_SCOPE,'public')):
            for role in ('subject','object'):
                check()
                receipt=index.recall_evidenced(space,name,role=role,limit=12,source_kind=kind)
                if receipt['truncated']:
                    emit('association_rejected','Limite de recuperação atingido; não escolhi uma conexão a partir de uma vizinhança incompleta.')
                    return None
                for row in receipt['candidates']:
                    if row['kind']!='relation':continue
                    if space==scope and not row['reference'].startswith('ac01:'):continue
                    if space==PUBLIC_SCOPE and not PUBLIC_URL.fullmatch(row['reference']):continue
                    roles=row['roles']
                    subject,predicate,obj=(roles.get(k) for k in ('subject','predicate','object'))
                    if not all(isinstance(v,str) and v for v in (subject,predicate,obj)):continue
                    if roles.get('qualifier'):continue
                    if name not in (subject,obj):continue
                    relations.append((row,subject,predicate,obj))
        # A conflicting negative relation blocks the matching positive edge.
        negatives={(s,p,o) for row,s,p,o in relations if row['roles'].get('polarity')=='negative'}
        seen=set()
        for row,s,p,o in relations:
            if row['roles'].get('polarity','positive')!='positive' or (s,p,o) in negatives:continue
            neighbor=o if s==name else s
            if neighbor==name or row['unit_id'] in seen:continue
            seen.add(row['unit_id'])
            out.append({'node':name,'neighbor':neighbor,'kind':'relation','role':p,
                'subject':s,'object':o,'source_id':row['source_id'],'unit_id':row['unit_id'],
                'reference':row['reference'],'label':row['label'],'evidence':row['evidence'],'scope':row['scope']})
        emit('association_recall','Conceito '+name+': '+str(len(out))+' vínculos candidatos com evidência literal; '+str(len(negatives))+' relações negativas observadas.')
        return out
    x=profile(a);y=profile(b)
    if x is None or y is None:return None
    paths=[]
    # Prefer direct connections; mixed facets are explicitly labeled as
    # candidate evidence, not logically entailed relations.
    for edge in x+y:
        if edge['neighbor'] in (a,b) and edge['node']!=edge['neighbor']:
            paths.append({'nodes':[a,b],'edges':[edge]})
    for l in x:
        if l['neighbor'] in (a,b):continue
        for rr in y:
            if l['neighbor']!=rr['neighbor']:continue
            if l['source_id']==rr['source_id'] and l['scope']==rr['scope']:continue
            # Comparing unlike facets is not a common function. Mixed
            # evidence is only a structural connection via the shared node.
            paths.append({'nodes':[a,l['neighbor'],b],'edges':[l,rr]})
    unique=[];seen=set()
    for path in paths:
        key=tuple((e['scope'],e['source_id'],e.get('unit_id'),e['role'],e['neighbor'],e['evidence']) for e in path['edges'])
        if key in seen:continue
        seen.add(key);unique.append(path)
        if len(unique)>=3:break
    if not unique:
        emit('association_rejected','Nenhuma conexão explícita ou vizinho comum sustentado pelas unidades recuperadas.')
        return None
    for p in unique:
        emit('association_candidate','Conexão candidata: '+' ↔ '.join(p['nodes'])+'; papéis: '+', '.join(e['role'] for e in p['edges'])+'.')
    return {'kind':'integrated_association','paths':unique,'facts_verified':False,'identity_verified':False,'action_authorized':False}

def render(receipt):
    lines=['**Conexões conceituais candidatas recuperadas do H-MEM**']
    for p in receipt['paths']:
        lines.append('**'+' ↔ '.join(escaped(n) for n in p['nodes'])+'**')
        for e in p['edges']:
            if e['kind']=='relation':
                role=escaped(e['subject'])+' — '+escaped(e['role'])+' → '+escaped(e['object'])
            else:role=escaped(e['node'])+' — faceta '+escaped(e['role'])+' → '+escaped(e['neighbor'])
            label=escaped(e['label'])
            if e['scope']==PUBLIC_SCOPE:label='['+label+']('+e['reference']+')'
            lines.append('- '+role+': '+escaped(e['evidence'])+' (fonte: '+label+').')
    lines.append('*Vínculos propostos com evidência localizada. Um vizinho comum não implica equivalência, causalidade ou verdade verificada.*')
    return '\n\n'.join(lines)
