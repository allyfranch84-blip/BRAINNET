"""Identity candidates reconstructed from durable public source keys.

Similarity nominates an identity; it never changes alias mappings or proves
meaning. Conflicting senses, incomplete indexes and insufficient evidence
leave the research planner in charge.
"""
from difflib import SequenceMatcher
from moac_semantic import canonical
from public_document_study import valid_document

def nominate(index,term,check=lambda:None):
    key=canonical(term)
    lookup=index.public_identity_keys(term)
    if lookup['status'] not in ('EXACT_OR_QUALIFIED','SPELLING_CANDIDATES'):
        return {'status':lookup['status'],'candidates':[],'identity_verified':False}
    candidates={}; searches=0
    for name in lookup['keys']:
        check()
        base=name.split(' (',1)[0]
        exact=name==key
        qualified=base==key and name!=key
        score=SequenceMatcher(None,key,base,autojunk=False).ratio()
        if not (exact or qualified or (len(key)>=4 and score>=.82)):continue
        searches+=1
        if searches>8:
            return {'status':'SEARCH_INCOMPLETE','candidates':[],'identity_verified':False}
        rows=index.public_sources(name)
        if not rows:
            # The existing source API also returns empty for too many source
            # versions or corrupt evidence. Do not silently discard a sense.
            return {'status':'EVIDENCE_UNAVAILABLE','candidates':[],'identity_verified':False}
        for row in rows:
            if not valid_document(row):continue
            title=canonical(row['title'])
            entry={'key':name,'title':row['title'],'source_id':row['source_id'],
                   'match':'EXACT_KEY' if exact else 'QUALIFIED_TITLE' if qualified else 'SPELLING_HYPOTHESIS',
                   'score':1.0 if exact or qualified else score,'source':row}
            previous=candidates.get(title)
            if previous is None or entry['score']>previous['score']:
                candidates[title]=entry
    found=list(candidates.values())
    if len(found)!=1:
        return {'status':'AMBIGUOUS' if found else 'NO_MATCH',
                'candidates':[{'title':x['title'],'match':x['match']} for x in found[:4]],
                'identity_verified':False}
    candidate=found[0]
    return {'status':'CANDIDATE','candidate':candidate,
            'candidates':[{'title':candidate['title'],'match':candidate['match']}],
            'identity_verified':False}

def reusable(candidate):
    """Require useful coverage; do not substitute a tiny definition for research."""
    row=candidate['source']
    claims=row.get('claims',[])
    if not isinstance(claims,list):return False
    claims=[c for c in claims if isinstance(c,dict) and isinstance(c.get('claim'),str)
            and c['claim'].strip() and isinstance(c.get('evidence'),str)
            and len(c['evidence'])>=12 and c['evidence'] in row['extract']]
    distinct={canonical(c['claim']) for c in claims}
    facets={c.get('facet') for c in claims}
    return (len(distinct)>=4 and 'definition' in facets and len(facets)>=3
            and len(claims)==len(row.get('claims',[])))

def render(candidate):
    from moac_public_study import render_study,escaped
    match=candidate['match']
    name=escaped(candidate['title'])
    prefix=('**Assunto recuperado:** '+name+'.' if match=='EXACT_KEY' else
            '**Hipótese de identidade:** '+name+'. A grafia ou o sentido ainda não foram confirmados por você.')
    return prefix+'\n\n'+render_study(candidate['source'])+'\n\n*Recuperação de conhecimento candidato já registrado, sem pesquisa nova ou verificação factual independente.*'
