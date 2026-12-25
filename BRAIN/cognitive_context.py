"""Bounded multicontext working memory, with derived FHRR indices.

The original receipts remain authoritative. Vectors and application-purpose
hypotheses are retrieval aids only; nothing here authorizes physical actions.
No filesystem, native input, LLM, or background thread.
"""
from collections import deque
from copy import deepcopy
import threading
import time
import numpy as np

PURPOSES=frozenset(('communication','browser','graphics','text_editing','video','ai_chat'))
# Initial semantic priors, not observations of the active UI or learned skills.
APP_PRIORS={
    'whatsapp':('communication',), 'telegram':('communication',),
    'signal':('communication',), 'discord':('communication',),
    'thorium':('browser',), 'chrome':('browser',), 'msedge':('browser',),
    'firefox':('browser',), 'mspaint':('graphics',), 'notepad':('text_editing',),
    'krita':('graphics',), 'vlc':('video',), 'chatgpt':('ai_chat',),
}


def identity(window):
    try:
        hwnd,pid,birth=window['hwnd'],window['pid'],window['started']
        if type(hwnd) is not int or type(pid) is not int or hwnd<=0 or pid<=0 or type(birth) not in (float,int) or not np.isfinite(birth) or birth<=0:
            return None
        return (hwnd,pid,birth)
    except (TypeError,KeyError):
        return None


def app_name(window):
    return str(window.get('app','')).casefold().removesuffix('.exe')


def live_windows(snapshot):
    if snapshot.get('channels',{}).get('windows',{}).get('status') not in ('OBSERVED','PARTIAL'):
        return []
    return [w for w in snapshot.get('windows',[]) if not w.get('owned') and identity(w) is not None]


