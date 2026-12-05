"""Human-controlled local PowerShell session; never part of agent or remote tools.

Optional pywinpty provides a native Windows pseudo-console. The dependency-free
fallback is a persistent PowerShell process with redirected stdin/stdout.
Neither mode is exposed through the supervisor, browser worker, model or chat.
"""
import codecs
import os
from pathlib import Path
import subprocess
import threading
import time
import uuid
from collections import deque

ROOT=Path(__file__).resolve().parent.parent
MAX_OUTPUT=192000
MAX_INPUT=16384
SESSION_LOCK=threading.RLock()
SESSION=None

def executable():
    root=os.environ.get('SystemRoot',r'C:\Windows')
    path=Path(root)/'System32'/'WindowsPowerShell'/'v1.0'/'powershell.exe'
    if os.name!='nt' or not path.is_file():raise ValueError('POWERSHELL_UNAVAILABLE')
    return str(path)

def shell_env():
    # Inherit normal user development environment but not Brainnet secrets.
    return {k:v for k,v in os.environ.items() if not k.upper().startswith(('BRAINNET_','OPENAI_','ANTHROPIC_','GITHUB_','GH_TOKEN','OLLAMA_API_KEY'))}

class PowerShellSession:
    def __init__(self,exe,root):
        self.id=uuid.uuid4().hex
        self.root=str(root)
        self.lock=threading.RLock()
        self.write_lock=threading.Lock()
        self.rows=deque()
        self.offset=0
        self.end=0
        self.closed=False
        self.finished=False
        self.pty=None
        self.process=None
        self.mode='PIPE'
        env=shell_env()
        # No profile invocation on startup; the user can load one explicitly.
        try:
            from winpty import PtyProcess
        except ImportError:PtyProcess=None
        if PtyProcess is not None:
            try:
                self.pty=PtyProcess.spawn([exe,'-NoLogo','-NoProfile'],cwd=self.root,env=env,dimensions=(24,100))
                self.mode='CONPTY'
            except (OSError,RuntimeError,TypeError,ValueError):self.pty=None
        if self.pty is None:
            self.process=subprocess.Popen([exe,'-NoLogo','-NoProfile','-Command','-'],
                cwd=self.root,env=env,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,
                bufsize=0,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
            # Commands remain in this same runspace; emit Unicode on the pipe.
            self.process.stdin.write(b"[Console]::InputEncoding = [System.Text.UTF8Encoding]::new($false); [Console]::OutputEncoding = [System.Text.UTF8Encoding]::new($false); $OutputEncoding = [Console]::OutputEncoding\n")
            self.process.stdin.flush()
        self.thread=threading.Thread(target=self._read,daemon=True,name='brainnet-powershell-output')
        self.thread.start()

    def _append(self,text):
        if not text:return
        with self.lock:
            self.rows.append((self.end,text));self.end+=len(text)
            while self.rows and self.end-self.rows[0][0]>MAX_OUTPUT:
                start,data=self.rows.popleft()
                self.offset=start+len(data)

    def _read(self):
        decoder=codecs.getincrementaldecoder('utf-8')('replace')
        try:
            while not self.closed:
                if self.pty is not None:
                    value=self.pty.read(4096)
                    if not value:break
                    self._append(value)
                else:
                    value=self.process.stdout.read(4096)
                    if not value:break
                    self._append(decoder.decode(value))
        except (OSError,EOFError,ValueError):pass
        finally:
            if self.pty is None:self._append(decoder.decode(b'',final=True))
            with self.lock:self.finished=True

    def alive(self):
        if self.closed or self.finished:return False
        try:return bool(self.pty.isalive()) if self.pty is not None else self.process.poll() is None
        except (OSError,ValueError):return False

    def poll(self,cursor):
        if type(cursor) is not int or cursor<0:raise ValueError('INVALID_TERMINAL_CURSOR')
        with self.lock:
            cursor=min(cursor,self.end)
            lost=cursor<self.offset;cursor=max(cursor,self.offset)
            pieces=[];size=0
            for start,value in self.rows:
                if start+len(value)<=cursor:continue
                part=value[max(0,cursor-start):]
                part=part[:24000-size];pieces.append(part);size+=len(part)
                if size>=24000:break
            return {'ok':True,'session':self.id,'mode':self.mode,'output':''.join(pieces),
                    'cursor':cursor+size,'truncated':lost,'running':self.alive()}

    def write(self,text):
        if type(text) is not str or not 1<=len(text)<=MAX_INPUT or '\0' in text:raise ValueError('INVALID_TERMINAL_INPUT')
        if not self.alive():raise ValueError('TERMINAL_EXITED')
        with self.write_lock:
            if self.pty is not None:self.pty.write(text.replace('\r\n','\r').replace('\n','\r'))
            else:
                if '\x03' in text:raise ValueError('CTRL_C_REQUIRES_CONPTY')
                self.process.stdin.write(text.replace('\r\n','\n').replace('\r','\n').encode('utf-8'))
                self.process.stdin.flush()
        return {'ok':True}

    def close(self):
        with self.lock:
            if self.closed:return
            self.closed=True
        try:
            if self.pty is not None:self.pty.close(force=True)
            elif self.process.poll() is None:
                self.process.terminate()
                try:self.process.wait(timeout=1)
                except subprocess.TimeoutExpired:self.process.kill()
        except (OSError,ValueError):pass

def open_session():
    global SESSION
    with SESSION_LOCK:
        if SESSION is not None and SESSION.alive():return {'ok':False,'error':'TERMINAL_ALREADY_OPEN'}
        if SESSION is not None:SESSION.close()
        SESSION=PowerShellSession(executable(),ROOT)
        return {'ok':True,'session':SESSION.id,'root':SESSION.root,'mode':SESSION.mode}

def get_session(session):
    with SESSION_LOCK:
        if type(session) is not str or SESSION is None or session!=SESSION.id:raise ValueError('TERMINAL_SESSION_INVALID')
        return SESSION

def close_session(session):
    global SESSION
    with SESSION_LOCK:
        current=get_session(session);current.close();SESSION=None
    return {'ok':True}

def close_all():
    global SESSION
    with SESSION_LOCK:
        if SESSION is not None:SESSION.close();SESSION=None
