"""Local, independent controller for one experimental BRAINNET process."""
import math
import ctypes
from ctypes import wintypes
import json
import os
import re
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import threading

import psutil

from git_startup_sync import ROOT, BRANCH, inspect_update
from update_policy import automatic_updates_enabled, update_authorized
from remote_supervisor import start_worker, mcp_request, worker_settings
import logging


SCRIPT = ROOT / 'BRAIN' / 'BRAINNET.py'


def approved_update_sha():
    """Local approval for exactly one immutable commit."""
    value = os.getenv('BRAINNET_REVIEWED_GIT_SHA', '')
    if value:
        return value if re.fullmatch('[a-f0-9]{40}', value) else None
    local = os.getenv('LOCALAPPDATA')
    if not local:
        return None
    path = Path(local) / 'BRAINNET' / 'Supervisao' / 'approved-sha.txt'
    try:
        with path.open('r', encoding='ascii') as source:
            value = source.read(64).strip()
    except (OSError, UnicodeError):
        return None
    return value if re.fullmatch('[a-f0-9]{40}', value) else None


def _check_channel(ready, rejected):
    """Read-only preflight. Never fetch commands or delay local launch past the deadline."""
    from remote_supervisor import API, NoRedirect, Request, build_opener, HTTPError
    settings = worker_settings()
    if not settings:
        return
    repo = 'allyfranch84-blip/BRAINNET-CONTROL'
    req = Request(API + '/repos/' + repo, headers={'Authorization':'Bearer ' + settings[0]})
    try:
        with build_opener(NoRedirect()).open(req, timeout=8) as response:
            data = json.load(response)
        if isinstance(data, dict) and data.get('visibility') == 'private' and data.get('full_name') == repo:
            ready.set()
    except HTTPError as exc:
        if exc.code == 401:
            rejected.set()
            print('[GitHub] HTTP 401. Canal privado suspenso nesta sessao.', flush=True)
    except (OSError, ValueError):
        pass


def _countdown(deadline, done):
    while not done.is_set():
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            return
        seconds = math.ceil(remaining)
        print(f'\r[GitHub] Inicio local em 00:{seconds:02d} se indisponivel.', end='', flush=True)
        done.wait(min(1.0, remaining))


