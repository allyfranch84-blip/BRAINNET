"""Volatile, read-only foreground cue; no screenshot, title, UI text or authority."""
from dataclasses import dataclass
from math import isfinite
from time import monotonic
from wave_functional_recall import _words


@dataclass(frozen=True)
class ApplicationCue:
    identity: tuple
    words: frozenset
    spatial_end: float
    windows_end: float


def _number(value):
    return type(value) in (int, float) and isfinite(value)


def capture_application(reader, *, clock=monotonic):
    """Use only fresh, matching external foreground from existing sensors."""
    try:
        s=reader(); now=clock()
        if not _number(now) or s['focus_state']!='OBSERVED' or not _number(s['at']) or not 0<=now-s['at']<=.6:
            return None
        ends=[]
        for name,ttl in (('spatial',.6),('windows',2.)):
            ch=s['channels'][name]; start,end=ch['started'],ch['ended']
            if (ch['status']!='OBSERVED' or not _number(start) or not _number(end)
                    or not 0<=start<=end<=s['at'] or not 0<=now-end<=ttl):
                return None
            ends.append(end)
        w=s['external_foreground']; hwnd,pid,birth=w['hwnd'],w['pid'],w['started']
        if (type(hwnd) is not int or hwnd<=0 or s['foreground']!=hwnd
                or type(pid) is not int or pid<=0 or not _number(birth) or birth<=0
                or w['owned'] is not False or w['minimized'] is not False):
            return None
        app=w['app']
        if not isinstance(app,str) or not 1<=len(app)<=80 or any(not(c.isalnum() or c in ' ._-') for c in app):
            return None
        label=app.casefold().removesuffix('.exe')
        words=frozenset(x for x in _words(label) if len(x)>=3)
        if not 1<=len(words)<=4:
            return None
        return ApplicationCue((hwnd,pid,birth,app.casefold()),words,*ends)
    except Exception:
        return None


def attention_input(cue, reader, question, *, clock=monotonic):
    """Validate original acquisition age and current identity; never refresh old cue."""
    if type(cue) is not ApplicationCue:
        return None
    current=capture_application(reader,clock=clock)
    now=clock()
    if (current is None or current.identity!=cue.identity or current.words!=cue.words
            or current.spatial_end<cue.spatial_end or current.windows_end<cue.windows_end
            or not 0<=now-cue.spatial_end<=.6 or not 0<=now-cue.windows_end<=2.):
        return None
    terms=cue.words-_words(question)
    if not terms:
        return None
    # Preserve absolute freshness; no renormalization that erases decay.
    return terms, .5 * 2**(-(now-cue.spatial_end)/.3)