class CognitiveContext:
    def __init__(self, engine, *, capacity=50):
        if type(capacity) is not int or not 1<=capacity<=50:
            raise ValueError('invalid working-memory capacity')
        self.engine=engine
        self.capacity=capacity
        self._events=deque()
        self._lock=threading.RLock()
        self._sequence=0
        # One active objective/reference for this working-memory instance.
        # Not another DB, not a persistent fact, not reusable authorization.
        self._goal_focus=None
        # COG-02: bounded conversational receipts, scoped to this chat.
        # Raw source stays in the existing chat history, not another DB.
        self._working_turns=deque(maxlen=12)
        self._working_scope=None
        self._working_evictions=0
        self._working_anchor_evictions=0
        # Derived, scope-local score packets only; never another memory store.
        self._working_tq=None

    def remember_cognitive_turn(self, scope, task_id, source_row, result):
        """Keep evidence anchors, never executable plans or new authority."""
        import hashlib
        if not isinstance(scope,str) or not scope or not isinstance(source_row,dict):
            return False
        text=source_row.get('text')
        source_id=source_row.get('id')
        if not isinstance(text,str) or not isinstance(source_id,str) or not source_id or source_row.get('role')!='user':
            return False
        if text.lstrip().startswith('/') or len(text)>32000:
            return False
        digest=hashlib.sha256(text.encode('utf-8')).hexdigest()
        receipt=result.get('cog01')
        records=[]
        if isinstance(receipt,dict) and receipt.get('source_sha256')==digest and isinstance(receipt.get('records'),list):
            for entry in receipt['records'][:48]:
                if not isinstance(entry,dict):continue
                start,end=entry.get('start'),entry.get('end')
                quote=entry.get('quote')
                kind=entry.get('kind')
                if (type(start) is int and type(end) is int and 0<=start<end<=len(text)
                        and isinstance(quote,str) and len(quote)<=160 and text[start:end]==quote
                        and kind in ('objective','constraint','evidence','hypothesis','example','question','reference')):
                    records.append({'start':start,'end':end,'kind':kind})
        interpretation=result.get('intent_translation')
        effect=interpretation.get('effect') if isinstance(interpretation,dict) else None
        if effect not in ('observe','answer','explain','material','search','access','specialist','web_plan','no_action','uncertain'):
            effect=None
        status=result.get('status')
        definition_goal=None
        # Only a read-only semantic goal actually realized from attributed
        # relations may be reused; never cache generated answer text or actions.
        if effect=='explain' and result.get('dispatched') is False:
            from intent_translation import literal_span
            target=literal_span(text,interpretation.get('concept_target'))
            vehicle=result.get('vehicle')
            route=result.get('chat_vehicle') or {}
            scoped=result.get('concept_recall')
            supported=(route.get('path') in ('VEHICLE_MEMORY','VEHICLE_MEMORY_COMPOSED') and status=='VEHICLE_READY'
                       and isinstance(vehicle,dict) and vehicle.get('structural_verified') is True
                       and vehicle.get('origin')=='PUBLIC_SOURCE_UNVERIFIED' and bool(vehicle.get('evidence')))
            supported=supported or (route.get('path')=='CONCEPT_ACQUISITION_RECALL' and status=='CONVERSATION'
                       and isinstance(scoped,dict) and scoped.get('kind')=='definition' and bool(scoped.get('edges')))
            if target and supported:definition_goal=target
        row={'task_id':str(task_id),'source_id':source_id,'source_sha256':digest,
             'status':status[:60] if isinstance(status,str) else 'UNKNOWN',
             'effect_candidate':effect,'anchors':records,'at':time.monotonic(),
             'definition_goal':definition_goal,
             'facts_verified':False,'action_authorized':False}
        with self._lock:
            if self._working_scope is None:self._working_scope=scope
            if self._working_scope!=scope:return False
            if any(r['source_id']==source_id for r in self._working_turns):return False
            # Protect recent source-anchored turns against routine chatter.
            # This is bounded retention, not long-term consolidation.
            if len(self._working_turns)==self._working_turns.maxlen:
                anchored=sum(bool(r['anchors']) for r in self._working_turns)
                victim=next((r for r in self._working_turns if not r['anchors']),None)
                if anchored>=4 and row['anchors']:
                    victim=next(r for r in self._working_turns if r['anchors'])
                if victim is None:victim=self._working_turns[0]
                self._working_turns.remove(victim)
                self._working_evictions+=1
                self._working_anchor_evictions+=int(bool(victim['anchors']))
            self._working_turns.append(row)
        return True

    def recalled_definition_goal(self,scope,request,history):
        """Exact scoped intent reuse; current memory still supplies the claims."""
        import hashlib
        from intent_translation import literal_span
        if not isinstance(request,str) or len(request)>1800:return None
        digest=hashlib.sha256(request.encode('utf-8')).hexdigest()
        sources={r.get('id'):r.get('text') for r in history[-120:] if isinstance(r,dict) and r.get('role')=='user'}
        with self._lock:
            if self._working_scope!=scope:return None
            rows=[r for r in self._working_turns if r.get('source_sha256')==digest
                  and sources.get(r.get('source_id'))==request and r.get('definition_goal')]
            targets={r['definition_goal'] for r in rows}
        return literal_span(request,next(iter(targets))) if len(targets)==1 else None

    def working_stats(self, scope):
        with self._lock:
            if self._working_scope!=scope:
                return {'turns':0,'anchored_turns':0,'evictions':0,'anchor_evictions':0}
            return {'turns':len(self._working_turns),
                    'anchored_turns':sum(bool(r['anchors']) for r in self._working_turns),
                    'evictions':self._working_evictions,'anchor_evictions':self._working_anchor_evictions}

    def pending_working_anchors(self, scope):
        with self._lock:
            if self._working_scope!=scope:return []
            return deepcopy([r for r in self._working_turns if r['anchors']])

    def acknowledge_working_anchors(self, scope, source_ids):
        # Archive becomes authoritative for successfully bound sources.
        with self._lock:
            if self._working_scope!=scope:return
            bound=set(source_ids)
            self._working_turns=deque((r for r in self._working_turns if r['source_id'] not in bound),maxlen=12)

    def working_context(self, scope, history, request, *, archived=(), turboquant=None, auxiliary=None):
        """Retrieve literal evidence from current chat only. No replay."""
        import hashlib
        import re
        import unicodedata
        def words(text):
            s=''.join(c for c in unicodedata.normalize('NFKD',text.casefold()) if not unicodedata.combining(c))
            return {w for w in re.findall(r'\w+',s) if len(w)>=4}
        empty={'turns':[],'evidence':[],'facts_verified':False,'action_authorized':False,'objective_candidates':[]}
        if not isinstance(scope,str) or not isinstance(request,str):return empty
        with self._lock:
            if self._working_scope not in (None,scope):return empty
            rows=deepcopy(list(self._working_turns))
        sources={r.get('id'):r.get('text') for r in history[-120:]
                 if isinstance(r,dict) and r.get('role')=='user' and isinstance(r.get('id'),str) and isinstance(r.get('text'),str)}
        # Durable rows are resolved against the archive's current text, not
        # a truncated history projection. Never use archive data as authority.
        durable=[]
        for ordinal,(source,meta) in enumerate(archived[-32:],1):
            source_id=source['id']
            if any(r['source_id']==source_id for r in rows):continue
            sources[source_id]=source['text']
            durable.append({'source_id':source_id,'source_sha256':meta['source_sha256'],
                            'anchors':meta['anchors'],'status':'ARCHIVED_SOURCE',
                            'effect_candidate':None,'at':float(ordinal)-33.0})
        rows=durable+rows
        query=words(request)
        valid=[]
        for row in rows:
            source=sources.get(row['source_id'])
            if source is None or hashlib.sha256(source.encode('utf-8')).hexdigest()!=row['source_sha256']:continue
            valid.append((row,source,len(query & words(source))))
        if not valid:return empty
        # One most recent source, plus one older lexically relevant source.
        selected=[valid[-1]]
        older=[v for v in valid[:-1] if v[2]>0]
        tq_receipt=None
        if older:
            chosen=max(older,key=lambda v:(v[2],v[0]['at']))
            import os
            if turboquant is True:
                # Production uses the same cooperative resource/cancellation
                # gate as MOAC recall. No independent budget or worker.
                outcome=None
                if auxiliary is not None:
                    outcome=auxiliary.session().run(self._turboquant_older,scope,query,older,chosen,valid,words,slice_seconds=.025)
                if outcome is not None:
                    chosen,tq_receipt=outcome
                else:
                    tq_receipt={'status':'RESOURCE_GATE_FALLBACK','source_changed':False,
                                'action_authorized':False,'kv_replaced':False}
            elif turboquant is None and os.getenv('BRAINNET_TURBOQUANT_CONTEXT')=='1':
                # Preserve the explicit standalone laboratory API.
                chosen,tq_receipt=self._turboquant_older(scope,query,older,chosen,valid,words)
            selected.append(chosen)
        else:
            anchored=[v for v in valid[:-1] if v[0]['anchors']]
            if anchored:selected.append(anchored[-1])
        turns=[];evidence=[]
        for row,source,_ in selected:
            turns.append({'source_id':row['source_id'],'status':row['status'],
                          'effect_candidate':row['effect_candidate'],'user_excerpt':source[:180]})
            anchors=sorted(row['anchors'],key=lambda a:(len(query & words(source[a['start']:a['end']])),
                           a['kind'] in ('objective','constraint')),reverse=True)
            for anchor in anchors[:2]:
                evidence.append({'source_id':row['source_id'],**anchor,'quote':source[anchor['start']:anchor['end']]})
        return {**empty,'turns':turns,'evidence':evidence,
                **({'turboquant_context':tq_receipt} if tq_receipt is not None else {}),
                'objective_candidates':[{'source_id':e['source_id'],'quote':e['quote'],
                    'kind':e['kind'],'status':'HISTORICAL_UNCONFIRMED'} for e in evidence if e['kind'] in ('objective','constraint')]}

    def _turboquant_older(self,scope,query,older,baseline,valid,words,*,clock=time.perf_counter,slice_seconds=.15):
        """Compact tie-break cache for existing source-validated working memory.

        Lexical coverage and the latest source are not displaced. A proposed
        promotion requires an exact FHRR comparison to the baseline as well.
        Cooperative time bound; no LLM, no source writes, no factual promotion.
        """
        import hashlib
        from collections import OrderedDict
        started=clock()
        receipt={'status':'BASELINE','packets':0,'payload_bytes':0,'transform_bytes':0,
                 'equivalent_raw_payload_bytes':0,'cache_hits':0,'exact_checks':0,
                 'source_changed':False,'action_authorized':False,'kv_replaced':False}
        selected=baseline
        with self._lock:
            try:
                if self._working_scope not in (None,scope):
                    self._working_tq=None
                    return baseline,receipt
                if self._working_tq is not None and self._working_tq[0]!=scope:
                    self._working_tq=None
                ties=[v for v in older if v[2]==baseline[2]]
                live={(r['source_id'],r['source_sha256']) for r,_,_ in valid}
                if self._working_tq is not None:
                    _,codec,cache=self._working_tq
                    for key in list(cache):
                        if key[:2] not in live:del cache[key]
                if self.engine is None or not 2<=len(ties)<=4 or not 1<=len(query)<=8:
                    return baseline,receipt
                def guard():
                    if clock()-started>=slice_seconds:raise TimeoutError('TQ_CONTEXT_SLICE')
                guard()
                if self._working_tq is None:
                    from wave_adaptive_codec import TurboQuantFHRR
                    self._working_tq=(scope,TurboQuantFHRR(self.engine.dim),OrderedDict())
                _,codec,cache=self._working_tq
                if codec.dim!=self.engine.dim:
                    self._working_tq=None
                    return baseline,receipt
                def vector(terms):
                    total=np.zeros(codec.dim,dtype=np.complex64)
                    for term in sorted(terms):
                        guard()
                        v=np.asarray(self.engine.generate_vector('context:tq:term:'+term),dtype=np.complex64)
                        if v.shape!=total.shape or not np.isfinite(v).all() or not np.allclose(np.abs(v),1,atol=1e-4,rtol=0):
                            raise ValueError('INVALID_CONTEXT_PHASOR')
                        total+=v
                    if not terms or not np.any(np.abs(total)>1e-8):
                        raise ValueError('EMPTY_CONTEXT_PHASOR')
                    return np.exp(1j*np.angle(total)).astype(np.complex64)
                q=vector(query)
                prepared=codec.prepare_query(q)
                ranked=[]
                for item in ties:
                    guard()
                    row,source,_=item
                    # Prefer exact historical anchors; cap representation work.
                    snippets=[source[a['start']:a['end']] for a in row['anchors'][:2]]
                    terms=tuple(sorted(words(' '.join(snippets) if snippets else source[:512]))[:8])
                    key=(row['source_id'],row['source_sha256'],hashlib.sha256('\0'.join(terms).encode()).hexdigest())
                    if key in cache:
                        receipt['cache_hits']+=1
                        cache.move_to_end(key)
                    else:
                        packet=codec.pack(vector(terms))
                        while cache and (len(cache)>=8 or codec.transform_bytes+sum(map(len,cache.values()))+len(packet)>262144):
                            cache.popitem(last=False)
                        if codec.transform_bytes+len(packet)>262144:
                            raise ValueError('TQ_CONTEXT_CAPACITY')
                        cache[key]=packet
                    ranked.append((codec.score(cache[key],prepared),item,terms))
                guard()
                top=max(ranked,key=lambda x:(x[0],x[1][0]['at']))
                base=next(x for x in ranked if x[1] is baseline)
                receipt['status']='SCORED_BASELINE'
                # Approximate scores cannot by themselves change retrieval.
                if top[1] is not baseline and top[0]-base[0]>=.05:
                    proposed=float(np.vdot(q,vector(top[2])).real/codec.dim)
                    original=float(np.vdot(q,vector(base[2])).real/codec.dim)
                    receipt['exact_checks']=2
                    guard()
                    if proposed-original>=.05:
                        selected=top[1]
                        receipt['status']='VERIFIED_SCORE_PROMOTION'
                        receipt['source_changed']=True
            except (ValueError,TypeError,AttributeError,ArithmeticError,RuntimeError,TimeoutError):
                selected=baseline
                receipt['status']='BASELINE_FALLBACK'
            finally:
                if self._working_tq is not None and self._working_tq[0]==scope:
                    _,codec,cache=self._working_tq
                    receipt.update(packets=len(cache),payload_bytes=sum(map(len,cache.values())),
                                   transform_bytes=codec.transform_bytes,
                                   equivalent_raw_payload_bytes=len(cache)*codec.dim*8)
                receipt['elapsed_ms']=max(0.,clock()-started)*1000
        return selected,receipt

    def remember_goal(self, frame, *, scope, status, resource=None):
        from abstract_understanding import GoalFrame
        if not isinstance(frame,GoalFrame) or not isinstance(scope,str) or not scope:
            raise ValueError('GOAL_SCOPE')
        if status not in ('PENDING','VERIFIED_REFERENCE'):
            raise ValueError('GOAL_STATUS')
        if status=='VERIFIED_REFERENCE':
            if not isinstance(resource,dict) or not isinstance(resource.get('id'),str) or not resource['id'] or type(resource.get('revision')) is not int:
                raise ValueError('GOAL_RESOURCE')
        elif resource is not None:
            raise ValueError('PENDING_RESOURCE')
        with self._lock:
            self._goal_focus={'frame':frame,'scope':scope,'status':status,
                              'resource':deepcopy(resource),'at':time.monotonic()}

    def goal_focus(self, scope, *, resource_kind=None):
        with self._lock:
            row=self._goal_focus
            if row is None or row['scope']!=scope:
                return None
            if time.monotonic()-row['at']>300:
                self._goal_focus=None
                return None
            if resource_kind is not None and row['frame'].resource_kind!=resource_kind:
                return None
            return deepcopy(row)

    def goal_projection(self,scope):
        """A bounded projection of the existing typed goal, never authority.

        Do not expose slot values, note bodies, queries, resource IDs or an
        executable plan. A previous readback is not a current observation.
        """
        row=self.goal_focus(scope)
        if row is None:return None
        frame=row['frame']
        return {'resource_kind':frame.resource_kind,'operation':frame.operation,
                'status':row['status'],'missing':list(frame.missing),
                'postconditions':list(frame.postconditions),
                'origin':frame.origin,'requires_revalidation':True,
                'goal_verified':False,'action_authorized':False}

    def clear_goal_focus(self, scope):
        with self._lock:
            if self._goal_focus is not None and self._goal_focus['scope']==scope:
                self._goal_focus=None

    def _vector(self, fields):
        # Role binding keeps an action label distinct from a target label.
        # Direct vector generation avoids filling the global token/cleanup cache.
        parts=[]
        for role,value in fields.items():
            if value:
                parts.append(self.engine.generate_vector('context-role:'+role) *
                             self.engine.generate_vector('context-value:'+str(value)))
        return self.engine.bundle(parts)

    def record(self, task_id, steps, result, window=None):
        # Do not store chat text, reply text, native handles in the prompt, or
        # full images. Preserve only typed actions and observed result status.
        from motor_intent import validate_plan
        validate_plan({'status':'execute','steps':steps})
        status=result.get('status','UNKNOWN')
        key=identity(window)
        app=app_name(window) if key else ''
        record={'task_id':str(task_id),'window':key,'app':app,
                'steps':deepcopy(steps),'status':status,'at':time.monotonic(),
                'effect_verified':status=='EFFECT_VERIFIED',
                'goal_verified':False}
        # Each record is an operation receipt, not an assertion of task success.
        fields={'app':app,'actions':','.join(s['action'] for s in steps),
                'target':','.join(s.get('target','') for s in steps),
                'status':status}
        vector=self._vector(fields)
        with self._lock:
            self._sequence+=1
            record['sequence']=self._sequence
            self._events.append((record,vector))
            if len(self._events)>self.capacity:
                self._events.popleft()
        return record['sequence']

    def tree(self):
        """Root -> per-application-instance bundles -> exact receipt leaves."""
        with self._lock:
            grouped={}
            for record,vector in self._events:
                grouped.setdefault(record['window'],[]).append((record,vector))
            nodes=[]
            for key,items in grouped.items():
                vectors=[v for _,v in items]
                weights=[1.0+0.5*i/max(1,len(items)-1) for i in range(len(items))]
                summary=self.engine.bundle_weighted(vectors,weights)
                nodes.append({'window':key,'app':items[-1][0]['app'],
                              'count':len(items),'vector':summary})
            root=self.engine.bundle([n['vector']*self.engine.generate_vector('context-node:'+str(n['window'])) for n in nodes]) if nodes else None
            return {'root':root,'nodes':nodes}

    def prompt_context(self,snapshot):
        windows=live_windows(snapshot)
        live={identity(w):w for w in windows}
        with self._lock:
            recent=[]
            for record,_ in reversed(self._events):
                if record['window'] not in live:
                    continue
                # Do not revive targets from a prior failed or unconfirmed operation.
                # Include result status explicitly, never imply authorization.
                recent.append({'app':record['app'],'steps':deepcopy(record['steps']),
                               'status':record['status'],'effect_verified':record['effect_verified']})
                if len(recent)>=6:
                    break
        return {'recent_operations':recent,
                'purpose_hypotheses':{app_name(w):list(APP_PRIORS[app_name(w)]) for w in windows if app_name(w) in APP_PRIORS}}

    def planner_context(self,snapshot,text,selected=None):
        """Provide facts and a single relevant noun, never historical executable steps."""
        from intent_grounding import mentioned_apps, has_reference, canonical_app
        windows=live_windows(snapshot)
        live={identity(w):w for w in windows}
        data={'purpose_hypotheses':{app_name(w):list(APP_PRIORS[app_name(w)]) for w in windows if app_name(w) in APP_PRIORS}}
        # A locally matched full application name is an observation hint,
        # not a selected window or permission to act. Avoid feeding unrelated
        # running-app names to a small model when the target is unambiguous.
        from app_identity import named_window_candidate
        named=(named_window_candidate(text,windows)
               if snapshot.get('channels',{}).get('windows',{}).get('status')=='OBSERVED' else None)
        if named is not None:
            data['open_apps']=[named['app']]
            data['named_app_candidate']={'app':named['app'],'source':'OBSERVED_APP_NAME',
                                         'action_authorized':False}
            data['purpose_hypotheses']={k:v for k,v in data['purpose_hypotheses'].items()
                                       if k==app_name(named)}
        reference=None
        if has_reference(text):
            apps=mentioned_apps(text)
            eligible={k for k,w in live.items() if canonical_app(w.get('app')) in apps} if apps else {identity(selected)}
            with self._lock:
                latest={}
                for record,_ in reversed(self._events):
                    key=record['window']
                    if key in live and key in eligible and key not in latest:
                        latest[key]=record
                if len(latest)==1:
                    record=next(iter(latest.values()))
                    steps=record['steps']
                    if (record['effect_verified'] and len(steps)==1 and steps[0]['action']=='move_to'
                            and 0<=time.monotonic()-record['at']<=300):
                        reference={'app':record['app'],'target':steps[0]['target'],'source':'verified_cursor_location'}
        if reference:
            data['reference_candidate']=reference
        return data,reference

    def resolve_purpose(self,snapshot,purpose):
        if purpose not in PURPOSES:
            raise ValueError('unknown purpose')
        matches=[w for w in live_windows(snapshot) if purpose in APP_PRIORS.get(app_name(w),())]
        # A browser may host arbitrary web apps, so a process prior is never
        # sufficient evidence to send messages, submit forms, or play media.
        return {'status':'CANDIDATE' if len(matches)==1 else 'AMBIGUOUS' if matches else 'UNKNOWN',
                'purpose':purpose,'candidates':[{'app':app_name(w),'hwnd':w['hwnd'],
                    'pid':w['pid'],'source':'APP_PRIOR','ui_verified':False} for w in matches],
                'action_authorized':False}

    def describe(self,snapshot):
        live={identity(w) for w in live_windows(snapshot)}
        with self._lock:
            records=[deepcopy(r) for r,_ in self._events]
        stats=self.stats()
        lines=[f"Memória rápida: {stats['events']}/{self.capacity} recibos; {stats['contexts']} nós; {stats['dimensions']}D.",
               f"FHRR folhas: {stats['leaf_bytes']} bytes; persistência: não; autoridade: nenhuma."]
        for record in records[-12:]:
            state='janela atual' if record['window'] in live else 'histórico/sem vínculo atual'
            lines.append(f"{record['sequence']}. {record['app'] or 'global'} | {', '.join(s['action'] for s in record['steps'])} | {record['status']} | {state}")
        return '\n'.join(lines)

    def stats(self):
        with self._lock:
            return {'events':len(self._events),'contexts':len({r['window'] for r,_ in self._events}),
                    'dimensions':self.engine.dim,'leaf_bytes':sum(v.nbytes for _,v in self._events),
                    'capacity':self.capacity}


