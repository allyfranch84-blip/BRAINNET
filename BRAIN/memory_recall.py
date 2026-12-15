"""Explicit read-only recall of legacy memory, with source identities.
No schema creation, access-count updates, model calls, or action dispatch.
Historical labels and routes are evidence of stored records, not live facts.
"""
from contextlib import closing
from pathlib import Path
import hashlib
import sqlite3
import time
import unicodedata

# Each tuple: database, table, identity, searchable label, time, optional count.
SOURCES=(
    ('experience_journal.db','verified_experiences','id','label','timestamp',None),
    ('hmem_memory.db','hmem_nodes','node_id','concept_label','timestamp',None),
    ('hmem_memory.db','hmem_schemas','schema_id','concept_label','last_updated','sample_count'),
    ('core1_pdag.db','pdag_nodes','context_key','intent','last_active','consecutive_successes'),
    ('core1_pdag.db','pdag_syntactic_routes','context_key','intent','last_active',None),
    ('core1_pdag.db','transitions','id',"app_name || ' | ' || COALESCE(intent,'')",'timestamp',None),
    ('long_context.db','long_context_state','doc_id','doc_id','updated_at','current_chunk'),
)

def historical_route_evidence(spec):
    """Describe stored evidence, without verifying any historical or live effect."""
    if not isinstance(spec,dict):
        return 'UNCONFIRMED'
    if spec.get('human_confirmed') is True or spec.get('evidence_source')=='HUMAN_CONFIRMATION':
        return 'HUMAN_ATTESTATION'
    steps=spec.get('passos')
    if isinstance(steps,list) and 1<=len(steps)<=100:
        def recorded(step):
            feedback=step.get('feedback') if isinstance(step,dict) else None
            if not isinstance(feedback,dict):
                return False
            ncd=feedback.get('ncd_real')
            hwnd=feedback.get('observed_hwnd')
            observed=feedback.get('lambda_obs')
            return (type(observed) is int and observed==1
                    and type(ncd) in (int,float) and .02<=ncd<=1.
                    and type(hwnd) is int and hwnd>0)
        if all(recorded(step) for step in steps):
            return 'RECORDED_STEP_FEEDBACK'
    return 'STORED_ROUTE_ONLY'


def _words(value):
    folded=''.join(c for c in unicodedata.normalize('NFKD',str(value).casefold()) if not unicodedata.combining(c))
    return set(''.join(c if c.isalnum() else ' ' for c in folded).split())

class _Interrupted(Exception):
    pass


def _stop_reason(deadline,budget):
    if budget is not None:
        try:
            if budget.check_active() is False:
                return 'CANCELLED_OR_EXPIRED'
        except Exception:
            return 'CANCELLED_OR_EXPIRED'
    return 'INCONCLUSIVE' if time.monotonic()>=deadline else None


def _guard(deadline,budget):
    reason=_stop_reason(deadline,budget)
    if reason:
        raise _Interrupted(reason)


def _deadline(seconds,budget):
    local=time.monotonic()+seconds
    return min(local,budget.deadline_monotonic) if budget is not None else local


def _open(path,deadline,budget=None):
    _guard(deadline,budget)
    conn=sqlite3.connect(path.resolve().as_uri()+'?mode=ro',uri=True,
                         timeout=min(.3,max(0.,deadline-time.monotonic())))
    try:
        conn.execute('PRAGMA query_only=ON')
        conn.set_progress_handler(lambda:int(_stop_reason(deadline,budget) is not None),1000)
        return conn
    except BaseException:
        conn.close()
        raise

def _grams(tokens):
    return {word[i:i+3] for word in tokens for i in range(len(word)-2)}

def _label_vector(engine,grams,guard=lambda:None):
    # A deliberately small associative lexical representation, not an embedding
    # of meaning. No shared token cache or retained matrix is allocated.
    import numpy as np
    total=np.zeros(engine.dim,dtype=np.complex64)
    for gram in sorted(grams):
        guard()
        total+=engine.generate_vector('recall:trigram:v1:'+gram)
    return np.exp(1j*np.angle(total)).astype(np.complex64)

