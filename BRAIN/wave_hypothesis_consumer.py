"""W7e.1: consume one W7d proposal in the existing relational response.

D1 is the source of the task-local profiles. Exact W7d ranking is primary;
FHRR, if requested, remains shadow. No new coordinator, lookup, memory
write, LLM call or action. Literal revalidation is NOT fact verification.
"""
from time import monotonic
from moac_conceptual_memory import PUBLIC_SCOPE
from moac_semantic import PUBLIC_URL,public_value_kind,PUBLIC_QUALIFIED
from moac_public_study import escaped
from wave_hypothesis import propose

class _ScopeChanged(Exception):pass
class _ReviewLimit(Exception):pass

def review(index,state,scope,*,live,check,engine=None,auxiliary=None,clock=monotonic):
    started=clock()
    def result(status,**kw):
        return dict(schema='waves.review.v1',status=status,
                    elapsed_ms=max(0.,clock()-started)*1000,
                    facts_verified=False,identity_verified=False,action_authorized=False,
                    **kw)
    if not getattr(index,'read_only',False):return result('READ_ONLY_REQUIRED')
    if (not isinstance(state,dict) or state.get('schema')!='mcoa.association.v1'
            or state.get('status')!='NO_CONNECTION' or state.get('association') is not None):
        return result('NOT_ELIGIBLE')
    def guard():
        check()
        if not live():raise _ScopeChanged()
        if clock()-started>=.075:raise _ReviewLimit()
    def allowed(space):
        return space in (scope,PUBLIC_SCOPE) and live()
    try:
        guard()
        out=propose(state,scope=scope,scope_allowed=allowed,check=guard,
                    engine=engine,auxiliary=auxiliary,clock=clock)
        guard()
        if out['status']!='PROPOSALS':return result(out['status'])
        p=out['proposals'][0]
        original={(e['scope'],e['unit_id']):e for profile in state['profiles']
                  for e in profile['edges'] if e['kind']=='relation'}
        lines=['**Hipótese de analogia estrutural — não uma relação comprovada**',
               'Não recuperei uma ligação direta nem um vizinho comum. Encontrei uma correspondência de papéis entre '+escaped(p['concepts'][0])+' e '+escaped(p['concepts'][1])+'.']
        refs=[]
        for match in p['correspondences']:
            guard()
            lines.append('**Papel: '+escaped(match['predicate'])+' ('+('saída' if match['direction']=='out' else 'entrada')+')**')
            for ref in match['premises']:
                guard()
                row=original.get((ref['scope'],ref['unit_id']))
                if not row or not allowed(ref['scope']) or any(row.get(k)!=ref[k]
                       for k in ('subject','object','role','source_id','reference')):
                    return result('STALE_EVIDENCE')
                span=row['evidence']
                if len(span)>600:return result('EVIDENCE_WINDOW_LIMIT')
                if row['scope']==PUBLIC_SCOPE and (not PUBLIC_URL.fullmatch(row['reference'])
                        or public_value_kind(row['role'],row['object'])=='description'
                        or PUBLIC_QUALIFIED.search(span)):
                    return result('BLOCKED_EVIDENCE')
                if index.evidence(ref['scope'],ref['unit_id'])!=span:
                    return result('STALE_EVIDENCE')
                label=escaped(row['label']) if row['scope']==PUBLIC_SCOPE else 'material desta conversa'
                if row['scope']==PUBLIC_SCOPE:label='['+label+']('+row['reference']+')'
                lines.append('- '+escaped(row['subject'])+' — '+escaped(row['role'])+' → '+escaped(row['object'])+': '+escaped(span)+' (fonte: '+label+').')
                refs.append(dict(scope=ref['scope'],unit_id=ref['unit_id']))
        guard()
        if len(refs)!=4 or len({(x['scope'],x['unit_id']) for x in refs})!=4:
            return result('INVALID_PREMISES')
        lines.extend(['**Próxima verificação:** comparar as identidades, as condições e os mecanismos dos dois papéis; procurar um caso em que uma das correspondências deixe de valer. Os trechos foram recuperados novamente, mas não verificam equivalência funcional.',
                      '*Nenhuma pesquisa, ação externa ou aprendizagem de um novo fato foi executada.*'])
        shadow=out.get('shadow_proposals') or []
        return result('REVIEW_READY',kind=p['kind'],candidate_count=out['candidate_count'],
                      premises=refs,literal_revalidated=4,comparison=out['comparison'],
                      shadow_same_top=(shadow[0]==p if shadow else None),
                      next_check='REVIEW_IDENTITIES_CONDITIONS_AND_COUNTEREXAMPLES',
                      next_check_executed=False,reply='\n\n'.join(lines))
    except _ScopeChanged:return result('SCOPE_REJECTED')
    except _ReviewLimit:return result('TIME_LIMIT')
