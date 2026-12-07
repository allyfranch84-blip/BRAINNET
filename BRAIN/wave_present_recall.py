"""Task-scoped, volatile application cues from the existing perceptual present."""
from hashlib import blake2b
from math import isfinite
from secrets import token_bytes
from threading import Lock
from time import monotonic
import numpy as np
from wave_scope import task_scope, valid_task, wave_origin


def _number(value):
    return type(value) in (int,float) and isfinite(value)


class PresentRecall:
    """Read existing snapshots only; application anchor is not semantic identity."""
    def __init__(self, *, clock=monotonic):
        self.clock=clock
        self._secret=token_bytes(32)
        self._lock=Lock()
        self._counts=dict(evaluated=0,changed=0,unavailable=0,invalid=0,context_changed=0)
        self._latest=None

    def capture(self, reader, task_id):
        if not valid_task(task_id) or task_scope.get()!=task_id or not callable(reader):
            return None
        try:
            s=reader(); now=self.clock()
            if not isinstance(s,dict) or s.get('focus_state')!='OBSERVED':
                return None
            at=s.get('at')
            if not _number(at) or not 0<=now-at<=.6:
                return None
            for name,ttl,allowed in (('spatial',.6,('OBSERVED',)),('windows',2.,('OBSERVED','PARTIAL'))):
                c=s['channels'][name]; start,end=c.get('started'),c.get('ended')
                if c.get('status') not in allowed or not _number(start) or not _number(end) or not 0<=start<=end<=now or now-end>ttl:
                    return None
            w=s.get('external_foreground'); hwnd=s.get('foreground')
            if not isinstance(w,dict) or type(hwnd) is not int or hwnd<=0 or w.get('hwnd')!=hwnd or w.get('owned') is not False or w.get('minimized') is not False:
                return None
            app=w.get('app')
            if not isinstance(app,str) or not 1<=len(app)<=128 or not app.strip() or any(ord(c)<32 for c in app):
                return None
            return blake2b(app.strip().casefold().encode('utf-8'),key=self._secret,digest_size=16).hexdigest()
        except Exception:
            return None

    def _count(self,key):
        with self._lock:self._counts[key]+=1

    def compare(self, reader, task_id, engine, scores, anchors):
        """Compare only the already eligible candidates; never return a new ranking."""
        cue=self.capture(reader,task_id)
        if cue is None or not 2<=len(scores)<=16 or len(scores)!=len(anchors) or not any(anchors):
            self._count('unavailable');return
        try:
            base=np.asarray(scores,dtype=np.float64)
            if base.shape!=(len(anchors),) or not np.isfinite(base).all() or np.any(np.diff(base)>0):
                raise ValueError('invalid scores')
            def vector(anchor):
                v=np.asarray(engine.generate_vector('waves:present:app:'+anchor),dtype=np.complex128)
                if v.shape!=(engine.dim,) or not 1<=v.size<=16384 or not np.isfinite(v).all():
                    raise ValueError('invalid vector')
                norm=np.linalg.norm(v)
                if norm<=0 or not np.isfinite(norm):raise ValueError('invalid norm')
                return v/norm
            # No long-lived scoped field entry: its ordinary TTL would outlive this cue.
            with wave_origin('unknown'):
                q=vector(cue); cached={cue:1.}
                bonuses=[]
                for anchor in anchors:
                    if anchor is None:
                        bonuses.append(0.);continue
                    if anchor not in cached:
                        cached[anchor]=float(np.clip(np.vdot(q,vector(anchor)).real,-1,1))
                    bonuses.append(cached[anchor])
            exact=np.array([float(a==cue) for a in anchors])
            alt=int(np.argmax(base+.15*np.asarray(bonuses)))
            literal=int(np.argmax(base+.15*exact))
        except Exception:
            self._count('invalid');return
        if self.capture(reader,task_id)!=cue:
            self._count('context_changed');return
        with self._lock:
            self._counts['evaluated']+=1
            self._counts['changed']+=int(alt!=0)
            self._latest={'candidates':len(anchors),'anchored':sum(a is not None for a in anchors),
                          'same_application':int(exact.sum()),'top_changed':alt!=0,
                          'differs_from_exact_context':alt!=literal,'strength':.15}

    def snapshot(self):
        with self._lock:
            return {'schema':'waves.present_recall.v1','status':'EXPERIMENTAL','counts':dict(self._counts),
                    'latest':dict(self._latest) if self._latest else None,
                    'scope':'same_task','cue':'fresh_application_anchor','identity_verified':False,
                    'production_result_changed':False,'action_authorized':False}