def recall(directory,query,*,limit=12,seconds=3.0,engine=None,budget=None):
    try:
        return _recall(directory,query,limit=limit,seconds=seconds,engine=engine,budget=budget)
    except _Interrupted as exc:
        return {'status':str(exc),'matches':[],'sources':[],'candidate_count':0,
                'approximate_truncated':False,'search_truncated':True,'execution_authorized':False}


def _recall(directory,query,*,limit,seconds,engine,budget):
    if not isinstance(query,str) or not query.strip() or len(query)>200 or type(limit) is not int or not 1<=limit<=30:
        raise ValueError('Consulta inválida')
    tokens=_words(query)
    if not tokens:
        raise ValueError('Consulta sem termos')
    deadline=_deadline(seconds,budget)
    guard=lambda:_guard(deadline,budget)
    guard()
    results=[]; sources=[]
    qgrams=_grams(tokens)
    qvector=_label_vector(engine,qgrams,guard) if engine is not None and qgrams else None
    scores={}
    approximate_truncated=False
    search_truncated=False
    for name,table,key,label,stamp,count in SOURCES:
        guard()
        path=Path(directory)/name
        if not path.is_file():
            sources.append({'table':table,'status':'ABSENT'})
            continue
        try:
            with closing(_open(path,deadline,budget)) as conn:
                # Fixed allowlist of identifiers; never run SQL supplied by a user.
                rows=conn.execute(f'SELECT {key}, substr({label},1,240), {stamp}, {count or "NULL"} FROM {table} ORDER BY {stamp} DESC LIMIT 5001').fetchall()
            guard()
            # One sentinel row distinguishes an exact-size source from an
            # incomplete bounded scan. Never score or return the sentinel.
            capped=len(rows)>5000
            search_truncated |= capped
            rows=rows[:5000]
            for ref,text,ts,n in rows:
                guard()
                candidate=_words(text or '')
                overlap=len(tokens&candidate)
                score=overlap/len(tokens)
                similarity=None
                match='LEXICAL'
                if not overlap:
                    if qvector is None:
                        continue
                    grams=_grams(candidate)
                    if not grams & qgrams:
                        continue
                    guard()
                    cache_key=tuple(sorted(grams))
                    if cache_key not in scores:
                        import numpy as np
                        vec=_label_vector(engine,grams,guard)
                        scores[cache_key]=float(np.real(np.vdot(qvector,vec))/engine.dim)
                    similarity=scores[cache_key]
                    if similarity<0.10:
                        continue
                    match='FHRR_LEXICAL_CANDIDATE'
                results.append({'database':name,'table':table,'id':str(ref),'label':str(text),
                                'timestamp':ts,'count':n,'lexical_score':score,'fhrr_similarity':similarity,'match':match,
                                'historical_verification':'EFFECT_RECORDED' if table=='verified_experiences' else 'UNKNOWN','execution_authorized':False})
            sources.append({'table':table,'status':'READ','scanned':len(rows),'possibly_truncated':capped})
        except (sqlite3.Error,OSError) as exc:
            guard()
            sources.append({'table':table,'status':'UNAVAILABLE','error':type(exc).__name__})
    guard()
    results.sort(key=lambda r:(r['lexical_score'],r['fhrr_similarity'] or 0,r['timestamp'] or 0),reverse=True)
    # In hybrid mode, leave room for different concepts and sources rather
    # than returning twelve identical process labels.
    if engine is not None:
        selected=[]; groups={}
        for item in results:
            group=(item['table'],tuple(sorted(_words(item['label']))))
            if groups.get(group,0)>=3:
                continue
            groups[group]=groups.get(group,0)+1
            selected.append(item)
            if len(selected)>=limit:
                break
    else:
        selected=results[:limit]
    guard()
    return {'status':'OBSERVED' if any(s['status']=='READ' for s in sources) else 'UNAVAILABLE',
            'matches':selected,'sources':sources,'candidate_count':len(results),
            'approximate_truncated':approximate_truncated,'search_truncated':search_truncated,'execution_authorized':False}

