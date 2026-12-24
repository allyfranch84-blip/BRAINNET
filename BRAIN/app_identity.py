"""Read observed executable metadata; derive names without an application catalog."""
from functools import lru_cache
import os
import re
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

# Adapted from ThinkFlowLab/openSkydive first_look.py, revision
# 9b5e30aafa44027b4010201576043b0fc7af1111 (Apache-2.0).
# The upstream chooses a running app to read before a model call. Here the
# selector returns metadata only: no new read, driver, focus or permission.
# Modified to require complete observed names and reject ambiguous windows.
def named_window_candidate(request, windows):
    """Select one observed app/window by full name; no fuzzy or title match."""
    if not isinstance(request,str) or not request or len(request)>4096:
        return None
    def fold(value):
        return unicodedata.normalize('NFKC',value).casefold()
    text=fold(request)
    # Keep punctuation used in application names (Paint.NET, Notepad++).
    # A bare dot at the end of a sentence is not a name suffix.
    names=[]
    for w in windows[:256]:
        app=w.get('app')
        if not isinstance(app,str) or not app or w.get('owned'):
            continue
        labels=[app,app[:-4] if app.casefold().endswith('.exe') else app]
        observed=w.get('product_labels')
        if isinstance(observed,(list,tuple)):
            labels.extend(x for x in observed[:12] if isinstance(x,str))
        for label in set(labels):
            if not 2<=len(label)<=120:continue
            n=fold(label.strip())
            if not n:continue
            for match in re.finditer(r'(?<![\w+#.\-])'+re.escape(n)+r'(?![\w+#\-]|\.[\w])',text):
                names.append((match.start(),match.end(),w))
                if len(names)>512:return None  # bounded ambiguity work
    # As upstream first_look does, a longer explicitly named app supersedes
    # a shorter name contained in that same occurrence, not a separate app
    # mentioned elsewhere in the request.
    prominent=[(start,end,w) for start,end,w in names if not any(
        a<=start and end<=b and (a<start or end<b)
        for a,b,_ in names)]
    matches={(w.get('hwnd'),w.get('pid'),w.get('started')):w for _,_,w in prominent}
    return next(iter(matches.values())) if len(matches)==1 else None