class ExperimentalLifecycle:
    def __init__(self):
        self.process = None
        self.initial_sync = False
        self.channel_rejected = threading.Event()
        self.version = None
        self.controller_version = subprocess.check_output(
            ['git','-C',str(ROOT),'rev-parse','HEAD'],text=True,timeout=5).strip()
        self.lock = threading.RLock()
        self.reload_requested = threading.Event()
        self.scratch = Path(tempfile.mkdtemp(prefix='brainnet-lifecycle-'))
        from evaluation_archive import path_for_controller
        self.evaluation_archive_path=path_for_controller()
        self.services = None
        if os.getenv('BRAINNET_CONTROL_MANAGE_SERVICES')=='1':
            from managed_services import ManagedServices
            self.services = ManagedServices(ROOT, self.scratch)

    def status(self):
        active = self.process is not None and self.process.poll() is None
        return {'status':'RUNNING' if active else 'STOPPED',
                'launcher_pid':self.process.pid if active else None,
                'launch_sha':self.version if active else None,
                'controller_sha':self.controller_version,
                'automatic_updates':automatic_updates_enabled()}

    def start(self):
        if self.status()['status']=='RUNNING':
            return self.status()
        for process in psutil.process_iter(['name','cmdline']):
            args = process.info['cmdline'] or []
            if ((process.info['name'] or '').lower().startswith('python')
                    and any(Path(arg).name.lower()=='brainnet.py' for arg in args)):
                return {'status':'OTHER_KERNEL_ACTIVE'}
        if len(os.getenv('BRAINNET_SUPERVISOR_TOKEN',''))<32:
            return {'status':'LOCAL_PAIRING_REQUIRED'}
        # A single network budget for the complete startup sync, including
        # an approved second fetch. Local service startup has its own budget.
        deadline=time.monotonic()+30.0
        first = self.initial_sync
        self.initial_sync = False
        ready, done = threading.Event(), threading.Event()
        if first:
            timer = threading.Thread(target=_countdown, args=(deadline, done), daemon=True)
            timer.start()
            threading.Thread(target=_check_channel, args=(ready, self.channel_rejected), daemon=True).start()
        try:
            result = self._sync_startup(deadline)
            if result['status'] != 'START_ALLOWED':
                return result
            update = result['git']
            if first:
                offline = update['status'] == 'OFFLINE_LOCAL_READY'
                signal = done if offline else ready
                signal.wait(max(0, deadline - time.monotonic()))
        finally:
            if first:
                done.set()
                timer.join()
                print(flush=True)
        if first and (offline or not ready.is_set()):
            print('[GitHub] 00:00 | Iniciando BRAINNET local. Ctrl+C encerra o supervisor.', flush=True)
            # The checkout may have changed while the countdown was visible.
            check = inspect_update(startup_deadline=0, offline_fallback=True)
            if check.get('status') != 'OFFLINE_LOCAL_READY' or check.get('local') != update['local']:
                return {'status':'GIT_START_PRECONDITION_FAILED','git':check}
        if self.services is not None:
            service_state = self.services.ensure()
            if not service_state['ok']:
                return {'status':'SERVICES_NOT_READY','services':service_state,'git':update}
        env = {**os.environ,'BRAINNET_MINIMAL':'1','BRAINNET_MANAGE_INFERENCE':'0',
               'BRAINNET_GLOBAL_PROPRIOCEPTION':'0','BRAINNET_ADAPTIVE_OBSERVE':'0',
               'BRAINNET_CONTROL_ENABLED':'0','BRAINNET_MINIMAL_GUI_PORT':'5198',
               'LOCALAPPDATA':str(self.scratch),'APPDATA':str(self.scratch)}
        # Keep the existing structural schema store across supervisor
        # scratch-directory rotations; never migrate raw captures or chats.
        if os.environ.get('LOCALAPPDATA'):
            env.setdefault('BRAINNET_UI_CONCEPT_SCHEMA_PATH',str(Path(os.environ['LOCALAPPDATA'])/'BRAINNET'/'ui_concept_schemas_v1.json'))
        from embedded_browser import browser_profile_path
        env['BRAINNET_BROWSER_PROFILE']=str(browser_profile_path())
        if self.evaluation_archive_path is not None:
            env['BRAINNET_EVALUATION_ARCHIVE']=str(self.evaluation_archive_path)
            env['BRAINNET_EDITOR_REVIEW_DIR']=str(self.evaluation_archive_path.parent/'EditorDrafts')
        # Passive structural observation only. No new motor authorization.
        env.setdefault('BRAINNET_PERCEPTUAL_PRESENT','1')
        # User-requested GENESIS for this supervised desktop profile only.
        # Explicit local opt-out is inherited unchanged on controller reload.
        env.setdefault('BRAINNET_GENESIS_AUTOSTART','1')
        env.setdefault('BRAINNET_GENISIS_CONTINUITY','1')
        env.pop('BRAINNET_CONTROL_TOKEN',None)
        env.pop('BRAINNET_SUPERVISOR_GOAL',None)
        if env.get('BRAINNET_CONTROL_ALLOW_CURSOR_TEST')=='1':
            env['BRAINNET_SUPERVISOR_GOAL']='/supervisor-cursor-test'
        self.version = subprocess.check_output(
            ['git','-C',str(ROOT),'rev-parse','HEAD'],text=True,timeout=5).strip()
        if self.version!=update.get('local'):
            return {'status':'GIT_START_PRECONDITION_FAILED','git':update,'reason':'LOCAL_HEAD_CHANGED'}
        with (self.scratch/'kernel.log').open('ab') as log:
            self.process = subprocess.Popen([sys.executable,str(SCRIPT)],cwd=self.scratch,
                                            env=env,stdout=log,stderr=log)
        return {**self.status(),'ready_verified':False,'git':update}

    def _sync_startup(self, deadline):
        kwargs=dict(startup_deadline=deadline,offline_fallback=True)
        if automatic_updates_enabled():
            update = inspect_update(restore_startup_document=True,**kwargs)
            if (update.get('status')=='UPDATE_AVAILABLE' and update.get('branch')==BRANCH
                    and update.get('dirty') is False and update.get('ahead')==0
                    and update_authorized(update.get('remote'),approved_update_sha())):
                update = inspect_update(reviewed_sha=update['remote'],**kwargs)
            if update.get('status')!='OFFLINE_LOCAL_READY' and (
                    update.get('status') not in ('UPDATED','CURRENT_OR_AHEAD')
                    or update.get('ahead')!=0 or update.get('branch')!=BRANCH):
                return {'status':'GIT_START_PRECONDITION_FAILED','git':update}
        else:
            update = inspect_update(reviewed_sha=approved_update_sha(),restore_startup_document=True,**kwargs)
        if update.get('status')=='OFFLINE_LOCAL_READY':
            logging.getLogger('experimental-lifecycle').info('[STARTUP] local checkout, remote unavailable; no update applied')
        if update.get('status') not in ('OFFLINE_LOCAL_READY','UPDATED','CURRENT_OR_AHEAD','UPDATE_AVAILABLE') or update.get('branch')!=BRANCH:
            return {'status':'GIT_START_PRECONDITION_FAILED','git':update}
        if (update.get('status')=='UPDATED' and os.getenv('BRAINNET_CONTROL_RELOAD_PROTOCOL')=='1'
                and self.controller_version!=update.get('local')):
            return {'status':'UPDATED_RELOAD_PENDING','git':update}
        if update.get('dirty') or update.get('status') in ('DIVERGED','UNEXPECTED_ORIGIN','CHECK_UNAVAILABLE'):
            return {'status':'GIT_START_PRECONDITION_FAILED','git':update}
        return {'status':'START_ALLOWED','git':update}

    def stop(self):
        if self.status()['status']=='STOPPED':
            return self.status()
        owner = psutil.Process(self.process.pid)
        owned_ids = {owner.pid,*(child.pid for child in owner.children(recursive=True))}
        user32 = ctypes.windll.user32
        callback_type = ctypes.WINFUNCTYPE(wintypes.BOOL,wintypes.HWND,wintypes.LPARAM)
        user32.EnumWindows.argtypes = (callback_type,wintypes.LPARAM)
        user32.GetWindowThreadProcessId.argtypes = (wintypes.HWND,ctypes.POINTER(wintypes.DWORD))
        user32.GetWindowTextW.argtypes = (wintypes.HWND,wintypes.LPWSTR,ctypes.c_int)
        user32.PostMessageW.argtypes = (wintypes.HWND,wintypes.UINT,wintypes.WPARAM,wintypes.LPARAM)
        sent = []

        @callback_type
        def close_window(hwnd, _):
            pid = wintypes.DWORD()
            user32.GetWindowThreadProcessId(hwnd,ctypes.byref(pid))
            title = ctypes.create_unicode_buffer(180)
            user32.GetWindowTextW(hwnd,title,len(title))
            if pid.value in owned_ids and title.value.startswith('BRAINNET V8 - Master Shell'):
                sent.append(bool(user32.PostMessageW(hwnd,0x0010,0,0)))
            return True

        user32.EnumWindows(close_window,0)
        if not any(sent):
            return {'status':'OWNED_WINDOW_UNAVAILABLE'}
        try:
            self.process.wait(timeout=25)
        except subprocess.TimeoutExpired:
            return {'status':'SHUTDOWN_UNCONFIRMED'}
        return self.status()

    def execute(self, request):
        with self.lock:
            return self._execute(request)

    def remote(self, request):
        with self.lock:
            tool = request['tool']
            if tool=='lifecycle_status':
                status = self.status()
                if status['status']=='RUNNING':
                    status['kernel']=mcp_request('tools/call',{'name':'status','arguments':{}})
                if self.services is not None:
                    status['services'] = self.services.status()
                return status
            if tool=='check_update':
                return self._execute({'action':tool})
            if tool=='move_owned_cursor':
                if os.getenv('BRAINNET_CONTROL_ALLOW_CURSOR_TEST')!='1' or self.status()['status']!='RUNNING':
                    return {'status':'CURSOR_TEST_NOT_AUTHORIZED'}
                selector=request.get('monitor')
                if selector is not None and (type(selector) is not int or selector not in (1,2)):
                    return {'status':'INVALID_MONITOR'}
                text='/supervisor-cursor-test' if selector is None else f'/supervisor-cursor-test {selector}'
                return mcp_request('tools/call',{'name':'submit_goal','arguments':{'text':text}})
            if tool in ('restart','apply_reviewed') and os.getenv('BRAINNET_CONTROL_ALLOW_RESTART')!='1':
                return {'status':'RESTART_NOT_AUTHORIZED'}
            if tool in ('restart','apply_reviewed') and self.status()['status']=='RUNNING':
                reply = mcp_request('tools/call',{'name':'status','arguments':{}})
                if reply.get('isError'):
                    return {'status':'KERNEL_STATE_UNCONFIRMED'}
                current = json.loads(reply['content'][0]['text'])
                if current.get('active_tasks')!=0 or current.get('browser_stage') is not None:
                    return {'status':'KERNEL_NOT_IDLE'}
            if tool=='restart':
                plan = inspect_update(restore_startup_document=True)
                if plan.get('dirty') or plan.get('branch')!='review/moac-integracao-cotidiana' or plan.get('ahead')!=0:
                    return {'status':'RESTART_PRECONDITION_FAILED','git':plan}
                if plan.get('status')=='UPDATE_AVAILABLE' and not update_authorized(plan.get('remote'),approved_update_sha()):
                    return {'status':'UPDATE_NOT_AUTHORIZED','git':plan}
                if plan.get('status') not in ('UPDATE_AVAILABLE','CURRENT_OR_AHEAD'):
                    return {'status':'RESTART_PRECONDITION_FAILED','git':plan}
                if plan.get('status')=='UPDATE_AVAILABLE' and automatic_updates_enabled():
                    return self.remote({'tool':'apply_reviewed','sha':plan['remote']})
            if tool=='apply_reviewed':
                sha = request['sha']
                if not update_authorized(sha,approved_update_sha()):
                    return {'status':'UPDATE_NOT_AUTHORIZED'}
                plan = inspect_update()
                if (plan.get('status')!='UPDATE_AVAILABLE' or plan.get('dirty')
                        or plan.get('branch')!='review/moac-integracao-cotidiana'
                        or plan.get('remote')!=sha):
                    return {'status':'UPDATE_PRECONDITION_FAILED','git':plan}
                stopped = self.stop()
                if stopped['status']!='STOPPED':
                    return stopped
                update = self._execute({'action':tool,'sha':sha})
                if update['status']=='UPDATED':
                    if (os.getenv('BRAINNET_CONTROL_RELOAD_PROTOCOL')=='1'
                            and self.controller_version!=sha):
                        return {'status':'UPDATED_RELOAD_PENDING','git':update,'reload_controller':True}
                    vite = self.services.restart_owned_vite() if self.services is not None else 'NOT_MANAGED'
                    if vite not in ('READY','VITE_NOT_OWNED','NOT_MANAGED'):
                        return {'status':'VITE_RESTART_FAILED','git':update,'vite_restart':vite}
                    return {'status':'UPDATED','git':update,'vite_restart':vite,'kernel':self.start()}
                return update
            return self._execute({'action':tool,'sha':request.get('sha')})

    def auto_update_tick(self):
        """Only the local opt-in can schedule a periodic branch update."""
        if not automatic_updates_enabled():
            return None
        with self.lock:
            if self.status()['status']!='RUNNING':
                return None
            plan=inspect_update()
            if (plan.get('status')!='UPDATE_AVAILABLE' or plan.get('branch')!=BRANCH
                    or plan.get('dirty') is not False or plan.get('ahead')!=0):
                return None
            return self.remote({'tool':'apply_reviewed','sha':plan['remote']})

    def _execute(self, request):
        action = request.get('action')
        if action=='status':
            return self.status()
        if action=='start':
            return self.start()
        if action=='stop':
            return self.stop()
        if action=='restart':
            result = self.stop()
            return self.start() if result['status']=='STOPPED' else result
        if action=='check_update':
            return inspect_update()
        if action=='apply_reviewed':
            sha = request.get('sha')
            if (self.status()['status']!='STOPPED' or not isinstance(sha,str)
                    or not update_authorized(sha,approved_update_sha())):
                return {'status':'UPDATE_NOT_AUTHORIZED'}
            return inspect_update(reviewed_sha=sha)
        return {'status':'UNSUPPORTED_ACTION'}