def shared_public_planning_memory(bridge, nominated, check=lambda: None):
    """Reuse R01 public recall only for already nominated concept subjects.

    No private scope, source text, new database, inference or authority.
    At most two existing subjects and four candidates per subject. The
    caller's current budget is checked before and after each lookup.
    An existing on-disk index can be read without initializing H-MEM.
    """
    import sqlite3
    from pathlib import Path
    from moac_conceptual_memory import ConceptualIndex, PUBLIC_SCOPE, normalized
    from moac_vehicle import VERBS
    memory = getattr(getattr(bridge, '_kernel', None), '_kiwix_hmem', None)
    receipt = {'status': 'NOT_INITIALIZED', 'candidates': [],
               'identity_verified': False, 'facts_verified': False,
               'action_authorized': False}
    # Reuse the same fixed store location as shared_public_entity_memory.
    # The minimum profile can consult an existing index without creating an
    # H-MEM engine, database, worker or migration.
    if memory is None:
        path = Path(__file__).resolve().with_name('hmem_memory.db')
        if not path.is_file():
            return receipt
        recall = ConceptualIndex(path, read_only=True).recall_evidenced
    else:
        recall = getattr(memory, 'recall_concept', None)
        if not callable(recall):
            receipt['status'] = 'UNAVAILABLE'
            return receipt
    subjects = []
    for proposal in nominated:
        subject = proposal.get('subject') if isinstance(proposal, dict) else None
        if isinstance(subject, str) and 0 < len(subject) <= 90:
            subject = normalized(subject)
            if subject and subject not in subjects:
                subjects.append(subject)
        if len(subjects) == 2:
            break
    if not subjects:
        receipt['status'] = 'NO_NOMINATED_SUBJECT'
        return receipt
    receipt['status'] = 'NO_MATCH'
    for subject in subjects:
        check()
        try:
            found = recall(PUBLIC_SCOPE, subject, role='subject',
                           limit=4, source_kind='public')
        except (OSError, sqlite3.Error, ValueError, KeyError, TypeError):
            check()
            receipt.update(status='UNAVAILABLE', candidates=[])
            return receipt
        check()
        if found.get('status') not in ('CANDIDATES', 'TRUNCATED', 'NO_MATCH'):
            receipt.update(status='UNAVAILABLE', candidates=[])
            return receipt
        if found['status'] == 'TRUNCATED':
            receipt['status'] = 'TRUNCATED'
        for row in found.get('candidates', ())[:4]:
            roles = row.get('roles', {})
            # The projected planning triples cannot express negation or
            # conditions. Never silently turn these into positive premises.
            if (row.get('scope') == PUBLIC_SCOPE and row.get('source_kind') == 'public'
                    and roles.get('subject') == subject
                    and (roles.get('polarity', 'positive') != 'positive'
                         or 'qualifier' in roles)):
                receipt.update(status='BLOCKED_EVIDENCE', candidates=[])
                return receipt
            predicate, obj = roles.get('predicate'), roles.get('object')
            if (row.get('scope') != PUBLIC_SCOPE or row.get('source_kind') != 'public'
                    or row.get('kind') != 'relation' or roles.get('subject') != subject
                    or not isinstance(predicate, str) or predicate not in VERBS
                    or not isinstance(obj, str) or not 0 < len(obj) <= 90
                    or not isinstance(row.get('unit_id'), str)
                    or row.get('facts_verified') is not False
                    or row.get('execution_authorized') is not False):
                continue
            receipt['candidates'].append({'subject': subject, 'predicate': predicate,
                'object': obj, 'evidence_id': row['unit_id'],
                'origin': 'PUBLIC_MEMORY_PROPOSAL', 'facts_verified': False,
                'identity_verified': False})
    if receipt['candidates'] and receipt['status'] != 'TRUNCATED':
        receipt['status'] = 'CANDIDATES'
    return receipt


