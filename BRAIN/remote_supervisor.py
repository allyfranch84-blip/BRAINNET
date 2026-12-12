"""Opt-in GitHub issue mailbox for restricted, read-only BRAINNET supervision."""
import argparse
from datetime import datetime
import json
import os
import re
import threading
import time
from urllib.request import HTTPRedirectHandler, Request, build_opener
from urllib.error import HTTPError

from local_supervisor import mcp_request
from control_dispatch import RUNTIME_READ,dispatch_runtime
from remote_evaluation import valid_submission,valid_id,valid_batch
from chat_chat_outbox import valid_text
from chat_chat_transport import publish_pending, list_bounded_comments


READ_ONLY = frozenset({'status', 'capabilities', 'observe', 'get_plan',
                       'get_task', 'get_failure', 'metrics', 'observe_monitors','observe_browser_structure','observe_browser_drawing','runtime_selftest'})
LIFECYCLE_READ = frozenset({'lifecycle_status', 'check_update'})
LIFECYCLE_EFFECTS = frozenset({'restart', 'apply_reviewed', 'move_owned_cursor'})
API = 'https://api.github.com'


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def validate_request(comment, *, author_id, session, now, lifecycle=False):
    """Accept only attributed, fresh requests for this experimental session."""
    body = comment.get('body')
    if (comment.get('user', {}).get('id') != author_id
            or not isinstance(body, str) or len(body) > 4096
            or comment.get('created_at') != comment.get('updated_at')):
        return None
    try:
        request = json.loads(body)
        created = datetime.fromisoformat(comment['created_at'].replace('Z', '+00:00'))
        if created.utcoffset() is None:
            return None
        created_at = created.timestamp()
    except (ValueError, KeyError, AttributeError):
        return None
    if not isinstance(request, dict) or not isinstance(request.get('tool'),str):
        return None
    tool = request['tool']
    if tool!='eval_batch_submit' and len(body)>1024:return None
    fields = {'session','tool','expires'}
    if lifecycle and tool=='move_owned_cursor' and 'monitor' in request:
        fields.add('monitor')
    if lifecycle and tool=='apply_reviewed':
        fields.add('sha')
    if lifecycle and tool=='chat_chat_reply':
        fields.update(('message_id','text'))
    if lifecycle and tool=='eval_submit':
        fields.update(('trial_id','dialogue_id','mode','text'))
    if lifecycle and tool=='eval_result':fields.add('trial_id')
    if lifecycle and tool=='eval_batch_submit':fields.update(('batch_id','dialogue_id','shared_context','items'))
    if lifecycle and tool=='eval_batch_result':fields.add('batch_id')
    if set(request)!=fields:
        return None
    allowed = READ_ONLY | (LIFECYCLE_READ | LIFECYCLE_EFFECTS | {'chat_chat_reply','eval_submit','eval_result','eval_batch_submit','eval_batch_result'} if lifecycle else frozenset())
    if (request['session'] != session or not isinstance(request['tool'], str)
            or tool not in allowed or type(request['expires']) is not int
            or not created_at <= now < request['expires'] <= created_at + 300):
        return None
    if tool=='move_owned_cursor' and 'monitor' in request and (type(request['monitor']) is not int or request['monitor'] not in (1,2)):
        return None
    if tool=='apply_reviewed' and not re.fullmatch('[a-f0-9]{40}',str(request['sha'])):
        return None
    if tool=='chat_chat_reply' and (type(request['message_id']) is not str
            or not re.fullmatch('[a-f0-9]{32}',request['message_id'])
            or not valid_text(request['text'])):
        return None
    if tool=='eval_submit' and not valid_submission(request):return None
    if tool=='eval_result' and not valid_id(request.get('trial_id')):return None
    if tool=='eval_batch_submit' and not valid_batch(request):return None
    if tool=='eval_batch_result' and not valid_id(request.get('batch_id')):return None
    if tool=='eval_batch_submit':
        args={key:request[key] for key in ('batch_id','dialogue_id','shared_context','items')}
        if len(json.dumps({'name':tool,'arguments':args}).encode())>4096:return None
    return request


