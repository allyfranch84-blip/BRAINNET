"""Read-only shared episode views; no new identities, persistence or authority."""
from contextlib import closing
from pathlib import Path
import sqlite3
import time


def skill_references(db_path, concept_id, *, limit=8):
    """Persisted exact concept-to-route links, not live operational eligibility."""
    if not isinstance(concept_id, str) or not concept_id or len(concept_id)>256 or type(limit) is not int or not 1<=limit<=16:
        raise ValueError('INVALID_SKILL_QUERY')
    path = Path(db_path)
    if not path.is_file():
        return {'status':'UNAVAILABLE','references':[]}
    try:
        with closing(sqlite3.connect(path.resolve().as_uri()+'?mode=ro', uri=True, timeout=.3)) as con:
            con.execute('PRAGMA query_only=ON')
            deadline=time.monotonic()+.5
            con.set_progress_handler(lambda:int(time.monotonic()>=deadline),1000)
            rows=con.execute('''SELECT n.context_key,n.version,n.teacher_verified,n.is_myelinated
                FROM concept_skill_routes l JOIN concepts c ON c.id=l.concept_id
                JOIN pdag_nodes n ON n.context_key=l.route_key
                WHERE c.id=? AND n.is_active=1 AND n.is_myelinated=1 AND n.teacher_verified=1
                ORDER BY n.context_key LIMIT ?''',(concept_id,limit+1)).fetchall()
    except (sqlite3.Error,OSError):
        return {'status':'UNAVAILABLE','references':[]}
    if len(rows)>limit:
        return {'status':'TRUNCATED','references':[]}
    return {'status':'CANDIDATES' if rows else 'NO_MATCH','references':[
        {'route_key':key,'version':version,'stored_teacher_verified':bool(teacher),
         'stored_myelinated':bool(myelin),'context_revalidation_required':True,'execution_authorized':False}
        for key,version,teacher,myelin in rows]}


def recall_shared_episode(memory, scope, cues, *, pdag=None, skill_concept=None, limit=8, render_visual=False, expand_label_anchors=False):
    """Host-scoped HMEM + MOAC + explicitly nominated procedural candidates.

    An exact normalized role is a retrieval anchor, not resolved identity.
    A global skill nomination is a caller proposal, never a verified mapping.
    """
    from episode_reconstruction import recover_episode, _normalize
    if type(limit) is not int or not 1<=limit<=16:
        raise ValueError('INVALID_LIMIT')
    episode=recover_episode(memory,scope,cues,limit=limit,include_views=True,render_visual=render_visual)
    result={'schema':'waves.shared_episode.v1','status':episode['status'],'episode':episode,
            'related':{'status':'NOT_REQUESTED','references':[]},
            'procedural':{'status':'NOT_REQUESTED','references':[]},
            'identity_verified':False,'facts_verified':False,'execution_authorized':False}
    if episode['status']!='RECALLED_PROPOSALS':
        return result
    if episode['multimodal']['conceptual']['status']=='CONFLICTING_PROPOSALS':
        result['related']['status']=result['procedural']['status']='CONFLICTING_PROPOSALS'
        return result
    anchors=list(dict.fromkeys((role,_normalize(value)) for role,value in cues if role in ('subject','object')))
    explicit_anchors=tuple(anchors)
    if expand_label_anchors is True:
        from wave_supramodal_anchor import derive_anchors
        derived, status=derive_anchors(episode,cues)
        anchors=list(dict.fromkeys((*anchors,*derived)))
        result['supramodal']={'status':status,'derived_anchors':len(derived),
                              'identity_verified':False,'facts_verified':False,
                              'execution_authorized':False}
    seen={r['unit_id'] for r in episode['conceptual']}
    refs=[]
    try:
        for role,value in anchors:
            receipt=memory.recall_concept(scope,value,role=role,limit=limit)
            if receipt['scope']!=scope or receipt['role']!=role or receipt['value']!=value:
                raise ValueError('RECALL_CONTEXT_MISMATCH')
            if receipt['status']=='TRUNCATED' or receipt['truncated']:
                result['related']={'status':'TRUNCATED','references':[]}
                break
            rows=receipt['candidates']
            if len(rows)>limit or receipt['status']!=('CANDIDATES' if rows else 'NO_MATCH'):
                raise ValueError('INVALID_RECEIPT')
            for row in rows:
                if row['scope']!=scope or _normalize(row['roles'].get(role,''))!=value or not row['evidence']:
                    raise ValueError('EVIDENCE_MISMATCH')
                if row['unit_id'] in seen or row['reference'].startswith('episode:'):
                    continue
                seen.add(row['unit_id'])
                refs.append({'unit_id':row['unit_id'],'source_id':row['source_id'],'reference':row['reference'],
                             'anchor':{'role':role,'value':value},'status':'RELATED_PROPOSAL','facts_verified':False})
        else:
            result['related']={'status':'CANDIDATES' if refs else 'NO_MATCH' if anchors else 'NO_CANONICAL_CUE','references':refs}
    except Exception:
        result['related']={'status':'UNAVAILABLE','references':[]}
    if skill_concept is not None:
        # Do not infer a global concept from a label or from an FHRR score.
        if not isinstance(skill_concept,str) or not skill_concept or len(skill_concept)>256 or _normalize(skill_concept)!=skill_concept or not any(value==skill_concept for _,value in explicit_anchors):
            result['procedural']['status']='EXPLICIT_CANONICAL_ANCHOR_REQUIRED'
        elif pdag is None:
            result['procedural']['status']='UNAVAILABLE'
        elif result['related']['status'] in ('UNAVAILABLE','TRUNCATED'):
            result['procedural']['status']='INCOMPLETE_EVIDENCE'
        else:
            try:
                result['procedural']=skill_references(pdag.db_path,skill_concept,limit=limit)
                result['procedural']['mapping_status']='HOST_NOMINATION_UNVERIFIED'
            except Exception:
                result['procedural']={'status':'UNAVAILABLE','references':[]}
    return result