def acquire_controller_lease():
    """Keep at most one controller in this Windows interactive session."""
    kernel32 = ctypes.WinDLL('kernel32', use_last_error=True)
    kernel32.CreateMutexW.argtypes = (ctypes.c_void_p, wintypes.BOOL, wintypes.LPCWSTR)
    kernel32.CreateMutexW.restype = wintypes.HANDLE
    kernel32.CloseHandle.argtypes = (wintypes.HANDLE,)
    kernel32.CloseHandle.restype = wintypes.BOOL
    ctypes.set_last_error(0)
    handle = kernel32.CreateMutexW(None, False, r'Local\BRAINNET.ExperimentalLifecycle.v1')
    error = ctypes.get_last_error()
    if not handle:
        raise ctypes.WinError(error)
    if error == 183:  # ERROR_ALREADY_EXISTS
        kernel32.CloseHandle(handle)
        return None
    return kernel32, handle


def main():
    if os.name!='nt':
        raise SystemExit('O controlador experimental exige Windows')
    serve = sys.argv[1:] == ['--serve']
    if serve and worker_settings() is None and os.getenv('BRAINNET_CONTROL_ENABLED') != '0':
        raise SystemExit('Configure o canal privado antes de iniciar o supervisor')
    lease = acquire_controller_lease()
    if lease is None:
        print('CONTROLADOR_JA_ATIVO: nao foi iniciado outro Kernel nem servidor.', flush=True)
        return
    lifecycle = None
    worker = None
    gateway = None
    try:
        lifecycle = ExperimentalLifecycle()
        if serve:
            lifecycle.initial_sync = True
            initial = lifecycle.execute({'action':'start'})
            print(json.dumps(initial), flush=True)
            if initial.get('status')=='UPDATED_RELOAD_PENDING':
                raise SystemExit(75)
            if initial.get('status') not in ('RUNNING','SERVICES_NOT_READY'):
                # Other-kernel / invalid-pairing failures must never start
                # a competing worker. A service-only failure may remain
                # reachable under the single controller lease.
                raise SystemExit(1)
            if initial.get('status') == 'SERVICES_NOT_READY':
                print('Supervisor em modo degradado: diagnostico remoto disponivel; sem Kernel.', flush=True)
            from control_gateway import start_gateway
            try:
                gateway=start_gateway(lifecycle)
            except OSError:
                logging.getLogger('experimental-lifecycle').warning('Gateway local indisponivel; usando mailbox.')
            if not lifecycle.channel_rejected.is_set():
                worker = start_worker(logging.getLogger('experimental-lifecycle'), lifecycle)
            next_update=time.monotonic()+60
            # The controller owns the GUI. A mailbox failure must not close its services.
            while not lifecycle.reload_requested.wait(1):
                if worker and not worker[1].is_alive():
                    print('[GitHub] Canal privado parado. Supervisor local ativo.', flush=True)
                    worker = None
                if time.monotonic()>=next_update:
                    next_update=time.monotonic()+60
                    with lifecycle.lock:
                        if lifecycle.reload_requested.is_set():break
                        try:
                            result=lifecycle.auto_update_tick()
                            if result is not None:
                                logging.getLogger('experimental-lifecycle').info('[AUTO_UPDATE] %s',result)
                            if result and result.get('status')=='UPDATED_RELOAD_PENDING':
                                lifecycle.reload_requested.set()
                        except Exception as exc:
                            logging.getLogger('experimental-lifecycle').warning('[AUTO_UPDATE] %s',type(exc).__name__)
            if lifecycle.reload_requested.is_set():
                raise SystemExit(75)
            return
        worker = start_worker(logging.getLogger('experimental-lifecycle'), lifecycle)
        for line in sys.stdin:
            started = time.monotonic()
            try:
                request = json.loads(line)
                reply = lifecycle.execute(request)
            except (ValueError,AttributeError,OSError,psutil.Error,subprocess.SubprocessError) as exc:
                reply = {'status':'FAILED','error':type(exc).__name__}
            print(json.dumps({**reply,'elapsed_ms':(time.monotonic()-started)*1000}),flush=True)
    finally:
        try:
            if worker:
                worker[0].set()
                worker[1].join(timeout=2)
            if gateway is not None:
                gateway.shutdown()
                gateway.server_close()
            if lifecycle is not None:
                lifecycle.stop()
                if lifecycle.services is not None:
                    lifecycle.services.close()
        finally:
            lease[0].CloseHandle(lease[1])


if __name__=='__main__':
    main()
