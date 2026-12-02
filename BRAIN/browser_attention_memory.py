"""Learned structural attention for browser reads, not a site/URL catalog.

FHRR retrieves similar observed layouts; conservative consensus predicts a
region of interest. Only fresh DOM evidence is passed to the reader. Model
annotations are provisional attention preferences, not verified truth or actions.
"""
from collections import Counter
import hashlib
import json
import os
from pathlib import Path
import re
from threading import RLock
import tempfile

KINDS=frozenset(('search_answer','search_results','media_feed','article','form','other'))
MAX_RECORDS=48
MIN_SUPPORT=3
MIN_SIMILARITY=.78
MIN_OVERLAP=.64
DIMENSION=1024
VERSION=1
ZONE_RE=re.compile(r'^[0-2]:[0-3]$')
FEATURE_RE=re.compile(r'^[a-z0-9:_-]{1,70}$')


def _zone(rect,w,h):
    x=max(0,min(2,int(rect[0]/w*3)))
    y=max(0,min(3,int((rect[1]+rect[3])*.5/h*4)))
    return f'{x}:{y}'


def _bucket(n):
    return '0' if n==0 else '1' if n==1 else 'few' if n<5 else 'many'


def scene_from_layout(layout):
    """Bounded visual-spatial signature; candidate text is transient."""
    viewport=layout.get('viewport')
    if not viewport or len(viewport)!=2 or min(viewport)<=0:return None
    w,h=viewport
    text=layout.get('text',[])
    controls=layout.get('controls',[])
    images=layout.get('visual_regions',[])
    counts=Counter()
    candidates=[];seen=set()
    for row in sorted(text,key=lambda r:(round(r['rect'][1]/8),r['rect'][0])):
        value=' '.join(row.get('text','').split())[:240]
        if not value:continue
        zone=_zone(row['rect'],w,h)
        region=row.get('region','other')
        if region not in ('content','peripheral','other'):region='other'
        selected=row.get('selected') is True
        key=(value,zone,region)
        if key in seen:continue
        seen.add(key)
        # Counts describe structure rather than specific words, URLs or classes.
        size='long' if len(value)>=70 else 'short'
        counts[f'text:{zone}:{region}:{size}']+=1
        candidates.append({'text':value,'region':region,'selected':selected,'zone':zone,
                           'rect':row['rect'],'order':len(candidates)})
    for row in controls:
        role=row.get('role','')
        if role in ('link','button','textbox','searchbox','combobox','tab','menuitem','checkbox','radio','slider'):
            counts['control:'+role]+=1
            counts['control:'+role+':'+_zone(row['rect'],w,h)]+=1
    for row in images:
        kind=row.get('kind','').lower()
        if kind in ('img','canvas','svg','video','iframe','object','embed'):
            counts['visual:'+kind]+=1
    features=sorted(k+':'+_bucket(n) for k,n in counts.items())[:192]
    if len(features)<4 or not candidates:return None
    return {'features':features,'candidates':candidates[:600]}


def episode_key(tab_id,generation):
    """Random tab identity plus native generation; no URL or text is saved."""
    return hashlib.sha256(f'{tab_id}:{generation}'.encode()).hexdigest()[:24]


