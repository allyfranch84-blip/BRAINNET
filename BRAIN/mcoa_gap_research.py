"""D2.1: bounded gap-directed public acquisition, no new planner or memory.

Trusted host supplies existing read-only research, public storage and a live
scope guard. Only terms explicitly requested by the user may be queried.
A literal relation is a candidate, not a verified fact.
"""
from concept_association import evaluate
from conversation_policy import public_question, independent_question
from moac_public_study import relation_topics, escaped
from moac_semantic import canonical, valid_public_record, source_candidates
from research_sources import select_article

MAX_LOOKUPS=2


def resolve_gaps(question,state,index,scope,*,lookup,store,live,check,emit):
    receipt={'status':'NOT_ELIGIBLE','attempts':[],'units_added':0,
             'reevaluated':False,'facts_verified':False,'action_authorized':False}
    def active():
        check()
        return live() is True
    # The caller owns user permission for public lookup. These lexical
    # checks are conservative routing hints, not a privacy classifier.
    pair=relation_topics(question)
    if (not independent_question(question) or len(pair)!=2
            or state['status']!='INSUFFICIENT_COVERAGE'
            or tuple(p['concept'] for p in state['profiles'])!=pair
            or any(not public_question('O que é '+term+'?') for term in pair)):
        return state,receipt,[]
    targets=[p['concept'] for p in state['profiles']
             if p['status']=='NO_USABLE_CANDIDATES'
             and p['negative_count']==0 and p['qualified_count']==0]
    if not targets:return state,receipt,[]
    sources=[]
    receipt['status']='INCOMPLETE'
    for term in targets[:MAX_LOOKUPS]:
        if not active():return state,{**receipt,'status':'CONTEXT_CHANGED'},[]
        # Reuse the existing public archive first. A raw archived source
        # may not have usable relations; do not repeatedly search for it.
        cached=index.public_sources(term)
        if len(cached)>1:
            receipt['attempts'].append({'concept':term,'status':'AMBIGUOUS_ARCHIVE'})
            continue
        if cached:
            source=cached[0]
            # Archived redirects lack the original resolution proof here.
            if not valid_public_record(source) or canonical(source['title'])!=term:
                receipt['attempts'].append({'concept':term,'status':'IDENTITY_UNRESOLVED'})
                continue
            origin='ARCHIVE'
        else:
            emit('gap_lookup','Consultando fonte pública para a lacuna: '+term+'.')
            row=lookup(term)
            if not active():return state,{**receipt,'status':'CONTEXT_CHANGED'},[]
            source=select_article(term,row.get('sources',[])) if row.get('status')=='SOURCES_FOUND' else None
            if not valid_public_record(source):
                receipt['attempts'].append({'concept':term,'status':'SOURCE_UNAVAILABLE_OR_AMBIGUOUS'})
                continue
            origin='LOOKUP'
        candidates,_=source_candidates([source],'candidate:mcoa-d2')
        if not active():return state,{**receipt,'status':'CONTEXT_CHANGED'},[]
        added=store(source,candidates)
        if type(added) is not int or added<0:
            receipt['attempts'].append({'concept':term,'status':'STORE_UNAVAILABLE'})
            continue
        receipt['units_added']+=added
        receipt['attempts'].append({'concept':term,'status':'SOURCE_ARCHIVED',
                                    'origin':origin,'literal_candidates':len(candidates),'added':added})
        sources.append(source)
        if not active():return state,{**receipt,'status':'CONTEXT_CHANGED'},[]
        # Re-evaluate after each actual admission; stop if a path appears.
        state=evaluate(index,scope,*pair,check,emit)
        receipt['reevaluated']=True
        if not active():return state,{**receipt,'status':'CONTEXT_CHANGED'},[]
        if state['association']:
            return state,{**receipt,'status':'CONNECTION_CANDIDATES'},sources
        if state['status']=='BLOCKED_EVIDENCE':break
    return state,receipt,sources


def incomplete_reply(sources):
    lines=['Não encontrei uma conexão conceitual suficientemente sustentada. A investigação não comprova que a relação não exista.']
    for source in sources:
        lines.append('Trecho parcial de ['+escaped(source['title'])+']('+source['url']+'): '+escaped(source['extract'][:400]))
    lines.append('Nenhuma relação nova foi apresentada como fato verificado.')
    return '\n\n'.join(lines)
