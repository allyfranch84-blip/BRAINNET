"""Small local GUI preference, independent of chat history and model memory."""
import json
import os
from pathlib import Path
import tempfile
import threading

LOCK=threading.Lock()
SECTIONS=('system','skills')

def validate(value):
    if not isinstance(value,dict) or not set(value)<=set(SECTIONS):raise ValueError('INVALID_LAYOUT')
    for rows in value.values():
        if not isinstance(rows,list) or len(rows)>300 or any(type(x) is not str or not 1<=len(x)<=240 or any(ord(c)<32 for c in x) for x in rows) or len(set(rows))!=len(rows):raise ValueError('INVALID_LAYOUT')
    return value

def path():
    archive=os.getenv('BRAINNET_EVALUATION_ARCHIVE')
    if archive:return Path(archive).parent/'home_layout.json'
    root=os.getenv('LOCALAPPDATA')
    if not root:raise ValueError('LAYOUT_STORAGE_UNAVAILABLE')
    return Path(root)/'BRAINNET'/'home_layout.json'

def preference(value=None,location=None):
    target=Path(location) if location is not None else path()
    with LOCK:
        if value is None:
            if not target.exists():return {}
            with target.open('rb') as f:raw=f.read(300001)
            if len(raw)>300000:raise ValueError('LAYOUT_LIMIT')
            return validate(json.loads(raw))
        value=validate(value)
        target.parent.mkdir(parents=True,exist_ok=True)
        temp=None
        try:
            with tempfile.NamedTemporaryFile(mode='w',encoding='utf-8',dir=target.parent,prefix='.home_layout-',delete=False) as f:
                temp=Path(f.name);json.dump(value,f,ensure_ascii=False);f.flush();os.fsync(f.fileno())
            os.replace(temp,target)
        finally:
            if temp is not None and temp.exists():temp.unlink()
        return value
