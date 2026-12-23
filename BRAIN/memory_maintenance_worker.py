"""One opt-in background job for public memory; no new global planner.

Pause is cooperative and prevents new commits after acknowledgement. Network
requests are bounded by the existing provider and results discarded on pause.
"""
from threading import Event, Lock, Thread
from time import monotonic, time
from collections import deque
from pathlib import Path
import sqlite3

class Deferred(RuntimeError):pass


class Maintenance:
    def __init__(self,kernel,path,preferences,*,lookup=None,resource=None,clock=monotonic,teacher=None):
        self.kernel=kernel;self.path=Path(path);self.preferences=preferences
        self.lookup=lookup;self.resource=resource or self._resources;self.clock=clock
        self._lock=Lock();self._stop=Event();self._wake=Event();self._thread=None
        self._phase='PAUSED';self._research=False;self._level='reduced'
        self._cursor='';self._prune_cursor='';self._exploration_cursor='';self._review_cursor='';self._attempted=set()
        self._next_search=0.;self._next_codec=0.;self._seed=None;self._events=deque(maxlen=32)
        self._cache_receipt=None
        self._batch_cap=None;self._sweep_eligible=0
        self._queue=[];self._queue_id=0;self._documents={}
        self.teacher=teacher;self._teacher_mode='economic';self._teacher_cancel=None
        self._counts=dict(batches=0,scanned=0,added=0,duplicates=0,pruned=0,
                          overflow=0,errors=0,stored=0,searches=0,learned=0,eligible=0,categories=0,experiments=0,reviews=0,review_mentions=0,review_no_match=0,network_errors=0,
                          cache_evicted=0,cache_released_bytes=0,cache_codec_trials=0,queue_completed=0,queue_failed=0,teacher_attempts=0,teacher_proposals=0,teacher_added=0,teacher_rejected=0)

        self._queue_error=None
        from public_research_checkpoint import load
        try:self._queue,self._queue_id,self._documents=load(self.path)
        except (sqlite3.Error,OSError,ValueError,TypeError,KeyError):
            self._queue_error='QUEUE_STORAGE_UNAVAILABLE'
            self._phase=self._queue_error

    def _checkpoint(self):
        # Caller owns worker lock. Fail closed, never overwrite a bad load.
        if self._queue_error:raise Deferred(self._queue_error)
        from public_research_checkpoint import save
        try:save(self.path,self._queue,self._queue_id)
        except (sqlite3.Error,OSError,ValueError,TypeError):
            self._queue_error='QUEUE_STORAGE_UNAVAILABLE'
            self._stop.set()
            self._event(self._queue_error)
            raise Deferred(self._queue_error)

    def _event(self,status):
        self._phase=status
        self._events.append(dict(status=status,at=time()))

    def _snapshot(self):
        return dict(ok=True,schema='memory.maintenance.v1',running=bool(
            self._thread and self._thread.is_alive() and not self._stop.is_set()),
            stopping=bool(self._thread and self._thread.is_alive() and self._stop.is_set()),
            status=self._phase,level=self._level,research=self._research,teacher_mode=self._teacher_mode,
            research_available=self.preferences().get('research_auto',True) is True,
            counts=dict(self._counts),events=list(self._events),
            queue=[dict(row) for row in self._queue],queue_persistent=self._queue_error is None,queue_error=self._queue_error,
            token_cache=None if self._cache_receipt is None else dict(self._cache_receipt),
            original_sources_deleted=0,facts_verified=False,action_authorized=False)

    def status(self):
        with self._lock:return self._snapshot()

    def integration_hint(self):
        """Nonblocking maintenance status without queue contents or source text."""
        if not self._lock.acquire(blocking=False):
            return {'status':'BUSY'}
        try:
            return {'status':self._phase,
                    'running':bool(self._thread and self._thread.is_alive() and not self._stop.is_set()),
                    'cache_released_bytes':self._counts['cache_released_bytes'],
                    'cache_evicted':self._counts['cache_evicted'],
                    'original_sources_deleted':0,'facts_verified':False,'action_authorized':False}
        finally:self._lock.release()

    def enqueue(self,values):
        from public_link_research import queue_item
        if not isinstance(values,list) or not 1<=len(values)<=32:
            return {'ok':False,'error':'Envie de 1 a 32 temas ou links públicos.'}
        entries=[queue_item(v) for v in values]
        if any(e is None for e in entries):
            return {'ok':False,'error':'Tema ou link inválido: use HTTPS público sem credenciais ou parâmetros privados.'}
        with self._lock:
            if self._queue_error:return {'ok':False,'error':self._queue_error}
            existing={(row['kind'],row['value']) for row in self._queue if row['status']=='PENDING'}
            unique=[e for e in dict.fromkeys(entries) if e not in existing]
            pending=[row for row in self._queue if row['status']=='PENDING']
            if len(pending)+len(unique)>32:return {'ok':False,'error':'Fila cheia (32 pendentes).'}
            completed=[row for row in self._queue if row['status']!='PENDING']
            self._queue=completed[-32:]+pending
            for kind,value in unique:
                self._queue_id+=1
                self._queue.append(dict(id=self._queue_id,kind=kind,value=value,status='PENDING',attempts=0,added=0))
            try:self._checkpoint()
            except Deferred as exc:return {'ok':False,'error':str(exc)}
            self._wake.set()
            return self._snapshot()

    def clear_pending(self):
        with self._lock:
            if self._queue_error:return {'ok':False,'error':self._queue_error}
            self._queue=[row for row in self._queue if row['status']!='PENDING']
            self._documents.clear()
            if self._teacher_cancel is not None:self._teacher_cancel.set()
            try:self._checkpoint()
            except Deferred as exc:return {'ok':False,'error':str(exc)}
            return self._snapshot()

    def _queue_cycle(self):
        from public_link_research import fetch_public_link
        from moac_semantic import source_candidates,valid_public_record
        from moac_conceptual_memory import ConceptualIndex,PUBLIC_SCOPE
        from research_sources import wikipedia_extracts,select_article
        from public_document_study import valid_document,windows,ingest_document
        if self._queue_error:raise Deferred(self._queue_error)
        if not self._research or self.preferences().get('research_auto',True) is not True:return False
        if self._continue_document():return True
        if (not self._research or self.preferences().get('research_auto',True) is not True
                or self.clock()<self._next_search or self._counts['searches']>=240):
            return False
        def reserve():
            row=next((r for r in self._queue if r['status']=='PENDING'),None)
            if row is None:return None
            if row['attempts']>=3:
                row['status']='ATTEMPTS_EXHAUSTED';self._counts['queue_failed']+=1
                self._checkpoint();return None
            self._counts['searches']+=1
            row['attempts']+=1
            self._next_search=self.clock()+(120 if self._level=='reduced' else 60)
            self._event('QUEUE_RESEARCH')
            self._checkpoint()
            return dict(row)
        job=self._transaction(reserve)
        if job is None:return False
        source=None;failure=None;detail=None
        try:
            if job['kind']=='link':
                source=fetch_public_link(job['value'],timeout=5,full=True)
            else:
                source=select_article(job['value'],(self.lookup or wikipedia_extracts)(job['value'],timeout=5))
            if not valid_document(source):failure='NO_SOURCE';detail='SOURCE_RECORD_INVALID_OR_MISSING'
        except OSError as exc:failure='NETWORK_ERROR';detail=type(exc).__name__
        except (ValueError,TypeError,LookupError) as exc:
            failure='UNSUPPORTED_SOURCE'
            code=str(exc)
            detail=code if code in ('FETCH_LIMIT','UNSUPPORTED_CONTENT','NO_READABLE_TEXT','WIKIPEDIA_IDENTITY_UNCONFIRMED','INVALID_WIKIPEDIA_TITLE','NON_PUBLIC_HOST','INVALID_PUBLIC_HTTPS') or (code.startswith('HTTP_STATUS_') and code[12:].isdigit()) else type(exc).__name__
        def finish():
            self._check()
            if self.preferences().get('research_auto',True) is not True:raise Deferred('RESEARCH_DISABLED')
            row=next((r for r in self._queue if r['id']==job['id'] and r['status']=='PENDING'),None)
            if row is None:return
            if failure:
                row['detail']=detail
                if failure=='NETWORK_ERROR':
                    self._counts['network_errors']+=1
                    if row['attempts']<3:
                        # Let later jobs advance before retrying this one.
                        self._queue.remove(row);self._queue.append(row)
                        self._event('RESEARCH_RETRY_LATER')
                        self._checkpoint()
                        return
                row['status']=failure;self._counts['queue_failed']+=1
                self._event('QUEUE_FAILED')
                self._checkpoint()
                return
            # Preserve a single source identity even for many study windows.
            if len(source['extract'])>2400:
                segments=windows(source)
                self._check()
                receipt=ingest_document(ConceptualIndex(self.path),source)
                row.update(text_chars=len(source['extract']),truncated=bool(source.get('truncated')),
                           reader=source.get('reader','HTML_OR_TOPIC'),segments_total=len(segments),
                           segments_done=0,study_chars=sum(z-a for a,z,_ in segments),
                           detail='DOCUMENT_ARCHIVED',candidates=0,sentences=0,filtered=0,
                           source_id=receipt['source_id'],segment_ranges=[[a,z] for a,z,_ in segments])
                if source.get('identity_resolution')=='MEDIAWIKI_REDIRECT':row['resolved_from']=source['resolved_from']
                self._documents[row['id']]=(source,segments)
                self._event('DOCUMENT_ARCHIVED')
                self._checkpoint()
                return None
            # A link is explicit user selection, not an inferred alias.
            candidates,report=source_candidates([source],PUBLIC_SCOPE)
            self._check()
            result=ConceptualIndex(self.path).ingest_public(PUBLIC_SCOPE,source,candidates,origin_scope='public-maintenance')
            row['added']=result['added'];row['truncated']=bool(source.get('truncated'))
            row['candidates']=len(candidates);row['text_chars']=len(source['extract'])
            row['sentences']=report.get('sentences',0);row['filtered']=report.get('filtered',0)
            row['reader']=source.get('reader','HTML_OR_TOPIC')
            row['detail']='NEW_RELATIONS' if row['added'] else ('NO_NEW_UNITS' if candidates else 'NO_SUPPORTED_CLAUSE')
            row['status']='INCORPORATED' if result['added'] else 'ARCHIVED_NO_NEW_RELATION'
            self._counts['learned']+=result['added'];self._counts['queue_completed']+=1
            self._event('QUEUE_COMPLETE')
            self._checkpoint()
            return dict(row),candidates
        finished=self._transaction(finish)
        if finished:self._study_queue_item(source,*finished)
        elif self._documents:self._continue_document()
        return True

    def _continue_document(self):
        from public_document_study import ingest_document,relation_units
        from moac_semantic import source_candidates
        from moac_conceptual_memory import ConceptualIndex,PUBLIC_SCOPE
        if not self._documents:return False
        def batch():
            row=next((r for r in self._queue if r['status']=='PENDING' and r['id'] in self._documents),None)
            if row is None:return None
            if not self._research or self.preferences().get('research_auto',True) is not True:raise Deferred('RESEARCH_DISABLED')
            source,segments=self._documents[row['id']]
            pos=row['segments_done']
            if pos>=len(segments):
                self._documents.pop(row['id'],None)
                row['status']='INCORPORATED' if row['added'] or row.get('teacher_added') else 'ARCHIVED_NO_NEW_RELATION'
                row['detail']='DOCUMENT_WINDOWS_COMPLETE'
                self._counts['queue_completed']+=1
                self._event('QUEUE_COMPLETE')
                self._checkpoint()
                return False
            a,z,segment=segments[pos]
            candidates,report=source_candidates([segment],PUBLIC_SCOPE)
            self._check()
            units=relation_units(source,segment,a,candidates)
            receipt=ingest_document(ConceptualIndex(self.path),source,units)
            row['added']+=receipt['added'];row['segments_done']+=1
            row['candidates']+=len(candidates);row['sentences']+=report.get('sentences',0)
            row['filtered']+=report.get('filtered',0)
            row['detail']='DOCUMENT_STUDYING'
            self._counts['learned']+=receipt['added']
            self._event('DOCUMENT_STUDYING')
            self._checkpoint()
            return segment,dict(row),candidates,(source,a)
        job=self._transaction(batch)
        if job:self._study_queue_item(*job)
        return job is not None

    def _study_queue_item(self,source,job,candidates,parent=None):
        from public_queue_teacher import should_study,grounded_claims,MAX_CALLS
        from moac_public_study import study_prompt
        from moac_conceptual_memory import ConceptualIndex
        if not should_study(self._teacher_mode,candidates):return
        if self.teacher is None:return
        cancel=Event()
        def row_for():
            return next((r for r in self._queue if r['id']==job['id']),None)
        def reserve():
            self._check()
            row=row_for()
            if row is None or not self._research or self.preferences().get('research_auto',True) is not True:return False
            if self._counts['teacher_attempts']>=MAX_CALLS:
                row['teacher_status']='TEACHER_BUDGET_LIMIT';self._checkpoint();return False
            self._teacher_cancel=cancel
            self._counts['teacher_attempts']+=1
            row['teacher_status']='TEACHER_RUNNING'
            self._event('TEACHER_RUNNING')
            self._checkpoint()
            return True
        if not self._transaction(reserve):return
        claims=[];state='TEACHER_UNAVAILABLE';model=None
        try:
            # No runtime registry or worker state lock while waiting.
            out=self.teacher(study_prompt(source),cancel)
            if not cancel.is_set():
                model=getattr(out,'model',None)
                if getattr(out,'finish_reason',None)=='stop':
                    claims=grounded_claims(source,out.text)
                    state='TEACHER_PROPOSALS' if claims else 'TEACHER_NO_GROUNDED_PROPOSAL'
                else:state='TEACHER_INCOMPLETE'
        except (ValueError,TypeError,RuntimeError,OSError,AttributeError):
            state='TEACHER_REJECTED'
        except Exception:
            state='TEACHER_UNAVAILABLE'
        finally:
            with self._lock:
                self._teacher_cancel=None
                row=row_for()
                if row is not None:row['teacher_status']='TEACHER_CANCELLED' if cancel.is_set() or self._stop.is_set() else state
        if cancel.is_set() or self._stop.is_set():
            with self._lock:self._checkpoint()
            return
        def admit():
            self._check()
            row=row_for()
            if row is None or self.preferences().get('research_auto',True) is not True:return
            if cancel.is_set():return
            if model and isinstance(model,str):row['teacher_model']=model[:100]
            row['teacher_candidates']=row.get('teacher_candidates',0)+len(claims)
            if not claims:
                self._counts['teacher_rejected']+=1
                self._event(state);self._checkpoint();return
            index=ConceptualIndex(self.path)
            if parent is None:receipt=index.ingest_public_study(source,claims,origin_scope='public-maintenance')
            else:
                from public_document_study import ingest_document,study_units
                document,offset=parent
                receipt=ingest_document(index,document,study_units(document,source,offset,claims))
            row['teacher_added']=row.get('teacher_added',0)+receipt['added'];row['teacher_status']='TEACHER_ADMITTED'
            self._counts['teacher_proposals']+=len(claims)
            self._counts['teacher_added']+=receipt['added']
            self._counts['learned']+=receipt['added']
            self._event('TEACHER_ADMITTED')
            self._checkpoint()
        self._transaction(admit)

    def start(self,level,research,seed=None,teacher_mode='economic'):
        from public_queue_teacher import MODES
        if level not in ('reduced','normal') or type(research) is not bool or teacher_mode not in MODES:
            return {'ok':False,'error':'Opção inválida'}
        if seed is not None:
            from memory_maintenance import public_seed
            seed=public_seed(seed)
            if not research or not seed:return {'ok':False,'error':'Informe um tema público curto e autorize a pesquisa.'}
        with self._lock:
            if self._queue_error:return {'ok':False,'error':self._queue_error}
            if self._thread and self._thread.is_alive():return self._snapshot()
            if not self.kernel.is_running:return {'ok':False,'error':'Kernel indisponível'}
            self._level=level;self._research=research;self._seed=seed;self._teacher_mode=teacher_mode;self._batch_cap=None
            self._stop.clear();self._wake.clear();self._event('STARTED')
            self._thread=Thread(target=self._run,name='brainnet-public-memory-maintenance',daemon=True)
            self._thread.start()
            return self._snapshot()

    def pause(self):
        self._stop.set();self._wake.set()
        with self._lock:
            if self._teacher_cancel is not None:self._teacher_cancel.set()
            self._event('PAUSING' if self._thread and self._thread.is_alive() else 'PAUSED')
            return self._snapshot()

    def close(self):
        self.pause()
        thread=self._thread
        if thread:thread.join(.25)
        return not bool(thread and thread.is_alive())

    def _resources(self):
        import psutil
        # No GPU load, screen capture, or new observer.
        cpu=psutil.cpu_percent(interval=None)
        ram=psutil.virtual_memory().available/(1024*1024)
        from wave_auxiliary_budget import resource_receipt
        recent=resource_receipt(self.kernel)
        return cpu<65 and ram>=1024 and not (recent and recent.get('state') in ('HIGH_LOAD','CRITICAL'))

    def _check(self):
        if self._stop.is_set() or not self.kernel.is_running:raise Deferred('PAUSED')
        if getattr(self.kernel,'_runtime_tasks',{}):raise Deferred('ACTIVE_TASK')

    def _transaction(self,fn):
        lock=getattr(self.kernel,'_runtime_task_lock',None)
        if lock is None or not lock.acquire(blocking=False):raise Deferred('ACTIVE_TASK')
        try:
            with self._lock:
                self._check()
                if not self.resource():raise Deferred('RESOURCE_PRESSURE')
                return fn()
        finally:lock.release()

    def _maintain_cache(self):
        engine=getattr(self.kernel,'vsa',None)
        maintain=getattr(engine,'maintain_token_cache',None)
        gate=getattr(getattr(engine,'wave_monitor',None),'auxiliary',None)
        if maintain is None or gate is None:return
        def batch():
            probe=self.clock()>=self._next_codec
            target=(32 if self._level=='reduced' else 64)*1024**2
            row=gate.session().run(maintain,target_bytes=target,
                  max_evict=128 if self._level=='reduced' else 256,
                  probe=probe,check=self._check)
            if not row or row.get('status')=='CACHE_BUSY':return
            previous=(self._cache_receipt or {}).get('codec_comparison')
            self._cache_receipt=dict(row)
            comparison=row.get('codec_comparison')
            if comparison is not None:
                self._next_codec=self.clock()+60
                self._counts['cache_codec_trials']+=1
            elif previous is not None:
                self._cache_receipt['codec_comparison']=previous
            self._counts['cache_evicted']+=row['evicted']
            self._counts['cache_released_bytes']+=row['released_payload_bytes']
            if row['evicted']:self._event('CACHE_RECLAIMED')
        self._transaction(batch)

    def _seed_cycle(self):
        """User-entered public theme, not selected from private memory."""
        from moac_conceptual_memory import ConceptualIndex
        from memory_maintenance import admit_seed
        from research_sources import wikipedia_extracts,select_article
        term=self._seed
        if (not term or not self._research or self.preferences().get('research_auto',True) is not True
                or self.clock()<self._next_search or self._counts['searches']>=240):
            return False
        def reserve():
            self._check()
            self._seed=None
            self._attempted.add(term);self._counts['searches']+=1
            self._next_search=self.clock()+(120 if self._level=='reduced' else 60)
            self._event('RESEARCHING')
        self._transaction(reserve)
        try:source=select_article(term,(self.lookup or wikipedia_extracts)(term,timeout=5))
        except (OSError,ValueError,TypeError):
            with self._lock:
                if not self._stop.is_set():self._seed=term
                self._attempted.discard(term);self._counts['network_errors']+=1;self._event('RESEARCH_RETRY_LATER')
            return True
        if source is None:
            with self._lock:self._event('NO_EXACT_SOURCE' if not self._stop.is_set() else 'PAUSING')
            return True
        def admit():
            self._check()
            if self.preferences().get('research_auto',True) is not True:raise Deferred('RESEARCH_DISABLED')
            result=admit_seed(ConceptualIndex(self.path),term,source,check=self._check)
            self._counts['learned']+=result['added']
            self._event('SOURCE_ADMITTED' if result['added'] else 'NO_NEW_RELATION')
        try:self._transaction(admit)
        except Deferred:
            # A foreground task may start during the HTTP request. Do not
            # consume the seed until the source has actually been admitted.
            with self._lock:self._seed=term;self._attempted.discard(term)
            raise
        return True

    def _investigation_cycle(self):
        from moac_conceptual_memory import ConceptualIndex
        from memory_hypothesis_review import nominate,investigate
        from research_sources import wikipedia_extracts
        if (not self._research or self.preferences().get('research_auto',True) is not True
                or self.clock()<self._next_search or self._counts['searches']>=240):
            return False
        def reserve():
            self._check()
            job,cursor=nominate(ConceptualIndex(self.path,read_only=True),self._review_cursor,check=self._check)
            self._review_cursor=cursor
            if job:
                self._counts['searches']+=1
                self._next_search=self.clock()+(120 if self._level=='reduced' else 60)
                self._event('INVESTIGATING_HYPOTHESIS')
            return job
        job=self._transaction(reserve)
        if job is None:return False
        try:rows=(self.lookup or wikipedia_extracts)(job['query'],timeout=5)
        except (OSError,ValueError,TypeError):
            with self._lock:
                self._counts['network_errors']+=1;self._event('RESEARCH_RETRY_LATER')
            return True
        def admit():
            self._check()
            if self.preferences().get('research_auto',True) is not True:raise Deferred('RESEARCH_DISABLED')
            result=investigate(ConceptualIndex(self.path),job,rows,check=self._check)
            status=result['status']
            self._counts['learned']+=result['added']
            if status in ('CO_MENTION_UNVERIFIED','NO_MATCH_IN_RETURNED_EXCERPTS'):
                self._counts['reviews']+=1
                self._counts['review_mentions' if status=='CO_MENTION_UNVERIFIED' else 'review_no_match']+=1
            self._event(status)
        self._transaction(admit)
        return True

    def cycle(self):
        from moac_conceptual_memory import ConceptualIndex
        from memory_maintenance import step,admit_research
        self._maintain_cache()
        if self._queue_cycle():return
        if self._seed_cycle():return
        if not self.path.is_file():
            with self._lock:self._event('RESEARCH_DISABLED' if self._research and self.preferences().get('research_auto',True) is not True else 'PUBLIC_SEED_REQUIRED' if self._research else 'NO_PUBLIC_MEMORY')
            return
        cap=self._batch_cap or (4 if self._level=='reduced' else 12)
        def batch():
            start=self.clock()
            def guard():
                self._check()
                if self.clock()-start>.12:raise Deferred('SLICE_LIMIT')
            result=step(ConceptualIndex(self.path),self._cursor,self._prune_cursor,cap=cap,excluded_topics=self._attempted,exploration_cursor=self._exploration_cursor,check=guard)
            self._cursor=result['cursor'];self._prune_cursor=result['prune_cursor'];self._exploration_cursor=result['exploration_cursor']
            for k in ('scanned','added','duplicates','pruned','overflow','errors','eligible','categories','experiments'):
                self._counts[k]+=result[k]
            self._counts['stored']=result['stored'];self._counts['batches']+=1
            self._sweep_eligible+=result['eligible']
            if result['complete']:
                phase=('PUBLIC_SEED_REQUIRED' if self._research else 'NO_ELIGIBLE_PUBLIC_UNITS') if not self._sweep_eligible else 'SWEEP_COMPLETE'
                self._sweep_eligible=0
            else:phase='BATCH_COMPLETE'
            self._event(phase)
            return result
        try:result=self._transaction(batch)
        except Deferred as exc:
            # The rolled-back cursor cannot advance; smaller slices can on slow disks.
            if str(exc)=='SLICE_LIMIT' and cap>1:self._batch_cap=max(1,cap//2)
            raise
        term,unit=result['topic'],result['topic_unit']
        if self._research and self.preferences().get('research_auto',True) is not True:
            with self._lock:self._event('RESEARCH_DISABLED')
            return
        if (not term or self._counts['searches']%2==1) and self._investigation_cycle():return
        if (not term or not self._research or self.preferences().get('research_auto',True) is not True
                or self.clock()<self._next_search or self._counts['searches']>=240 or term in self._attempted):
            return
        def reserve():
            self._check()
            self._attempted.add(term);self._counts['searches']+=1
            self._next_search=self.clock()+(120 if self._level=='reduced' else 60)
            self._event('RESEARCHING')
        self._transaction(reserve)
        # No task registry or state lock while waiting on the network.
        from research_sources import wikipedia_extracts,select_article
        try:rows=(self.lookup or wikipedia_extracts)(term,timeout=5)
        except (OSError,ValueError,TypeError):
            with self._lock:
                self._attempted.discard(term);self._counts['network_errors']+=1;self._event('RESEARCH_RETRY_LATER')
            return
        source=select_article(term,rows)
        if source is None:
            with self._lock:self._event('NO_EXACT_SOURCE' if not self._stop.is_set() else 'PAUSING')
            return
        def admit():
            self._check()
            if self.preferences().get('research_auto',True) is not True:raise Deferred('RESEARCH_DISABLED')
            added=admit_research(ConceptualIndex(self.path),term,unit,source,check=self._check)
            self._counts['learned']+=added
            self._event('SOURCE_ADMITTED' if added else 'NO_NEW_RELATION')
        try:self._transaction(admit)
        except Deferred:
            # The candidate was reserved before HTTP, but no source commit
            # occurred. Let the existing bounded sweep nominate it again.
            with self._lock:self._attempted.discard(term)
            raise

    def _run(self):
        try:
            # Warm up the nonblocking CPU sampler before allowing any work.
            try:self.resource()
            except Exception:pass
            if self._stop.wait(1):return
            while not self._stop.is_set() and self.kernel.is_running:
                try:self.cycle()
                except Deferred as exc:
                    with self._lock:self._event(str(exc))
                except (sqlite3.Error,OSError,ValueError,TypeError,KeyError) as exc:
                    with self._lock:self._counts['errors']+=1;self._event('BATCH_UNAVAILABLE')
                except Exception:
                    with self._lock:self._counts['errors']+=1;self._event('ERROR')
                    break
                delay=15 if self._level=='reduced' else 5
                if self._phase in ('SWEEP_COMPLETE','NO_PUBLIC_MEMORY','NO_EXACT_SOURCE','PUBLIC_SEED_REQUIRED','RESEARCH_DISABLED'):delay=max(60,delay)
                self._wake.wait(delay);self._wake.clear()
                if self._stop.is_set():break
        finally:
            self._stop.set()
            with self._lock:self._event('PAUSED')
