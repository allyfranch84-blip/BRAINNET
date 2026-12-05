"""Authenticated local runtime channel, independent from GitHub transport.

No external listener, CORS, arbitrary goal, shell, screenshot or code update.
The existing controller and kernel permissions remain authoritative.
"""
import hmac
import json
import os
import re
import threading
import time
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from control_dispatch import RUNTIME_READ,RUNTIME_EFFECT,dispatch_runtime
from remote_evaluation import valid_submission,valid_id,valid_batch

LIMIT=4096
PORT=5200

def validate_runtime_request(value,now):
    if not isinstance(value,dict):return False
    tool=value.get('tool')
    if not isinstance(tool,str) or tool not in RUNTIME_READ|RUNTIME_EFFECT|{'eval_submit','eval_result','eval_batch_submit','eval_batch_result'}:return False
    fields={'id','tool','expires'}
    if tool=='move_owned_cursor':fields.add('monitor')
    if tool=='eval_submit':
        fields.update(('trial_id','dialogue_id','mode','text'))
        if not valid_submission(value):return False
    if tool=='eval_result':
        fields.add('trial_id')
        if not valid_id(value.get('trial_id')):return False
    if tool=='eval_batch_submit':
        fields.update(('batch_id','dialogue_id','shared_context','items'))
        if not valid_batch(value):return False
        args={key:value[key] for key in ('batch_id','dialogue_id','shared_context','items')}
        if len(json.dumps({'name':tool,'arguments':args}).encode())>LIMIT:return False
    if tool=='eval_batch_result':
        fields.add('batch_id')
        if not valid_id(value.get('batch_id')):return False
    return (set(value)==fields and isinstance(value['id'],str)
            and re.fullmatch('[a-f0-9]{32}',value['id']) is not None
            and type(value['expires']) is int and now<value['expires']<=now+60
            and (tool!='move_owned_cursor' or (type(value['monitor']) is int and value['monitor'] in (1,2))))

class RuntimeDispatcher:
    def __init__(self,lifecycle,dispatch=dispatch_runtime,clock=time.time):
        self.lifecycle=lifecycle
        self.dispatch=dispatch
        self.clock=clock
        self.lock=threading.Lock()
        self.receipts={}

    def handle(self,value):
        now=self.clock()
        if not validate_runtime_request(value,now):
            return {'status':'INVALID_REQUEST'}
        # Never replay an already claimed effect; retain all IDs for the
        # controller lifetime (bounded; fail closed when full).
        effect=value['tool'] in RUNTIME_EFFECT or value['tool'] in ('eval_submit','eval_batch_submit')
        if effect:
            with self.lock:
                if value['id'] in self.receipts:
                    return {'status':'DUPLICATE_REQUEST','id':value['id']}
                if len(self.receipts)>=4096:return {'status':'CLAIM_LIMIT'}
                self.receipts[value['id']]=True
        started=time.monotonic()
        with self.lifecycle.lock:
            if self.lifecycle.reload_requested.is_set():
                return {'status':'CONTROLLER_RELOADING','id':value['id']}
            if self.clock()>=value['expires']:
                return {'status':'REQUEST_EXPIRED','id':value['id']}
            result=self.dispatch(value,self.lifecycle)
        return {'id':value['id'],'status':'DISPATCHED','result':result,
                'dispatch_ms':round((time.monotonic()-started)*1000,2)}

def start_gateway(lifecycle):
    token=os.getenv('BRAINNET_SUPERVISOR_TOKEN','')
    if len(token)<32:return None
    dispatcher=RuntimeDispatcher(lifecycle)
    class Handler(BaseHTTPRequestHandler):
        protocol_version='HTTP/1.1'
        def log_message(self,*args):pass
        def respond(self,status,result):
            body=json.dumps(result,ensure_ascii=False).encode()
            self.send_response(status)
            self.send_header('Content-Type','application/json')
            self.send_header('Content-Length',str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        def do_POST(self):
            self.connection.settimeout(5)
            if (self.path!='/runtime' or self.headers.get('Host')!=f'127.0.0.1:{self.server.server_port}'
                    or self.headers.get('Origin') is not None or self.headers.get('Transfer-Encoding') is not None
                    or not hmac.compare_digest(self.headers.get('Authorization','').encode(),('Bearer '+token).encode())):
                self.close_connection=True
                return self.respond(403,{'status':'FORBIDDEN'})
            try:
                length=int(self.headers.get('Content-Length','0'))
                if not 0<length<=LIMIT:raise ValueError()
                value=json.loads(self.rfile.read(length))
            except (ValueError,OSError):
                self.close_connection=True
                return self.respond(400,{'status':'INVALID_REQUEST'})
            try:result=dispatcher.handle(value)
            except Exception:result={'status':'DISPATCH_UNCONFIRMED'}
            self.respond(200,result)
    server=ThreadingHTTPServer(('127.0.0.1',PORT),Handler)
    threading.Thread(target=server.serve_forever,name='brainnet-runtime-gateway',daemon=True).start()
    return server
