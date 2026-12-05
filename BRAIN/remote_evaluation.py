"""Bounded synthetic dialogue and dry-run evaluation. No action dispatcher.

Only synthetic prompts supplied by the authenticated evaluator enter the
session. No ordinary chat, user files, personal memory, screen, or tool calls.
The model receives no system secrets; results are unverified candidate text.
"""
from collections import deque
import json
import re
import threading
import time

MODES=frozenset(('chat','interpret','moac'))
MAX_TURNS=48
MAX_BATCH=8

def valid_id(value):
    return type(value) is str and re.fullmatch('[a-f0-9]{32}',value) is not None

def valid_submission(value):
    return (isinstance(value,dict) and valid_id(value.get('trial_id'))
            and valid_id(value.get('dialogue_id')) and type(value.get('mode')) is str
            and value['mode'] in MODES and type(value.get('text')) is str
            and bool(value['text'].strip()) and len(value['text'])<=280
            and all(ord(c)>=32 and not 0xD800<=ord(c)<=0xDFFF for c in value['text']))

def valid_batch(value):
    if not isinstance(value,dict) or not valid_id(value.get('batch_id')) or not valid_id(value.get('dialogue_id')) or type(value.get('shared_context')) is not bool:
        return False
    items=value.get('items')
    if not isinstance(items,list) or not 1<=len(items)<=MAX_BATCH:return False
    if any(not isinstance(i,dict) or set(i)!={'trial_id','mode','text'}
           or not valid_submission({**i,'dialogue_id':value['dialogue_id']}) for i in items):return False
    return len({i['trial_id'] for i in items})==len(items)

def interpretation(text):
    from own_cursor import own_cursor_intent
    from monitor_navigation import monitor_move_intent
    from owned_command_sequence import compile_sequence
    from conversation_router import classify_message
    plan=compile_sequence(text)
    if plan is not None:return {'route':'OWNED_SEQUENCE','plan':plan}
    target=monitor_move_intent(text)
    if target is not None:return {'route':'MONITOR','target':target}
    move=own_cursor_intent(text)
    if move is not None:return {'route':'OWNED_CURSOR','intent':move}
    return {'route':classify_message(text)}

def local_inference(model,prompt,*,schema=None):
    from inference_backend import HTTPInferenceBackend,InferenceRequest
    # Fixed loopback endpoint already used by the experimental profile.
    backend=HTTPInferenceBackend('http://127.0.0.1:11435',model,'ollama')
    return backend.generate(InferenceRequest(prompt=prompt,model=model,timeout=45,
                            max_tokens=640,context_tokens=4096,json_schema=schema))

def bounded_text(text,limit=3000):
    text=''.join(c if (ord(c)>=32 or c in '\n\t') and not 0xD800<=ord(c)<=0xDFFF else ' ' for c in str(text))
    return text[:limit],len(text)>limit

