"""Read observed executable metadata; derive names without an application catalog."""
from functools import lru_cache
import os
import unicodedata

def words(value):
    if not isinstance(value,str):return []
    s=unicodedata.normalize('NFKD',value.casefold().removesuffix('.exe'))
    return ''.join(c if c.isalnum() else ' ' for c in s if not unicodedata.combining(c)).split()

def key(value):return ''.join(words(value))

def aliases(window):
    result=set()
    for label in [window.get('app'),*window.get('product_labels',[])]:
        parts=words(label)
        if not parts:continue
        result.add(''.join(parts))
        # Initialism and abbreviated prefix + complete last word, derived
        # from actual metadata rather than a predefined app dictionary.
        if 2<=len(parts)<=6:
            result.add(''.join(x[0] for x in parts))
            for i in range(2,len(parts)):
                result.add(''.join(x[0] for x in parts[:i])+''.join(parts[i:]))
    return result

@lru_cache(maxsize=128)
def _version_labels(path,mtime,size):
    import win32api
    labels=[]
    try:
        translations=win32api.GetFileVersionInfo(path,r'\VarFileInfo\Translation')
    except Exception:return ()
    for lang,cp in translations[:8]:
        for field in ('ProductName','FileDescription','OriginalFilename'):
            try:
                value=win32api.GetFileVersionInfo(path,'\\StringFileInfo\\%04x%04x\\%s'%(lang,cp,field))
                if isinstance(value,str) and 0<len(value.strip())<=100 and value.strip() not in labels:labels.append(value.strip())
            except Exception:pass
    return tuple(labels[:12])

def observed_labels(proc):
    try:
        path=proc.exe()
        stat=os.stat(path)
        return list(_version_labels(path,stat.st_mtime_ns,stat.st_size))
    except Exception:return []

def matching_windows(entity,windows):
    wanted=key(entity)
    if not wanted:return []
    exact=[w for w in windows if key(w.get('app'))==wanted]
    if exact:return exact
    matches=[w for w in windows if wanted in aliases(w)]
    # Abbreviations shared by distinct executable names are not identities.
    if len({key(w.get('app')) for w in matches})>1:return []
    return matches