def shared_public_entity_memory(bridge, request, check=lambda: None):
    """Nominate public source candidates without loading the H-MEM engine.

    This is the same database location used by the durable public adapter.
    No private conversation retrieval, source acquisition, or authority.
    """
    import sqlite3
    from pathlib import Path
    from moac_conceptual_memory import ConceptualIndex
    memory = getattr(getattr(bridge, '_kernel', None), '_kiwix_hmem', None)
    path = getattr(memory, 'db_path', None) if memory is not None else None
    if memory is not None and not path:
        return {'status': 'UNAVAILABLE', 'candidates': [], 'identity_verified': False,
                'facts_verified': False, 'action_authorized': False}
    check()
    try:
        index = ConceptualIndex(path or Path(__file__).resolve().with_name('hmem_memory.db'), read_only=True)
        result = index.public_entity_mentions(request)
    except (OSError, sqlite3.Error, ValueError, KeyError, TypeError):
        result = {'status': 'UNAVAILABLE', 'candidates': [], 'identity_verified': False,
                  'facts_verified': False, 'action_authorized': False}
    check()
    return result


def conversational_working_context(bridge, request, *, archive_reader=None, turboquant=None):
    memory=getattr(bridge,'_cognitive_context',None)
    scope=getattr(bridge,'_active_workspace_chat',None)
    empty={'turns':[],'evidence':[],'facts_verified':False,'action_authorized':False}
    if not isinstance(scope,str) or memory is None:return empty
    history=getattr(bridge,'_chat_history',None)
    if not isinstance(history,list):return empty
    try:
        import sqlite3
        if archive_reader is None:
            from workspace_chat_archive import working_sources
            archive_reader=working_sources
        try:
            archived=archive_reader(scope)
        except (ValueError,OSError,sqlite3.Error):
            archived=[]
        if turboquant is None:
            result=memory.working_context(scope,list(history),request,archived=archived)
        else:
            monitor=getattr(getattr(memory,'engine',None),'wave_monitor',None)
            auxiliary=getattr(monitor,'auxiliary',None)
            result=memory.working_context(scope,list(history),request,archived=archived,
                                          turboquant=turboquant,auxiliary=auxiliary)
        # Discard on chat change; source text never crosses a scope boundary.
        if getattr(bridge,'_active_workspace_chat',None)!=scope or getattr(bridge,'_cognitive_context',None) is not memory:
            return empty
        return result
    except (ValueError,TypeError,AttributeError):
        return empty


