"""D2.2: bounded strategy selection using the existing D1 evidence state.

No new coordinator, database, inference or action authority. Trusted host
owns permission for public lookup and the live conversation/task guard.
"""
import sqlite3
from concept_association import evaluate
from conversation_policy import public_question, independent_question
from moac_public_study import relation_topics, escaped
from moac_semantic import canonical, valid_public_record, source_candidates
from research_sources import select_article

MAX_LOOKUPS=2
MAX_ATTEMPTS=2


def select_strategy(state):
    """Choose an operation from observed gaps, not from generated prose."""
    profiles=state['profiles']
    if state['association']:
        return 'REUSE_CONNECTION',[]
    if state['status']=='BLOCKED_EVIDENCE':
        if any(p['status']=='AMBIGUOUS_SOURCE' for p in profiles):
            return 'STOP_IDENTITY_AMBIGUOUS',[]
        return 'STOP_TRUNCATED',[]
    if state['status'] not in ('INSUFFICIENT_COVERAGE','NO_CONNECTION'):
        return 'NOT_ELIGIBLE',[]
    if any(p['negative_count']!=0 or p['qualified_count']!=0 for p in profiles):
        return 'STOP_EVIDENCE_REVIEW',[]
    if state['status']=='INSUFFICIENT_COVERAGE':
        return 'ACQUIRE_MISSING',[p['concept'] for p in profiles if p['status']=='NO_USABLE_CANDIDATES']
    return 'REEXTRACT_ARCHIVE',[p['concept'] for p in profiles]


def resolve_gaps(question,state,index,scope,*,lookup,store,live,check,emit):
    receipt={'status':'NOT_ELIGIBLE','attempts':[],'units_added':0,
             'reevaluated':False,'facts_verified':False,'action_authorized':False,
             'strategies':[],'lookup_count':0,'stop_reason':None}
    def active():
        check()
        return live() is True
    def changed():
        return state,{**receipt,'status':'CONTEXT_CHANGED'},[]
    pair=relation_topics(question)
    if (state.get('schema')!='mcoa.association.v1' or len(pair)!=2
            or tuple(p['concept'] for p in state['profiles'])!=pair
            or not independent_question(question)
            or any(not public_question('O que é '+term+'?') for term in pair)):
        return state,receipt,[]
    sources=[];attempted=set()
    for _ in range(MAX_ATTEMPTS+1):
        if not active():return changed()
        strategy,targets=select_strategy(state)
        if not receipt['strategies'] or receipt['strategies'][-1]!=strategy:
            receipt['strategies'].append(strategy)
        if strategy=='REUSE_CONNECTION':
            return state,{**receipt,'status':'CONNECTION_CANDIDATES'},sources
        if strategy=='NOT_ELIGIBLE':return state,receipt,sources
        receipt['status']='INCOMPLETE'
        if strategy.startswith('STOP_'):
            receipt['stop_reason']=strategy
            break
        remaining=[term for term in targets if term not in attempted]
        if len(attempted)>=MAX_ATTEMPTS or not remaining:
            receipt['stop_reason']='ATTEMPTS_EXHAUSTED'
            break
        term=remaining[0];attempted.add(term)
        attempt={'concept':term,'strategy':strategy}
        receipt['attempts'].append(attempt)
        try:
            cached=index.public_sources(term,strict=True)
            if not active():return changed()
            if len(cached)>1:
                attempt['status']='AMBIGUOUS_ARCHIVE'
                receipt['stop_reason']='STOP_IDENTITY_AMBIGUOUS'
                break
            if cached:
                source=cached[0]
                if not valid_public_record(source) or canonical(source['title'])!=term:
                    attempt['status']='IDENTITY_UNRESOLVED'
                    receipt['stop_reason']='STOP_IDENTITY_AMBIGUOUS'
                    break
                origin='ARCHIVE'
            elif strategy=='REEXTRACT_ARCHIVE':
                attempt['status']='NO_ARCHIVED_SOURCE'
                continue
            else:
                if receipt['lookup_count']>=MAX_LOOKUPS:
                    attempt['status']='LOOKUP_LIMIT'
                    break
                emit('gap_lookup','Consultando fonte pública para a lacuna: '+term+'.')
                if not active():return changed()
                receipt['lookup_count']+=1
                row=lookup(term)
                if not active():return changed()
                source=select_article(term,row.get('sources',[])) if row.get('status')=='SOURCES_FOUND' else None
                if not valid_public_record(source):
                    attempt['status']='SOURCE_UNAVAILABLE_OR_AMBIGUOUS'
                    if row.get('status')=='SOURCE_IDENTITY_UNCONFIRMED':
                        receipt['stop_reason']='STOP_IDENTITY_AMBIGUOUS'
                        break
                    continue
                origin='LOOKUP'
            candidates,_=source_candidates([source],'candidate:mcoa-d2')
            if not active():return changed()
            attempt.update(origin=origin,literal_candidates=len(candidates))
            if origin=='ARCHIVE' and not candidates:
                attempt['status']='NO_EXTRACTABLE_RELATIONS'
                sources.append(source)
                continue
            added=store(source,candidates)
            if type(added) is not int or added<0:
                attempt['status']='STORE_UNAVAILABLE'
                continue
            receipt['units_added']+=added
            attempt.update(status='SOURCE_ARCHIVED',added=added)
            sources.append(source)
            if not active():return changed()
            state=evaluate(index,scope,*pair,check,emit)
            receipt['reevaluated']=True
            if not active():return changed()
        except (OSError,sqlite3.Error,ValueError,TypeError,KeyError):
            if not active():return changed()
            attempt['status']='OPERATION_ERROR'
            receipt['stop_reason']='OPERATION_ERROR'
            break
    return state,receipt,sources


def incomplete_reply(sources,receipt=None):
    reason=(receipt or {}).get('stop_reason')
    messages={'STOP_IDENTITY_AMBIGUOUS':'A identidade de uma das fontes está ambígua. Especifique o sentido pretendido antes de associá-la.',
              'STOP_TRUNCATED':'A recuperação atingiu um limite. Não posso concluir com uma vizinhança incompleta; delimite o assunto.',
              'STOP_EVIDENCE_REVIEW':'Há relações negativas ou qualificadas que precisam de revisão. As contagens não demonstram contradição por si só.',
              'OPERATION_ERROR':'Uma operação de recuperação ou armazenamento falhou. O resultado permanece incompleto.'}
    lines=[messages.get(reason,'Não encontrei uma conexão conceitual suficientemente sustentada. A investigação não comprova que a relação não exista.')]
    for source in sources:
        lines.append('Trecho parcial de ['+escaped(source['title'])+']('+source['url']+'): '+escaped(source['extract'][:400]))
    lines.append('Nenhuma relação nova foi apresentada como fato verificado.')
    return '\n\n'.join(lines)