def synchronize(owner, issue, token, author_id, session, lifecycle=None):
    """Run one polling cycle. The Kernel client exposes only bounded receipts."""
    repo = f'/repos/{owner}/BRAINNET-CONTROL'

    def api(path, payload=None):
        req = Request(API + path, data=json.dumps(payload).encode() if payload else None,
                      headers={'Authorization': 'Bearer '+token, 'Accept': 'application/vnd.github+json',
                               'Content-Type': 'application/json'})
        with build_opener(NoRedirect()).open(req, timeout=8) as response:
            return json.load(response)

    account_id = api('/user')['id']
    metadata = api(repo)
    if metadata.get('visibility') != 'private' or metadata['full_name'].casefold() != (
            owner+'/BRAINNET-CONTROL').casefold():
        raise RuntimeError('Canal privado não confirmado')
    path = f'{repo}/issues/{issue}/comments'
    comments = list_bounded_comments(api, path)
    if lifecycle is not None and getattr(lifecycle,'evaluation_archive_path',None) is not None and not getattr(lifecycle,'evaluation_history_recovered',False):
        from evaluation_archive import EvaluationArchive,recover_mailbox
        recover_mailbox(EvaluationArchive(lifecycle.evaluation_archive_path),comments,account_id,validate_request,author_id,session)
        lifecycle.evaluation_history_recovered=True
    processed = set()
    for comment in comments:
        if comment.get('user', {}).get('id') == account_id:
            match = re.match(r'^<!-- brainnet-(?:receipt|claim):(\d+) -->', comment.get('body') or '')
            if match:
                processed.add(int(match[1]))
    for comment in comments:
        if comment['id'] in processed:
            continue
        request = validate_request(comment, author_id=author_id, session=session, now=time.time(),
                                   lifecycle=lifecycle is not None)
        if request is None:
            continue
        # A controller update may not interrupt claim/dispatch/receipt.
        # Lock only the validated command, not the polling HTTP reads.
        from contextlib import nullcontext
        guard=lifecycle.lock if lifecycle is not None else nullcontext()
        with guard:
            if lifecycle is not None and lifecycle.reload_requested.is_set():return False
            if time.time()>=request['expires']:continue
            return dispatch_comment(api,path,comment,request,lifecycle)
    if lifecycle is not None and lifecycle.status()['status']=='RUNNING':
        return publish_pending(api, path, comments, account_id, session, mcp_request)
    return False


def dispatch_comment(api,path,comment,request,lifecycle):
        started = time.monotonic()
        tool = request['tool']
        if tool in LIFECYCLE_EFFECTS or tool in ('eval_submit','eval_batch_submit'):
            # Claim before dispatch. An interrupted write must not replay an effect.
            api(path, {'body':f'<!-- brainnet-claim:{comment["id"]} -->'})
        if tool in LIFECYCLE_READ or tool in LIFECYCLE_EFFECTS:
            response = (dispatch_runtime(request,lifecycle) if tool=='move_owned_cursor'
                        else lifecycle.remote(request))
            receipt = {'content':[{'type':'text','text':json.dumps(response)}]}
        elif tool == 'chat_chat_reply':
            receipt = kernel_independent_receipt('tools/call', {'name':tool,
                'arguments':{'message_id':request['message_id'],'text':request['text']}})
        elif tool in RUNTIME_READ or tool in ('eval_submit','eval_result','eval_batch_submit','eval_batch_result'):
            receipt = dispatch_runtime(request,lifecycle)
            if receipt.get('isError'):
                failure = ({'status':'SELFTEST_RECEIPT_UNAVAILABLE','execution_confirmed':False}
                           if tool=='runtime_selftest' else {'status':'KERNEL_UNREACHABLE'})
                receipt = {'content':[{'type':'text','text':json.dumps(failure)}]}
        else:
            receipt = kernel_independent_receipt('tools/call', {'name':tool,'arguments':{}})
        payload = {'request_id': comment['id'], 'tool': request['tool'],
                   'mcp_roundtrip_ms': round((time.monotonic()-started)*1000, 2),
                   'receipt': receipt}
        body = f'<!-- brainnet-receipt:{comment["id"]} -->\n\n'+json.dumps(payload, ensure_ascii=False)
        api(path, {'body': body})
        if (tool in ('apply_reviewed','restart') and lifecycle is not None
                and response.get('status')=='UPDATED_RELOAD_PENDING'
                and response.get('reload_controller') is True):
            lifecycle.reload_requested.set()
        return True


