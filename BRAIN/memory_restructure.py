"""Bounded, non-destructive restructuring preview of existing H-MEM relations.

Only explicit document relations from the live conversation; no global sweep,
no memory writes, inference, sensors, background workers or new coordinator.
W7d structural composition is reused; proposals are not learned facts.
"""
from collections import defaultdict
from itertools import combinations
from time import monotonic

LIMITS={'reduced':(16,4,0.010),'normal':(48,12,0.025)}
MODES=('off','manual','auto')


def preferences(config):
    value=config.get('memory_restructure_mode')
    level=config.get('memory_restructure_level')
    return {'mode':value if value in MODES else 'off',
            'level':level if isinstance(level,str) and level in LIMITS else 'reduced'}


def receipt(status, **kw):
    return dict(schema='memory.restructure.v1',status=status,units=0,pairs_examined=0,
                candidate_count=0,proposals=[],partial_pairs=False,
                memory_written=False,facts_verified=False,identity_verified=False,
                action_authorized=False,**kw)


def review(index,scope,level,*,check,scope_allowed,clock=monotonic):
    from wave_hypothesis import propose
    from moac_conceptual_memory import PUBLIC_SCOPE,normalized
    if not isinstance(level,str) or level not in LIMITS or scope==PUBLIC_SCOPE or not scope_allowed(scope):
        return receipt('SCOPE_REJECTED')
    cap,pair_cap,seconds=LIMITS[level]
    start=clock()
    def guard():
        check()
        if not scope_allowed(scope):raise PermissionError('SCOPE_CHANGED')
        if clock()-start>=seconds:raise TimeoutError('REVIEW_SLICE')
    def finish(status,**values):
        out=receipt(status);out.update(values)
        out['elapsed_ms']=max(0.,clock()-start)*1000
        return out
    try:
        guard()
        rows=index.review_document_relations(scope,limit=cap,check=guard)
        if rows is None:return finish('WINDOW_LIMIT')
        if not rows:return finish('NO_EVIDENCE')
        groups=defaultdict(list)
        blocked=set()
        for row in rows:
            guard()
            roles=row['roles']
            s,p,o=(roles.get(k) for k in ('subject','predicate','object'))
            if any(not isinstance(v,str) or not v.strip() or normalized(v)!=v
                   for v in (s,p,o)):
                return finish('UNSUPPORTED_RELATION_FORMAT',units=len(rows))
            if roles.get('polarity','positive')!='positive' or roles.get('qualifier'):
                blocked.update((s,o));continue
            if s==o:continue
            for n,neighbor in ((s,o),(o,s)):
                groups[n].append(dict(node=n,neighbor=neighbor,kind='relation',role=p,
                    subject=s,object=o,source_id=row['source_id'],unit_id=row['unit_id'],
                    scope=scope,reference=row['reference'],label=row['label'],evidence=row['evidence']))
        # Focus only on concepts with at least two distinct predicate roles.
        names=sorted(n for n,edges in groups.items()
                     if n not in blocked and 2<=len(edges)<=16
                     and len({e['role'] for e in edges})>=2)
        count=0; candidates=[]; partial=any(len(edges)>16 for n,edges in groups.items() if n not in blocked)
        for a,b in combinations(names,2):
            guard()
            # No expensive composition for clearly incompatible signatures.
            roles=lambda n:{('out' if e['subject']==n else 'in',e['role']) for e in groups[n]}
            if len({p for _,p in roles(a)&roles(b)})<2:continue
            if count>=pair_cap:
                partial=True;break
            count+=1
            state=dict(schema='waves.scope_review.v1',objective='RELATE_CONCEPTS',
                status='REVIEW_WINDOW',profiles=[dict(concept=n,status='CANDIDATES',
                    edges=groups[n],negative_count=0,qualified_count=0) for n in (a,b)],
                facts_verified=False,identity_verified=False,action_authorized=False)
            result=propose(state,scope=scope,scope_allowed=scope_allowed,
                           check=guard,clock=clock)
            if result['status']=='PROPOSALS':
                candidates.extend(result['proposals'])
            elif result['status'] in ('INCOMPLETE','SCOPE_REJECTED','INVALID_REQUEST','BLOCKED_EVIDENCE'):
                partial=True
        guard()
        # Do not return or retain underlying excerpts/IDs of unrelated units.
        # Candidate references are task-private and may be inspected locally.
        return finish('PREVIEW_READY' if candidates else ('PARTIAL_REVIEW' if partial else 'NO_SUPPORTED_PATTERN'),
                      units=len(rows),pairs_examined=count,candidate_count=len(candidates),
                      proposals=candidates[:6],partial_pairs=partial or len(candidates)>6)
    except TimeoutError:
        return finish('TIME_LIMIT')
    except PermissionError:
        return finish('SCOPE_REJECTED')