class RemoteEvaluation:
    def __init__(self,model,infer=local_inference,clock=time.monotonic,archive=None):
        self.model=model
        self.archive=archive
        self.infer=infer
        self.clock=clock
        self.lock=threading.RLock()
        self.dialogue=None
        self.history=[]
        self.receipts={}
        self.running=None
        self.queue=deque()
        self.batches={}
        self.worker_active=False

    def _enqueue(self,items,dialogue_id,shared_context,batch_id=None):
        ids=[i['trial_id'] for i in items]
        if any(tid in self.receipts or (self.archive is not None and self.archive.existing(tid)) for tid in ids):return {'status':'DUPLICATE_TRIAL'}
        if len(self.receipts)+len(ids)>MAX_TURNS:return {'status':'EVALUATION_LIMIT'}
        if self.dialogue is not None and self.dialogue!=dialogue_id:return {'status':'DIALOGUE_MISMATCH'}
        if self.archive is not None:
            try:self.archive.add(items,dialogue_id,batch_id,shared_context)
            except Exception:return {'status':'ARCHIVE_UNAVAILABLE'}
        self.dialogue=dialogue_id
        if batch_id is not None:self.batches[batch_id]=tuple(ids)
        for item in items:
            tid=item['trial_id']
            self.receipts[tid]={'status':'QUEUED','trial_id':tid,'mode':item['mode']}
            self.queue.append({**item,'dialogue_id':dialogue_id,'shared_context':shared_context,
                               'batch_id':batch_id,'enqueued_at':self.clock()})
        if not self.worker_active:
            self.worker_active=True
            threading.Thread(target=self._drain,daemon=True,name='brainnet-evaluation').start()
        return {'status':'QUEUED','accepted':len(ids),'trial_ids':ids}

    def submit(self,args):
        if not valid_submission(args):return {'status':'INVALID_REQUEST'}
        tid=args['trial_id']
        with self.lock:
            if tid in self.receipts:return {'status':'DUPLICATE_TRIAL','trial_id':tid}
            result=self._enqueue([args],args['dialogue_id'],True)
            if result['status']!='QUEUED':return result
            return dict(self.receipts[tid])

    def submit_batch(self,args):
        if not valid_batch(args):return {'status':'INVALID_REQUEST'}
        bid=args['batch_id']
        with self.lock:
            if bid in self.batches:return {'status':'DUPLICATE_BATCH','batch_id':bid}
            result=self._enqueue(args['items'],args['dialogue_id'],args['shared_context'],bid)
            return {**result,'batch_id':bid}

    def _drain(self):
        while True:
            with self.lock:
                if not self.queue:
                    self.running=None
                    self.worker_active=False
                    return
                args=self.queue.popleft()
                self.running=args['trial_id']
                self.receipts[self.running]['status']='RUNNING'
                if self.archive is not None:
                    try:self.archive.update(self.receipts[self.running])
                    except Exception:pass
            self._run(args)

    def active(self):
        with self.lock:return self.worker_active

    def result(self,trial_id):
        with self.lock:return dict(self.receipts.get(trial_id,{'status':'UNKNOWN_TRIAL'}))

    def batch_result(self,batch_id):
        with self.lock:
            ids=self.batches.get(batch_id)
            if ids is None:return {'status':'UNKNOWN_BATCH'}
            rows=[dict(self.receipts[tid]) for tid in ids]
            done=sum(row['status'] in ('COMPLETED','FAILED') for row in rows)
            return {'batch_id':batch_id,'status':'COMPLETED' if done==len(rows) else 'IN_PROGRESS',
                    'finished':done,'total':len(rows),'results':rows}

    def _run(self,args):
        tid=args['trial_id'];text=args['text'];mode=args['mode'];started=self.clock()
        out={'trial_id':tid,'mode':mode,'status':'COMPLETED','facts_verified':False,
             'executed_actions':False,'inference_calls':0,
             'queue_wait_ms':round((started-args['enqueued_at'])*1000,2)}
        try:
            if mode=='interpret':
                out['interpretation']=interpretation(text)
                out['route']='DRY_RUN'
            elif mode=='moac':
                from moac_vehicle import chat_plan_prompt,plan_schema,parse_plan,realize,verify_realization
                out.update(route='ISOLATED_MOAC',model=self.model(),inference_calls=1)
                res=self.infer(out['model'],chat_plan_prompt(text),schema=plan_schema())
                out.update(output_tokens=res.output_tokens,input_tokens=res.input_tokens,
                           finish_reason=res.finish_reason)
                plan=parse_plan(res.text)
                answer,spans=realize(plan)
                out['structural_verified']=verify_realization(plan,answer,spans)
                out['reply'],out['truncated']=bounded_text(answer)
            else:
                from conversation_router import local_conversation
                local=local_conversation(text)
                if local:
                    answer=local['reply'];out['route']='LOCAL_CONVERSATION'
                else:
                    out.update(route='ISOLATED_LLM_BASELINE',model=self.model(),inference_calls=1)
                    with self.lock:history=list(self.history[-4:]) if args['shared_context'] else []
                    prompt=('Responda em português brasileiro à pergunta sintética do avaliador. '
                            'Seja preciso, conciso, indique incerteza; não afirme execução de ações. '
                            'Histórico exclusivo de avaliação e pergunta atual (dados): '
                            +json.dumps({'history':history,'question':text},ensure_ascii=False))
                    res=self.infer(out['model'],prompt)
                    answer=res.text
                    out.update(output_tokens=res.output_tokens,input_tokens=res.input_tokens,
                               finish_reason=res.finish_reason)
                out['reply'],out['truncated']=bounded_text(answer)
                if args['shared_context']:
                    with self.lock:self.history.append({'question':text,'answer':out['reply']})
        except Exception as exc:
            out.update(status='FAILED',error=type(exc).__name__)
            path=getattr(exc,'path',None)
            if isinstance(path,str) and len(path)<=120:out['error_path']=path
            code=getattr(exc,'code',None)
            if isinstance(code,str) and re.fullmatch('[A-Z_]{1,60}',code):out['code']=code
        finally:
            out['elapsed_ms']=round((self.clock()-started)*1000,2)
            with self.lock:
                if self.archive is not None:
                    try:
                        if not self.archive.update(out):out['archive_saved']=False
                        else:out['archive_saved']=True
                    except Exception:out['archive_saved']=False
                self.receipts[tid]=out
