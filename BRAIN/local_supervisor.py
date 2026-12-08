"""Opt-in loopback bridge. The client never imports or starts the Kernel."""
import hmac
import json
import os
import sys
import threading
import time
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.request import ProxyHandler, Request, build_opener


TOOL_FIELDS = {'status': {}, 'capabilities': {}, 'get_task': {},
               'submit_goal': {'text': {'type': 'string', 'maxLength': 300}},
               'metrics': {}, 'observe': {}, 'get_plan': {}, 'get_failure': {},
               'eval_submit': {'trial_id':{'type':'string'},'dialogue_id':{'type':'string'},
                               'mode':{'type':'string'},'text':{'type':'string'}},
               'eval_result': {'trial_id':{'type':'string'}},
               'eval_batch_submit': {'batch_id':{'type':'string'},'dialogue_id':{'type':'string'},
                                     'shared_context':{'type':'boolean'},'items':{'type':'array'}},
               'eval_batch_result': {'batch_id':{'type':'string'}},
               'observe_monitors': {}, 'observe_browser_structure': {}, 'observe_browser_drawing': {}, 'runtime_selftest': {},
               'chat_chat_poll': {},
               'chat_chat_published': {'message_id': {'type':'string','maxLength':32}},
               'chat_chat_reply': {'message_id': {'type':'string','maxLength':32},
                                   'text': {'type':'string','maxLength':280}}}
LIMIT = 4096