def read_record(directory,table,record_id,*,seconds=2.0,budget=None):
    try:
        return _read_record(directory,table,record_id,seconds=seconds,budget=budget)
    except _Interrupted as exc:
        return {'status':str(exc),'execution_authorized':False}


def _read_record(directory,table,record_id,*,seconds,budget):
    """Read a single explicitly named record, with a bounded raw payload.
    Do not automatically add the returned payload to a motor/LLM prompt.
    """
    payloads={'verified_experiences':'payload_json','hmem_nodes':'payload_json','hmem_schemas':'payload_json',
              'pdag_nodes':'pipeline_spec','pdag_syntactic_routes':'pipeline_steps',
              'long_context_state':'cumulative_summary','transitions':'steps_json'}
    source=next((s for s in SOURCES if s[1]==table),None)
    if source is None or not isinstance(record_id,str) or not record_id or len(record_id)>256:
        raise ValueError('Fonte ou ID inválido')
    name,_,key,label,stamp,_=source
    deadline=_deadline(seconds,budget)
    _guard(deadline,budget)
    path=Path(directory)/name
    if not path.is_file():
        return {'status':'UNAVAILABLE','execution_authorized':False}
    route_columns=False
    try:
        with closing(_open(path,deadline,budget)) as conn:
            column=payloads[table]
            if table=='pdag_nodes':
                # Read the stored version and flags from the same snapshot as
                # the historical payload. Old schemas remain readable.
                conn.execute('BEGIN')
                columns={r[1] for r in conn.execute('PRAGMA table_info(pdag_nodes)')}
                route_columns={'version','is_active','teacher_verified','is_myelinated'}<=columns
                _guard(deadline,budget)
            extra=', version, is_active, teacher_verified, is_myelinated' if route_columns else ''
            if table=='verified_experiences':
                # Read the original receipt and its integrity fields in one
                # row, with bounded materialization even on damaged storage.
                extra=', substr(ghrr_blob,1,4097), length(ghrr_blob), ghrr_dim, substr(encoding,1,128), substr(checksum,1,65)'
            row=conn.execute(f'SELECT substr({label},1,240), {stamp}, substr({column},1,4000), length({column}){extra} FROM {table} WHERE {key}=?',(record_id,)).fetchone()
    except (sqlite3.Error,OSError):
        _guard(deadline,budget)
        return {'status':'UNAVAILABLE','execution_authorized':False}
    _guard(deadline,budget)
    if row is None:
        return {'status':'NOT_FOUND','execution_authorized':False}
    if table=='verified_experiences':
        from experience_journal import DIM, ENCODING
        payload, size, blob, blob_size, dim, encoding, checksum = row[2:9]
        valid=(isinstance(payload,str) and type(size) is int
               and 0<size<=4000 and len(payload)==size
               and isinstance(blob,bytes) and len(blob)==blob_size==DIM*16
               and type(dim) is int and dim==DIM and encoding==ENCODING
               and isinstance(checksum,str) and len(checksum)==64)
        if (not valid or hashlib.sha256(payload.encode('utf-8')+blob).hexdigest()!=checksum):
            return {'status':'INCONCLUSIVE','reason':'EXPERIENCE_INTEGRITY_UNCONFIRMED',
                    'execution_authorized':False}
    result={'status':'OBSERVED','table':table,'id':record_id,'label':row[0],
            'timestamp':row[1],'payload':row[2],'truncated':(row[3] or 0)>4000,
            'historical_verification':'EFFECT_RECORDED' if table=='verified_experiences' else 'UNKNOWN','execution_authorized':False}
    if table=='verified_experiences':
        result['integrity_checked']=True
        result['integrity_status']='CHECKSUM_MATCH'
    if table=='pdag_nodes':
        provenance={'status':'UNAVAILABLE','source_kind':'persisted_historical_record',
                    'source':record_id,'live_context_verified':False,'execution_authorized':False}
        if (route_columns and type(row[4]) is int and row[4]>=1
                and all(type(v) is int and v in (0,1) for v in row[5:8])):
            provenance.update(status='OBSERVED',route_version=row[4],
                              stored_is_active=bool(row[5]),stored_teacher_verified=bool(row[6]),
                              stored_is_myelinated=bool(row[7]),route_spec_sha256=None)
            # Never misrepresent a truncated payload as the full spec digest.
            if isinstance(row[2],str) and not result['truncated'] and len(row[2])==row[3]:
                provenance['route_spec_sha256']=hashlib.sha256(row[2].encode('utf-8')).hexdigest()
                import json
                try:
                    provenance['historical_evidence_kind']=historical_route_evidence(json.loads(row[2]))
                except (ValueError,TypeError,RecursionError):
                    provenance['historical_evidence_kind']='UNCONFIRMED'
        result['route_provenance']=provenance
    _guard(deadline,budget)
    return result



