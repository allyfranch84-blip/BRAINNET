"""Bounded experimental retrieval over admitted, source-validated derivatives."""
import re
from time import monotonic
import sqlite3
import numpy as np
from wave_source_memory import CODEC

ROLES=frozenset(('subject','predicate','object','polarity','modality'))


def _cosine(a,b):
    a,b=np.asarray(a,dtype=np.complex128),np.asarray(b,dtype=np.complex128)
    den=float(np.linalg.norm(a)*np.linalg.norm(b))
    if not np.isfinite(den) or den<=0:
        raise ValueError('INVALID_VECTOR')
    return float(np.clip(np.vdot(a,b).real/den,-1,1))


def _words(s):
    return set(re.findall(r'\w+',s.casefold()))


def search(memory,scope,*,roles=None,text=None,limit=5,max_candidates=32,seconds=2.,batch_probe=None):
    roles={} if roles is None else roles
    if (not isinstance(roles,dict) or len(roles)>len(ROLES) or any(k not in ROLES or
            not isinstance(v,str) or not v.strip() or len(v)>256 or any(ord(c)<32 for c in v) for k,v in roles.items())
            or (text is not None and (not isinstance(text,str) or not 1<=len(text)<=256 or not _words(text)))
            or (not roles and text is None) or type(limit) is not int or type(max_candidates) is not int
            or not 1<=limit<=min(10,max_candidates) or not 1<=max_candidates<=64
            or type(seconds) not in (int,float) or not .05<=seconds<=10.):
        raise ValueError('INVALID_QUERY')
    if memory.scope_allowed(scope) is not True:
        raise PermissionError('SCOPE_UNAVAILABLE')
    started=monotonic(); deadline=started+seconds
    e=memory.engine
    if e.dim!=memory.dim:
        raise ValueError('DIMENSION_CHANGED')
    q_role=e.bundle([e.bind(e.generate_vector('waves:role:'+k),e.generate_vector('waves:value:'+v))
                     for k,v in sorted(roles.items())]) if roles else None
    q_text=e.text_to_hypervector(text) if text is not None else None
    for q in (q_role,q_text):
        if q is not None and (np.shape(q)!=(memory.dim,) or not np.isfinite(q).all()):
            raise ValueError('INVALID_QUERY_VECTOR')
    prefix=f'moac:{CODEC}:{memory.dim}:'
    page=memory.catalog.scan_prefix(scope,prefix,limit=max_candidates)
    scores=[]; invalid=0; examined=0; timed_out=False
    probe_rows=[]; probe_scores=[]
    probe_queries=[q for q in (q_role,q_text) if q is not None]
    for reference in page['references']:
        if monotonic()>=deadline:
            timed_out=True; break
        examined+=1
        uid=reference[len(prefix):]
        try:
            unit=memory._read(scope,uid)
            a=memory.get(scope,uid)
            if memory._read(scope,uid)!=unit:
                raise ValueError('SOURCE_CHANGED')
            rc=_cosine(q_role,a[0]) if q_role is not None else None
            tc=_cosine(q_text,a[1]) if q_text is not None else None
            exact=sum(unit['roles'].get(k)==v for k,v in roles.items())/len(roles) if roles else None
            lexical=len(_words(text)&_words(unit['excerpt']))/len(_words(text)) if text is not None else None
            score=float(np.mean([x for x in (rc,tc) if x is not None]))
            baseline=float(np.mean([x for x in (exact,lexical) if x is not None]))
            scores.append(({'unit_id':uid,'source_id':unit['source_id'],'similarity':score,
                            'role_cosine':rc,'text_cosine':tc,'exact_role_fraction':exact,
                            'lexical_fraction':lexical,'baseline_score':baseline},unit))
            if batch_probe is not None and len(probe_rows)<8:
                probe_rows.append(np.stack([a[i] for i,q in enumerate((q_role,q_text)) if q is not None]))
                probe_scores.append([x for x in (rc,tc) if x is not None])
        except PermissionError:
            raise
        except (ValueError,KeyError,OSError,sqlite3.Error):
            invalid+=1
    ranked=sorted(scores,key=lambda p:(-p[0]['similarity'],p[0]['unit_id']))[:limit]
    baseline=sorted(scores,key=lambda p:(-p[0]['baseline_score'],p[0]['unit_id']))[:limit]
    probe_receipt=None
    if batch_probe is not None and probe_rows and monotonic()<deadline:
        try:
            probe_receipt=batch_probe.compare(probe_queries,probe_rows,probe_scores)
        except Exception:
            probe_receipt={'status':'UNAVAILABLE','production_result_changed':False}
    # Do not expose a selected source that disappeared or changed during ranking.
    for item,unit in ranked+baseline:
        if memory._read(scope,item['unit_id'])!=unit:
            raise ValueError('SOURCE_CHANGED')
    if memory.scope_allowed(scope) is not True:
        raise PermissionError('SCOPE_UNAVAILABLE')
    timed_out=timed_out or monotonic()>=deadline
    incomplete=page['truncated'] or timed_out or invalid>0
    return {'schema':'waves.associative_search.v1','status':'INCOMPLETE' if incomplete else 'CANDIDATES' if ranked else 'NO_MATCH',
            'ranked':[p[0] for p in ranked],'baseline':[p[0]['unit_id'] for p in baseline],
            'examined':examined,'eligible':len(scores),'invalid':invalid,'truncated':page['truncated'],
            'deadline_reached':timed_out,'batch_probe':probe_receipt,'elapsed_ms':(monotonic()-started)*1000,
            'identity_verified':False,'facts_verified':False,'action_authorized':False}
