"""Ephemeral exact evidence receipt of the existing response route.

No text, private excerpts, new retrieval, inferred identities or durable
activity store. A selected response premise is not a verified fact.
"""
from threading import Lock
from time import monotonic
import re
from moac_conceptual_memory import PUBLIC_SCOPE

TTL=45.
MAX_REFS=12
HEX=re.compile(r'[0-9a-f]{64}')


def selected_units(result,scope):
    """Only structured receipts of the routes actually selected for reply."""
    if not isinstance(result,dict) or result.get('status')!='CONVERSATION':return []
    path=(result.get('chat_vehicle') or {}).get('path')
    if path=='CONCEPT_ACQUISITION_RECALL':
        rows=(result.get('concept_recall') or {}).get('edges',[])
    elif path in ('CONCEPT_INTEGRATED_ASSOCIATION','MCOA_GAP_RESEARCH'):
        rows=[e for p in (result.get('concept_association') or {}).get('paths',[])[:3]
              for e in p.get('edges',[])[:2] if e.get('kind')=='relation']
    elif path=='WAVES_ROLE_ANALOGY':
        review=result.get('wave_review') or {}
        if review.get('status')!='REVIEW_READY' or review.get('literal_revalidated')!=4:return []
        rows=review.get('premises',[])
    else:return []
    refs=[]
    for row in rows[:MAX_REFS]:
        space,uid=row.get('scope'),row.get('unit_id')
        if space not in (scope,PUBLIC_SCOPE) or not isinstance(uid,str) or not HEX.fullmatch(uid):continue
        ref={'scope':space,'unit_id':uid,'state':'RESPONSE_PREMISE'}
        if ref not in refs:refs.append(ref)
    return refs


class ConceptActivity:
    def __init__(self,clock=monotonic):
        self._clock=clock
        self._lock=Lock()
        self._task=None
        self._scope=None
        self._row=None

    def begin(self,task,scope):
        with self._lock:
            self._task=task;self._scope=scope;self._row=None

    def complete(self,task,scope,result,*,finished):
        with self._lock:
            if task!=self._task or scope!=self._scope:return 0
            self._row=None
            if not finished or not isinstance(scope,str) or not scope or scope==PUBLIC_SCOPE:return 0
            refs=selected_units(result,scope)
            if refs:self._row=(self._clock(),refs)
            return len(refs)

    def snapshot(self,active,mode,available):
        empty=dict(schema='OC.map.1',status='NO_RECENT_PREMISES',refs=[],facts_verified=False)
        with self._lock:
            if active!=self._scope or not self._row or not available:return empty
            created,refs=self._row
            age=self._clock()-created
            if not 0<=age<TTL:return empty
            if mode=='semantic_public':refs=[r for r in refs if r['scope']==PUBLIC_SCOPE]
            elif mode=='active_chat':refs=[r for r in refs if r['scope']==active]
            elif mode!='archive':return empty
            if not refs:return empty
            return dict(empty,status='RECENT_RESPONSE_PREMISES',refs=[dict(r) for r in refs],
                        remaining_ms=max(0,int((TTL-age)*1000)))