def start(bridge):
    token = os.environ.get('BRAINNET_SUPERVISOR_TOKEN', '')
    if len(token) < 32:
        return None
    approved_goal = os.environ.get('BRAINNET_SUPERVISOR_GOAL')
    lock = threading.Lock()
    runtime_instance_id = uuid.uuid4().hex
    task = {}
    submitted_at = None
    from remote_evaluation import RemoteEvaluation
    archive=None
    archive_path=os.getenv('BRAINNET_EVALUATION_ARCHIVE')
    if archive_path:
        from evaluation_archive import EvaluationArchive
        archive=EvaluationArchive(archive_path)
        archive.interrupt_pending()
    evaluation=RemoteEvaluation(lambda:bridge.get_conversation_status()['model'],archive=archive)

    def run(text):
        started = time.monotonic()
        try:
            result = bridge.send_command(text)
            budget = result.get('task_budget') or {}
            tab = result.get('browser_tab')
            if isinstance(tab,dict) and isinstance(tab.get('url'),str):
                bridge._push_event('aios:supervisor-tab', {'url':tab['url']})
            outcome = {'status': result.get('status'), 'task_id': budget.get('task_id'),
                       'plan': {key:value for key,value in (result.get('browser_goal') or {}).items()
                                if key in ('goal','method','steps','verification')},
                       'goal_verified': result.get('goal_verified') is True,
                       'dispatch_reported': result.get('dispatched') is True}
            if text in ('/supervisor-cursor-test','/supervisor-cursor-test 1','/supervisor-cursor-test 2') and isinstance(result.get('own_cursor'),dict):
                cursor = result['own_cursor']
                outcome['cursor'] = {key:cursor[key] for key in
                    ('before','after','physical_input_dispatched','window_position_verified') if key in cursor}
        except Exception:
            outcome = {'status': 'FAILED'}
        with lock:
            task.update(outcome, elapsed_ms=(time.monotonic()-started)*1000)

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_POST(self):
            nonlocal submitted_at
            self.connection.settimeout(3)
            port = self.server.server_port
            authorized = hmac.compare_digest(
                self.headers.get('Authorization', '').encode(), ('Bearer '+token).encode())
            if (self.path != '/supervisor' or self.headers.get('Origin') is not None
                    or self.headers.get('Host') != f'127.0.0.1:{port}' or not authorized):
                self.send_error(403)
                return
            try:
                length = int(self.headers.get('Content-Length', '0'))
                if not 0 < length <= LIMIT:
                    raise ValueError()
                request = json.loads(self.rfile.read(length))
                name = request['name']
                arguments = request.get('arguments', {})
                if not isinstance(arguments,dict) or set(arguments) != set(TOOL_FIELDS[name]):
                    raise ValueError()
            except (KeyError, TypeError, ValueError):
                self.send_error(400)
                return
            with lock:
                if name in ('eval_submit','eval_batch_submit'):
                    kernel=getattr(bridge,'_kernel',None)
                    task_lock=getattr(kernel,'_runtime_task_lock',None)
                    if task_lock is None or not getattr(kernel,'minimal_mode',False):
                        response={'status':'EVALUATION_UNAVAILABLE'}
                    else:
                        with task_lock:
                            if kernel._runtime_tasks or task.get('status')=='RUNNING':
                                response={'status':'KERNEL_BUSY'}
                            else:response=(evaluation.submit_batch(arguments) if name=='eval_batch_submit'
                                           else evaluation.submit(arguments))
                elif name in ('eval_result','eval_batch_result'):
                    from remote_evaluation import valid_id
                    key='batch_id' if name=='eval_batch_result' else 'trial_id'
                    lookup=evaluation.batch_result if name=='eval_batch_result' else evaluation.result
                    response=lookup(arguments[key]) if valid_id(arguments[key]) else {'status':'INVALID_REQUEST'}
                elif name in ('chat_chat_poll', 'chat_chat_published', 'chat_chat_reply'):
                    box = getattr(bridge, '_chat_chat_outbox', None)
                    if box is None:
                        response = {'ok': False, 'status': 'DISABLED'}
                    elif name == 'chat_chat_poll':
                        # Do not include the reply or any ordinary chat/history.
                        state = box.status()
                        response = {key:state[key] for key in ('ok','message','published')}
                    elif name == 'chat_chat_published':
                        response = box.mark_published(arguments['message_id'])
                    else:
                        response = box.receive_reply(arguments['message_id'], arguments['text'])
                elif name == 'submit_goal':
                    text = arguments['text']
                    cursor_allowed = (approved_goal=='/supervisor-cursor-test'
                        and os.getenv('BRAINNET_CONTROL_ALLOW_CURSOR_TEST')=='1'
                        and text in ('/supervisor-cursor-test 1','/supervisor-cursor-test 2'))
                    if not approved_goal or type(text) is not str or len(text)>300 or (text != approved_goal and not cursor_allowed):
                        response = {'status': 'BLOCKED', 'reason': 'GOAL_NOT_AUTHORIZED'}
                    else:
                        if evaluation.active():
                            response={'status':'KERNEL_BUSY'}
                        else:
                            if not task:
                                submitted_at = time.monotonic()
                                task['status'] = 'RUNNING'
                                threading.Thread(target=run,args=(text,),daemon=True).start()
                            response = dict(task)
                elif name == 'runtime_selftest':
                    kernel=getattr(bridge,'_kernel',None)
                    task_lock=getattr(kernel,'_runtime_task_lock',None)
                    if task_lock is None:
                        response={'status':'UNAVAILABLE'}
                    else:
                        with task_lock:
                            if kernel._runtime_tasks or evaluation.active() or task.get('status')=='RUNNING':
                                response={'status':'KERNEL_BUSY'}
                            else:
                                from runtime_selftest import run as run_selftest
                                response=run_selftest(type(bridge))
                                response['pid']=os.getpid()
                                response['runtime_instance_id']=runtime_instance_id
                elif name in ('observe_browser_structure','observe_browser_drawing'):
                    kernel=getattr(bridge,'_kernel',None)
                    task_lock=getattr(kernel,'_runtime_task_lock',None)
                    if task_lock is None:
                        response={'status':'UNAVAILABLE'}
                    else:
                        with task_lock:
                            if kernel._runtime_tasks or evaluation.active() or task.get('status')=='RUNNING':
                                response={'status':'KERNEL_BUSY'}
                            else:
                                from supervisor_browser_observation import observe_browser_structure,observe_browser_drawing
                                response=(observe_browser_drawing if name=='observe_browser_drawing' else observe_browser_structure)(bridge)
                elif name == 'observe_monitors':
                    from supervisor_monitor_observation import observe_monitors
                    response = observe_monitors()
                elif name in ('get_task','metrics','observe','get_plan','get_failure'):
                    response = dict(task) or {'status': 'NO_TASK'}
                    sequence = getattr(bridge,'_browser_goal_sequence',None)
                    if submitted_at is not None:
                        response['time_since_submission_ms'] = (time.monotonic()-submitted_at)*1000
                    if response.get('task_id') and sequence is not None and sequence.task_id == response['task_id']:
                        summary = sequence.summary()
                        response['browser'] = {key:summary[key] for key in
                            ('stage','observation_status','attempts','destination_observed','goal_verified',
                             'semantic_status','candidate_count','scroll_steps','rejections','recoveries',
                             'selection_receipts')}
                else:
                    kernel = getattr(bridge,'_kernel',None)
                    task_lock = getattr(kernel,'_runtime_task_lock',None)
                    active_tasks = None
                    if task_lock is not None:
                        with task_lock:
                            active_tasks = len(kernel._runtime_tasks)
                    sequence = getattr(bridge,'_browser_goal_sequence',None)
                    response = {'status': 'ONLINE', 'pid': os.getpid(),
                                'runtime_instance_id': runtime_instance_id,
                                'permissions': ['observe','synthetic_evaluation']+(['submit_once'] if approved_goal else []),
                                'active_tasks':active_tasks+int(evaluation.active()) if active_tasks is not None else None,
                                'browser_stage':sequence.summary()['stage'] if sequence else None,
                                'gui':getattr(bridge,'_gui_health',{'stage':'NO_RENDER_RECEIPT'})}
            if name == 'observe':
                from chat_chat_outbox import attach_to_observe
                response = attach_to_observe(
                    response, getattr(bridge, '_chat_chat_outbox', None), LIMIT)
            payload = json.dumps(response,ensure_ascii=False).encode()
            if len(payload)>65536:
                payload=b'{"status":"RESPONSE_LIMIT"}'
            self.send_response(200)
            self.send_header('Content-Type','application/json')
            self.send_header('Content-Length',str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)

    server = ThreadingHTTPServer(('127.0.0.1', int(os.getenv('BRAINNET_SUPERVISOR_PORT','5199'))),Handler)
    threading.Thread(target=server.serve_forever,daemon=True).start()
    return server