def worker_settings():
    """Validate local opt-in without creating a polling thread."""
    if os.getenv('BRAINNET_CONTROL_ENABLED') != '1':
        return None
    token = os.getenv('BRAINNET_CONTROL_TOKEN')
    session = os.getenv('BRAINNET_CONTROL_SESSION', '')
    try:
        issue = int(os.getenv('BRAINNET_CONTROL_ISSUE', '1'))
        author = int(os.getenv('BRAINNET_CONTROL_AUTHOR_ID', '0'))
        interval = int(os.getenv('BRAINNET_CONTROL_INTERVAL', '15'))
    except ValueError:
        return None
    if not token or not re.fullmatch(r'[a-zA-Z0-9_-]{16,64}', session) or min(issue,author)<1 or not 5<=interval<=3600:
        return None
    return token, session, issue, author, interval


def start_worker(logger, lifecycle=None):
    """Poll only when the local operator explicitly configured this session."""
    settings = worker_settings()
    if settings is None:
        return None
    token, session, issue, author, interval = settings
    stop = threading.Event()

    def run():
        delay = interval
        while not stop.is_set():
            try:
                processed = synchronize('allyfranch84-blip',issue,token,author,session,lifecycle)
                if lifecycle is not None and getattr(lifecycle,'reload_requested',None) is not None and lifecycle.reload_requested.is_set():
                    return
                delay = interval
            except HTTPError as exc:
                if exc.code == 401:
                    logger.warning('[REMOTE_SUPERVISOR] GitHub HTTP 401: credencial recusada. Reconfigure o canal privado. Sincronização suspensa.')
                    return
                logger.warning('[REMOTE_SUPERVISOR] GitHub HTTP %s',exc.code)
                delay = max(60,interval)
            except (OSError, RuntimeError, ValueError, KeyError) as exc:
                logger.warning('[REMOTE_SUPERVISOR] %s',type(exc).__name__)
                delay = max(60,interval)
            stop.wait(delay)

    worker = threading.Thread(target=run,name='brainnet-remote-supervisor',daemon=True)
    worker.start()
    return stop,worker


def kernel_independent_receipt(method, params):
    """Keep the private mailbox responsive when the local Kernel is absent."""
    result = mcp_request(method, params)
    if result.get('isError'):
        return {'content':[{'type':'text','text':json.dumps({
            'status':'KERNEL_UNREACHABLE','supervisor':'ONLINE','authorized_effects':[]})}]}
    return result


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--owner', required=True)
    parser.add_argument('--issue', type=int, required=True)
    parser.add_argument('--author-id', type=int, required=True)
    parser.add_argument('--interval', type=int, default=0,
                        help='Polling interval in seconds (minimum 30); zero runs once.')
    args = parser.parse_args()
    token = os.environ.get('BRAINNET_CONTROL_TOKEN')
    session = os.environ.get('BRAINNET_CONTROL_SESSION', '')
    if (os.environ.get('BRAINNET_CONTROL_ENABLED') != '1' or not token
            or not re.fullmatch(r'[a-zA-Z0-9-]{1,39}', args.owner)
            or args.issue < 1 or args.author_id < 1
            or (args.interval != 0 and not 30 <= args.interval <= 3600)
            or not re.fullmatch(r'[a-zA-Z0-9_-]{16,64}', session)):
        parser.error('Canal desativado ou configuração incompleta')
    try:
        while True:
            if synchronize(args.owner, args.issue, token, args.author_id, session):
                print('Recibo publicado', flush=True)
            if args.interval == 0:
                break
            time.sleep(args.interval)
    except KeyboardInterrupt:
        print('Sincronização encerrada', flush=True)


if __name__ == '__main__':
    main()
