"""Local, independent controller for one experimental BRAINNET process."""
import ctypes
from ctypes import wintypes
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import threading

import psutil

from git_startup_sync import ROOT, inspect_update
from remote_supervisor import start_worker, mcp_request
import logging


SCRIPT = ROOT / 'BRAIN' / 'BRAINNET.py'


class ExperimentalLifecycle:
    def __init__(self):
        self.process = None
        self.version = None
        self.lock = threading.RLock()
        self.scratch = Path(tempfile.mkdtemp(prefix='brainnet-lifecycle-'))

    def status(self):
        active = self.process is not None and self.process.poll() is None
        return {'status':'RUNNING' if active else 'STOPPED',
                'launcher_pid':self.process.pid if active else None,
                'launch_sha':self.version if active else None}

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
        env = {**os.environ,'BRAINNET_MINIMAL':'1','BRAINNET_MANAGE_INFERENCE':'0',
               'BRAINNET_GLOBAL_PROPRIOCEPTION':'0','BRAINNET_ADAPTIVE_OBSERVE':'0',
               'BRAINNET_CONTROL_ENABLED':'0','BRAINNET_MINIMAL_GUI_PORT':'5198',
               'LOCALAPPDATA':str(self.scratch),'APPDATA':str(self.scratch)}
        env.pop('BRAINNET_CONTROL_TOKEN',None)
        env.pop('BRAINNET_SUPERVISOR_GOAL',None)
        if env.get('BRAINNET_CONTROL_ALLOW_CURSOR_TEST')=='1':
            env['BRAINNET_SUPERVISOR_GOAL']='/supervisor-cursor-test'
        self.version = subprocess.check_output(
            ['git','-C',str(ROOT),'rev-parse','HEAD'],text=True,timeout=5).strip()
        with (self.scratch/'kernel.log').open('ab') as log:
            self.process = subprocess.Popen([sys.executable,str(SCRIPT)],cwd=self.scratch,
                                            env=env,stdout=log,stderr=log)
        return {**self.status(),'ready_verified':False}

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
                return status
            if tool=='check_update':
                return self._execute({'action':tool})
            if tool=='move_owned_cursor':
                if os.getenv('BRAINNET_CONTROL_ALLOW_CURSOR_TEST')!='1' or self.status()['status']!='RUNNING':
                    return {'status':'CURSOR_TEST_NOT_AUTHORIZED'}
                return mcp_request('tools/call',{'name':'submit_goal',
                                                'arguments':{'text':'/supervisor-cursor-test'}})
            if tool=='restart' and os.getenv('BRAINNET_CONTROL_ALLOW_RESTART')!='1':
                return {'status':'RESTART_NOT_AUTHORIZED'}
            if tool in ('restart','apply_reviewed') and self.status()['status']=='RUNNING':
                reply = mcp_request('tools/call',{'name':'status','arguments':{}})
                if reply.get('isError'):
                    return {'status':'KERNEL_STATE_UNCONFIRMED'}
                current = json.loads(reply['content'][0]['text'])
                if current.get('active_tasks')!=0 or current.get('browser_stage') is not None:
                    return {'status':'KERNEL_NOT_IDLE'}
            if tool=='apply_reviewed':
                sha = request['sha']
                if sha!=os.getenv('BRAINNET_REVIEWED_GIT_SHA'):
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
                    return {'status':'UPDATED','git':update,'kernel':self.start()}
                return update
            return self._execute({'action':tool,'sha':request.get('sha')})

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
                    or not sha or sha!=os.getenv('BRAINNET_REVIEWED_GIT_SHA')):
                return {'status':'UPDATE_NOT_AUTHORIZED'}
            return inspect_update(reviewed_sha=sha)
        return {'status':'UNSUPPORTED_ACTION'}


def main():
    if os.name!='nt':
        raise SystemExit('O controlador experimental exige Windows')
    lifecycle = ExperimentalLifecycle()
    worker = start_worker(logging.getLogger('experimental-lifecycle'),lifecycle)
    try:
        if sys.argv[1:] == ['--serve']:
            if worker is None:
                raise SystemExit('Configure o canal privado antes de iniciar o supervisor')
            print(json.dumps(lifecycle.execute({'action':'start'})),flush=True)
            while worker[1].is_alive():
                worker[1].join(timeout=1)
            return
        for line in sys.stdin:
            started = time.monotonic()
            try:
                request = json.loads(line)
                reply = lifecycle.execute(request)
            except (ValueError,AttributeError,OSError,psutil.Error,subprocess.SubprocessError) as exc:
                reply = {'status':'FAILED','error':type(exc).__name__}
            print(json.dumps({**reply,'elapsed_ms':(time.monotonic()-started)*1000}),flush=True)
    finally:
        if worker:
            worker[0].set()
            worker[1].join(timeout=2)
        lifecycle.stop()


if __name__=='__main__':
    main()
