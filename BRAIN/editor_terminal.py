"""Manual development terminal. Fixed argv tasks, no general shell or LLM input."""
import os
import subprocess
import tempfile
import threading
import time
from pathlib import Path
import shutil

ROOT=Path(__file__).resolve().parent.parent
MANIFEST='native/code_editor/Cargo.toml'
COMMANDS={
    'git status':('git','--no-optional-locks','status','--short','--branch'),
    'git log':('git','--no-pager','log','-5','--oneline'),
    'rustc --version':('rustc','--version'),
    'cargo --version':('cargo','--version'),
    'cargo build':('cargo','build','--offline','--release','--manifest-path',MANIFEST),
    'cargo test':('cargo','test','--offline','--manifest-path',MANIFEST),
}
LOCK=threading.Lock()

def terminal(command):
    if type(command) is not str or len(command)>80:raise ValueError('INVALID_TERMINAL_COMMAND')
    command=command.strip()
    if command=='help':return {'ok':True,'status':'LOCAL_HELP','output':'\n'.join(['help','clear',*COMMANDS]),'exit_code':0}
    if command not in COMMANDS:raise ValueError('TERMINAL_COMMAND_NOT_ALLOWED')
    if not LOCK.acquire(blocking=False):raise ValueError('TERMINAL_BUSY')
    try:
        args=COMMANDS[command];exe=shutil.which(args[0])
        if not exe:return {'ok':True,'status':'UNAVAILABLE','output':args[0]+' não encontrado no PATH.','exit_code':None}
        started=time.monotonic()
        allowed={'PATH','SYSTEMROOT','WINDIR','USERPROFILE','HOME','LOCALAPPDATA','APPDATA','TEMP','TMP','CARGO_HOME','RUSTUP_HOME','PROGRAMFILES','PROGRAMFILES(X86)','COMSPEC','SYSTEMDRIVE'}
        env={k:v for k,v in os.environ.items() if k.upper() in allowed}
        env.update(CARGO_NET_OFFLINE='true',GIT_TERMINAL_PROMPT='0',GIT_CONFIG_NOSYSTEM='1')
        # No installation, project scripts, arbitrary test selection or shell expansion.
        timeout=90 if command in ('cargo build','cargo test') else 8
        with tempfile.TemporaryFile() as output:
            try:
                p=subprocess.run([exe,*args[1:]],cwd=ROOT,env=env,stdin=subprocess.DEVNULL,
                    stdout=output,stderr=subprocess.STDOUT,timeout=timeout,shell=False,
                    creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
                code=p.returncode;status='COMPLETED' if code==0 else 'FAILED'
            except subprocess.TimeoutExpired:
                code=None;status='TIMEOUT'
            size=output.tell();output.seek(max(0,size-24000));data=output.read(24000)
        return {'ok':True,'status':status,'exit_code':code,'output':data.decode('utf-8',errors='replace'),
                'truncated':size>24000,'elapsed_ms':round((time.monotonic()-started)*1000,2)}
    finally:LOCK.release()