class BrowserAttentionMemory:
    def __init__(self,path=None,*,engine=None):
        from hyperdimensional import FHRRHyperdimensionalEngine
        self.engine=engine or FHRRHyperdimensionalEngine(dimension=DIMENSION)
        self.path=Path(path) if path is not None else None
        self._lock=RLock()
        self._records=[]
        self._vectors={}
        self._steps=0
        self._load()

    @classmethod
    def local(cls):
        root=os.environ.get('LOCALAPPDATA')
        return cls(Path(root)/'BRAINNET'/'browser_attention_v1.json' if root else None)

    @staticmethod
    def _valid(record):
        if not isinstance(record,dict) or set(record)!={'episode','features','kind','zones'}:return False
        features,zones=record['features'],record['zones']
        return (isinstance(record['episode'],str) and bool(re.fullmatch(r'[a-f0-9]{24}',record['episode']))
                and isinstance(record['kind'],str) and record['kind'] in KINDS
                and isinstance(features,list) and 4<=len(features)<=192
                and all(isinstance(f,str) and FEATURE_RE.fullmatch(f) for f in features)
                and isinstance(zones,list) and 1<=len(zones)<=4
                and all(isinstance(z,str) and ZONE_RE.fullmatch(z) for z in zones))

    def _load(self):
        if self.path is None:return
        try:
            if self.path.stat().st_size>512000:return
            obj=json.loads(self.path.read_text(encoding='utf-8'))
            if obj.get('version')==VERSION and isinstance(obj.get('records'),list):
                self._records=[r for r in obj['records'][-MAX_RECORDS:] if self._valid(r)]
        except (OSError,ValueError,TypeError,AttributeError):pass

    def _save(self):
        if self.path is None:return
        name=None
        try:
            self.path.parent.mkdir(parents=True,exist_ok=True)
            with tempfile.NamedTemporaryFile(mode='w',encoding='utf-8',dir=self.path.parent,delete=False) as f:
                name=f.name
                json.dump({'version':VERSION,'records':self._records},f,separators=(',',':'))
            os.replace(name,self.path)
        except OSError:pass
        finally:
            if name is not None:
                try:os.unlink(name)
                except OSError:pass

    def _vector(self,features):
        # Unordered feature bundling, using the existing FHRR primitives.
        key=tuple(sorted(set(features)))
        v=self._vectors.get(key)
        if v is None:
            v=self.engine.bundle([self.engine.generate_vector('browser-structure:'+f) for f in key])
            if len(self._vectors)>=MAX_RECORDS+8:self._vectors.pop(next(iter(self._vectors)))
            self._vectors[key]=v
        return v

    def predict(self,scene,*,episode=None):
        if not scene or not scene.get('features'):
            return {'mode':'EXPLORATION','reason':'NO_STRUCTURE'}
        with self._lock:
            self._steps+=1
            # Periodic independent exploration avoids a self-reinforcing focus.
            if self._steps%5==0:return {'mode':'EXPLORATION','reason':'PERIODIC_RECHECK'}
            features=set(scene['features']);query=self._vector(features)
            matches=[]
            for r in self._records:
                if r['episode']==episode:continue
                old=set(r['features'])
                overlap=len(features&old)/len(features|old)
                if overlap<MIN_OVERLAP:continue
                # Exact engine similarity semantics (mean phase agreement)
                # without the optional first-call Numba JIT compilation cost.
                import numpy as np
                score=float(np.real(np.vdot(query,self._vector(old)))/self.engine.dim)
                if score>=MIN_SIMILARITY:matches.append((score,r))
            by_kind={}
            for score,r in matches:
                by_kind.setdefault(r['kind'],[]).append((score,r))
            if not by_kind:return {'mode':'EXPLORATION','reason':'NO_SIMILAR_SCHEMA'}
            kind,group=max(by_kind.items(),key=lambda kv:(len(kv[1]),sum(s for s,_ in kv[1])))
            support=len({r['episode'] for _,r in group})
            if support<MIN_SUPPORT or any(k!=kind and len(g)>=support-1 for k,g in by_kind.items()):
                return {'mode':'EXPLORATION','reason':'INSUFFICIENT_OR_AMBIGUOUS_SUPPORT','support':support}
            votes=Counter(z for _,r in group for z in set(r['zones']))
            zones=sorted(z for z,n in votes.items() if n/support>=.67)
            if not zones:return {'mode':'EXPLORATION','reason':'INCONSISTENT_FOCUS','support':support}
            return {'mode':'PREDICTED','situation':kind,'zones':zones,
                    'support':support,'similarity':round(sum(s for s,_ in group)/len(group),3),
                    'verification':'PROVISIONAL_MODEL_CONSENSUS'}

    def learn(self,scene,*,episode,kind,zones):
        if not scene or kind=='other':return False
        record={'episode':episode,'features':sorted(set(scene['features'])),
                'kind':kind,'zones':sorted(set(zones))}
        if not self._valid(record):return False
        with self._lock:
            self._records=[r for r in self._records if r['episode']!=episode]
            self._records=(self._records+[record])[-MAX_RECORDS:]
            self._save()
        return True


def apply_prediction(scene,prediction):
    """Revalidate against current visible candidates; no remembered text."""
    if not scene or prediction.get('mode')!='PREDICTED':return None
    zones=set(prediction['zones'])
    candidates=scene['candidates']
    # Explicit current selection always overrides a learned prediction.
    if any(r.get('selected') and r['zone'] not in zones for r in candidates):return None
    focused=[r for r in candidates if r['zone'] in zones and
             (r['region']!='peripheral' or r.get('selected'))]
    useful=[r for r in focused if len(r['text'])>=35]
    if len(useful)<2 or sum(len(r['text']) for r in useful)<100:return None
    return focused
