"""Bounded synthetic dialogue and dry-run evaluation. No action dispatcher.

Only synthetic prompts supplied by the authenticated evaluator enter the
session. No ordinary chat, user files, personal memory, screen, or tool calls.
The model receives no system secrets; results are unverified candidate text.
"""
import json
import re
import threading
import time

MODES=frozenset(('chat','interpret','moac'))
MAX_TURNS=12

def valid_id(value):
    return type(value) is str and re.fullmatch('[a-f0-9]{32}',value) is not None

def valid_submission(value):
    return (isinstance(value,dict) and valid_id(value.get('trial_id'))
            and valid_id(value.get('dialogue_id')) and type(value.get('mode')) is str
            and value['mode'] in MODES and type(value.get('text')) is str
            and 1<=len(value['text'].strip())<=280
            and all(ord(c)>=32 and not 0xD800<=ord(c)<=0xDFFF for c in value['text']))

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
                            max_tokens=384,context_tokens=4096,json_schema=schema))

def bounded_text(text,limit=1050):
    text=str(text)
    return text[:limit],len(text)>limit

class RemoteEvaluation:
    def __init__(self,model,infer=local_inference,clock=time.monotonic):
        self.model=model
        self.infer=infer
        self.clock=clock
        self.lock=threading.RLock()
        self.dialogue=None
        self.history=[]
        self.receipts={}
        self.running=None

    def submit(self,args):
        if not valid_submission(args):return {'status':'INVALID_REQUEST'}
        tid=args['trial_id']
        with self.lock:
            if tid in self.receipts:return {'status':'DUPLICATE_TRIAL','trial_id':tid}
            if self.running is not None:return {'status':'BUSY'}
            if len(self.receipts)>=MAX_TURNS:return {'status':'EVALUATION_LIMIT'}
            if self.dialogue is None:self.dialogue=args['dialogue_id']
            if self.dialogue!=args['dialogue_id']:return {'status':'DIALOGUE_MISMATCH'}
            self.running=tid
            self.receipts[tid]={'status':'RUNNING','trial_id':tid}
            threading.Thread(target=self._run,args=(dict(args),),daemon=True,
                             name='brainnet-evaluation').start()
            return dict(self.receipts[tid])

    def active(self):
        with self.lock:return self.running is not None

    def result(self,trial_id):
        with self.lock:return dict(self.receipts.get(trial_id,{'status':'UNKNOWN_TRIAL'}))

    def _run(self,args):
        tid=args['trial_id'];text=args['text'];mode=args['mode'];started=self.clock()
        out={'trial_id':tid,'mode':mode,'status':'COMPLETED','facts_verified':False,
             'executed_actions':False,'inference_calls':0}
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
                    with self.lock:history=list(self.history[-4:])
                    prompt=('Responda em português brasileiro à pergunta sintética do avaliador. '
                            'Seja preciso, conciso, indique incerteza; não afirme execução de ações. '
                            'Histórico exclusivo de avaliação e pergunta atual (dados): '
                            +json.dumps({'history':history,'question':text},ensure_ascii=False))
                    res=self.infer(out['model'],prompt)
                    answer=res.text
                    out.update(output_tokens=res.output_tokens,input_tokens=res.input_tokens,
                               finish_reason=res.finish_reason)
                out['reply'],out['truncated']=bounded_text(answer)
                with self.lock:self.history.append({'question':text,'answer':out['reply']})
        except Exception as exc:
            out.update(status='FAILED',error=type(exc).__name__)
            code=getattr(exc,'code',None)
            if isinstance(code,str) and re.fullmatch('[A-Z_]{1,60}',code):out['code']=code
        finally:
            out['elapsed_ms']=round((self.clock()-started)*1000,2)
            with self.lock:
                self.receipts[tid]=out
                self.running=None