def deliberation_context(bridge, request, browser, check=lambda: None, *, snapshot=None, entity_lookup=False):
    """Shared read-only evidence for existing planners, not a new world store.

    Browser and desktop surfaces coexist. Foreground is evidence of attention,
    not an inferred target. Stale channels never supply live windows.
    """
    from urllib.parse import urlsplit
    from moac_taught_relations import reviewed_planning_relations
    scope=getattr(bridge,'_active_workspace_chat',None)
    memory=getattr(bridge,'_cognitive_context',None)
    check()
    if snapshot is None:
        present = getattr(getattr(bridge, '_kernel', None), 'perceptual_present', None)
        try:
            snapshot = present.snapshot() if present is not None else {}
        except (OSError, RuntimeError, ValueError):
            snapshot = {}
    snapshot = snapshot or {}
    channels = snapshot.get('channels', {})
    inventory = channels.get('windows', {})
    spatial = channels.get('spatial', {})
    windows = live_windows(snapshot)
    focus = snapshot.get('foreground') if spatial.get('status') == 'OBSERVED' else None
    desktop = []
    for window in windows[:24]:
        check()
        desktop.append({'app': app_name(window)[:80],
                        'foreground': window['hwnd'] == focus if focus else None,
                        'minimized': window.get('minimized')})
    browser = browser or {}
    host = ''
    if browser.get('kind') == 'NATIVE_TAB' and browser.get('status') == 'LOADED':
        try:
            host = urlsplit(browser.get('url', '')).hostname or ''
        except ValueError:
            pass
    preference = 'UNKNOWN'
    getter = getattr(bridge, 'get_browser_preference', None)
    if callable(getter):
        try:
            mode = getter().get('mode')
            if mode in ('ask', 'internal'):
                preference = mode
        except (OSError, ValueError, TypeError, AttributeError):
            pass
    nominated = reviewed_planning_relations(request, check)
    from genesis_scene import planner_hint
    genesis=planner_hint(getattr(bridge,'_kernel',None))
    continuity=getattr(bridge,'_genisis_continuity',None)
    public_memory=shared_public_planning_memory(bridge,nominated,check)
    entity_memory=shared_public_entity_memory(bridge,request,check) if entity_lookup else None
    # All existing deliberation consumers receive the same scoped historical
    # projection. The archive and CognitiveContext remain the sole owners.
    working=conversational_working_context(bridge,request)
    working.pop('turboquant_context',None)  # diagnostics are not model input
    # Read the existing capability inventory once at the shared boundary.
    # It is registration/precondition evidence, not a live effect receipt.
    from operational_self import operational_state
    capabilities=operational_state(bridge)
    # Keep continuity in the existing goal frame and browser progress owners.
    # Their projections are informational, not a second task registry.
    continuity_state={}
    project=getattr(memory,'goal_projection',None)
    if isinstance(scope,str) and scope and callable(project):
        goal=project(scope)
        if goal is not None:continuity_state['workspace_goal']=goal
    if (isinstance(scope,str) and scope and browser.get('kind')=='NATIVE_TAB'
            and isinstance(browser.get('tab_id'),str) and browser['tab_id']):
        from browser_task_continuation import public_task_progress
        progress=public_task_progress(bridge,browser['tab_id'])
        if isinstance(progress,dict):
            status=progress.get('status')
            if status in ('WAIT_SEARCH','SELECTING','PLAN_COMPLETED','PLAN_WAITING',
                          'PARTIAL','CANCELLED_OR_EXPIRED','CONFIRMATION_REQUIRED',
                          'TARGET_CHANGED','TARGET_REQUIRED','CANCELLED','UNAVAILABLE',
                          'DESTINATION_LOADED','SEARCH_LOADED','OBSERVED'):
                continuity_state['browser_progress']={'status':status,
                    'historical_only':True,'requires_revalidation':True,
                    'goal_verified':False,'action_authorized':False}
    check()
    if (getattr(bridge,'_active_workspace_chat',None)!=scope
            or getattr(bridge,'_cognitive_context',None) is not memory):
        raise ValueError('DELIBERATION_SCOPE_CHANGED')
    return {
        'self_continuity':continuity.summary() if continuity is not None else {'persistence':'SESSION_ONLY'},
        'genesis':genesis,
        'desktop': {'status': inventory.get('status', 'UNAVAILABLE'),
                    'age_ms': inventory.get('age_ms'), 'windows': desktop,
                    'truncated': len(windows) > len(desktop)},
        'internal_browser': {'kind': browser.get('kind', 'UNCONFIRMED'),
                             'status': browser.get('status', 'UNCONFIRMED'),
                             'host': host, 'preference': preference},
        'concept_candidates': nominated,
        'operational_self': capabilities,
        'public_memory': public_memory,
        **({'entity_memory':entity_memory} if entity_lookup else {}),
        **({'working_memory':working} if working.get('turns') else {}),
        **({'goal_continuity':continuity_state} if continuity_state else {}),
        'perceptual_version': snapshot.get('version'),
        'action_authorized': False,
    }