def mcp_request(method, params):
    if method == 'initialize':
        return {'protocolVersion':'2024-11-05','capabilities':{'tools':{}},
                'serverInfo':{'name':'brainnet-local','version':'0.1.0'}}
    if method == 'ping':
        return {}
    if method == 'tools/list':
        return {'tools':[{'name':name,'inputSchema':{'type':'object','properties':fields,
                         'required':list(fields),'additionalProperties':False}}
                         for name,fields in TOOL_FIELDS.items()]}
    if method != 'tools/call':
        raise KeyError(method)
    port = int(os.getenv('BRAINNET_SUPERVISOR_PORT','5199'))
    token = os.environ.get('BRAINNET_SUPERVISOR_TOKEN','')
    request = Request(f'http://127.0.0.1:{port}/supervisor', json.dumps(params).encode(),
                      {'Authorization':'Bearer '+token,'Content-Type':'application/json'})
    try:
        name=params.get('name')
        timeout=45 if name=='runtime_selftest' else (10 if name in ('observe_browser_structure','observe_browser_drawing') else 4)
        with build_opener(ProxyHandler({})).open(request,timeout=timeout) as reply:
            limit=65536 if name in ('eval_result','eval_batch_result','runtime_selftest') else LIMIT
            raw=reply.read(limit+1)
            if len(raw)>limit:return {'isError':True,'content':[{'type':'text','text':'RESPONSE_LIMIT'}]}
            payload=raw.decode()
        return {'content':[{'type':'text','text':payload}]}
    except OSError:
        return {'isError':True,'content':[{'type':'text','text':'Canal local indisponível ou acesso recusado.'}]}


if __name__ == '__main__':
    for line in sys.stdin:
        try:
            message = json.loads(line)
            if 'id' not in message:
                continue
            response = {'jsonrpc':'2.0','id':message['id']}
            try:
                response['result'] = mcp_request(message['method'],message.get('params',{}))
            except (KeyError,ValueError,TypeError):
                response['error'] = {'code':-32602,'message':'Método ou parâmetros inválidos'}
            print(json.dumps(response),flush=True)
        except (ValueError,TypeError):
            print(json.dumps({'jsonrpc':'2.0','id':None,'error':{'code':-32700,'message':'JSON inválido'}}),flush=True)