def public_wave_recall(source_path,packet_dir,engine,query,*,scope_available,budget=None,resources=None):
    """Supplement explicit historical recall with existing public BNWV packets.

    Read only, cooperative bound, no automatic admission or factual promotion.
    Public source validation and current conversation gate are independent of
    the approximate score. No packet catalog is created if missing.
    """
    empty={'status':'UNAVAILABLE','matches':[],'facts_verified':False,'execution_authorized':False}
    if not isinstance(query,str) or not query.strip() or len(query)>200:return empty
    if not callable(scope_available):return empty
    if isinstance(resources,dict) and resources.get('state') in ('HIGH_LOAD','CRITICAL'):
        return {**empty,'status':'RESOURCE_DEFERRED'}
    deadline=_deadline(.5,budget)
    def guard():
        _guard(deadline,budget)
        if scope_available() is not True:raise PermissionError('SCOPE_UNAVAILABLE')
    try:
        guard()
        from moac_conceptual_memory import PUBLIC_SCOPE
        from wave_packet_index import WavePacketIndex
        from wave_source_memory import SourceWaveMemory
        index=WavePacketIndex(packet_dir,read_only=True,cache_bytes=0)
        memory=SourceWaveMemory(source_path,engine,index,
                                scope_allowed=lambda s:s==PUBLIC_SCOPE and scope_available() is True)
        # Reuse source-bound direct Phase8 scoring. This is a bounded search
        # across a previously admitted catalog, not the ordinary answer path.
        remaining=deadline-time.monotonic()
        if remaining<.05:return {**empty,'status':'INCONCLUSIVE'}
        found=memory.search(PUBLIC_SCOPE,text=query,limit=5,max_candidates=8,
                            seconds=min(.25,remaining),quantized=True,check_active=guard)
        matches=[]
        for item in found['ranked']:
            guard()
            unit=memory._read(PUBLIC_SCOPE,item['unit_id'])
            if unit['source_kind']!='public' or unit['source_id']!=item['source_id']:
                continue
            # Require a lexical link as well as a score, not a naked nearest
            # neighbor. Original source remains available by its immutable ID.
            if not item.get('lexical_fraction'):continue
            roles=unit['roles']
            matches.append({'unit_id':item['unit_id'],'source_id':unit['source_id'],
                'subject':roles['subject'],'predicate':roles['predicate'],'object':roles['object'],
                'similarity':item['similarity'],'facts_verified':False,'execution_authorized':False})
        guard()
        return {**empty,'status':'INCOMPLETE' if found['status']=='INCOMPLETE' else 'CANDIDATES' if matches else 'NO_MATCH',
                'matches':matches,'examined':found['examined'],'quantized_search':found['quantized_search']}
    except _Interrupted as exc:return {**empty,'status':str(exc)}
    except PermissionError:return {**empty,'status':'SCOPE_UNAVAILABLE'}
    except (OSError,ValueError,TypeError,KeyError,AttributeError,sqlite3.Error):return empty
