"""Provisional visual-semantic schema memory; no actions or screen content saved.

Functional concepts are distinct from native control types. The initial
ontology is bounded; observations may extend evidence for a concept, not
authorize a new operation. Retrieval predicts attention, not a click.
"""
import hashlib
import json
import os
import tempfile
from pathlib import Path
from threading import RLock
from statistics import median

CONCEPTS=('message_composer','search_query','document_editor','form_field','other')
CONTEXTS=('assistant_chat','human_messaging','search','document','form','other')
RELATIONS=('conversation_history','send_control','attachment_control','search_results','search_control','document_canvas','form_label','none')
ABSENCE=('not_visible','occluded','different_layout','ambiguous','unknown')
MAX_RECORDS=96
MIN_SUPPORT=3

def concept_for(role,value):
    return value if role=='text_entry' and value in CONCEPTS else 'other'

def app_scope(window):
    from app_identity import key
    name=key(window.get('app',''))
    return hashlib.sha256(name.encode()).hexdigest()[:24] if name else ''

def signature(image):
    """Coarse normalized edge densities, not a screenshot or text fingerprint."""
    from PIL import Image,ImageFilter
    gray=image.convert('L').resize((96,96),Image.Resampling.BILINEAR)
    edges=gray.filter(ImageFilter.FIND_EDGES)
    features=[]
    for y in range(4):
        for x in range(4):
            tile=edges.crop((x*24+2,y*24+2,x*24+22,y*24+22))
            hist=tile.histogram()
            density=sum(hist[32:])/400
            bucket=min(3,int(density*8))
            features.append(f'edge:{x}:{y}:{bucket}')
    return features

def relative(box,region):
    l,t,r,b=region;w=r-l;h=b-t
    return [round((box[0]-l)/w*1000),round((box[1]-t)/h*1000),
            round((box[2]-l)/w*1000),round((box[3]-t)/h*1000)]

def project(box,region):
    l,t,r,b=region;w=r-l;h=b-t
    return (l+box[0]*w//1000,t+box[1]*h//1000,l+(box[2]*w+999)//1000,t+(box[3]*h+999)//1000)

def valid_box(box):
    return (isinstance(box,list) and len(box)==4 and all(type(x) is int and 0<=x<=1000 for x in box)
            and box[0]<box[2] and box[1]<box[3])

def valid_record(r):
    keys={'app','episode','features','concept','context','relations','box','native'}
    if not isinstance(r,dict) or set(r) not in (keys,keys|{'source'}):return False
    if 'source' in r and (r['source']!='deskforge_native_verified' or r.get('native') is not True):return False
    def hashed(v):return isinstance(v,str) and len(v)==24 and all(c in '0123456789abcdef' for c in v)
    vocabulary={f'edge:{x}:{y}:{n}' for x in range(4) for y in range(4) for n in range(4)}
    return (hashed(r['app']) and hashed(r['episode']) and isinstance(r['features'],list)
        and len(r['features'])==16 and all(isinstance(x,str) and x in vocabulary for x in r['features'])
        and len({x.rsplit(':',1)[0] for x in r['features']})==16
        and r['concept'] in CONCEPTS[:-1] and r['context'] in CONTEXTS
        and isinstance(r['relations'],list) and 1<=len(r['relations'])<=5
        and all(x in RELATIONS for x in r['relations']) and valid_box(r['box']) and type(r['native']) is bool)

def _button_key(button):
    from ui_motor_context import normalize
    return hashlib.sha256(json.dumps([normalize(button['name']),button.get('automation_id') or ''],ensure_ascii=False).encode()).hexdigest()[:24]


def _button_layout(window,buttons):
    from situated_desktop_intent import intersection,rect
    region=rect(window.get('rect'))
    if not region or not 1<=len(buttons)<=64:return None
    rows=[]
    for button in buttons:
        box=rect(button.get('rect'))
        if not box or intersection(box,region)!=box:return None
        rows.append((_button_key(button),relative(box,region)))
    if len({key for key,box in rows})!=len(rows):return None
    return hashlib.sha256(json.dumps(sorted(rows),separators=(',',':')).encode()).hexdigest()[:24]


def valid_button_hotspot(row):
    if not isinstance(row,dict) or set(row)!={'app','layout','button','point','source'} or row['source']!='deskforge_native_button':return False
    if any(not isinstance(row[k],str) or len(row[k])!=24 or any(c not in '0123456789abcdef' for c in row[k]) for k in ('app','layout','button')):return False
    return isinstance(row['point'],list) and len(row['point'])==2 and all(type(v) is int and 0<=v<=1000 for v in row['point'])


def _button_storage_key(row):
    return row['app'],row['layout'],row['button'],tuple(row['point'])


class UIConceptSchemas:
    def __init__(self,path=None,*,engine=None):
        from hyperdimensional import FHRRHyperdimensionalEngine
        self.engine=engine or FHRRHyperdimensionalEngine(dimension=1024)
        self.path=Path(path) if path is not None else None
        self.lock=RLock();self.records=[];self.button_hotspots=[];self._persisted_buttons=set();self.vectors={};self.steps=0;self.hotspot_steps=0
        if self.path is not None:
            try:
                if self.path.stat().st_size<=256000:
                    data=json.loads(self.path.read_text(encoding='utf-8'))
                    if data.get('version')==1:
                        self.records=[r for r in data['records'][-MAX_RECORDS:] if valid_record(r)]
                        self.button_hotspots=[r for r in data.get('button_hotspots',[])[-MAX_RECORDS:] if valid_button_hotspot(r)]
                        self._persisted_buttons={_button_storage_key(r) for r in self.button_hotspots}
            except (OSError,ValueError,TypeError,KeyError,AttributeError):pass

    @classmethod
    def local(cls):
        explicit=os.getenv('BRAINNET_UI_CONCEPT_SCHEMA_PATH')
        root=os.getenv('LOCALAPPDATA')
        return cls(Path(explicit) if explicit else Path(root)/'BRAINNET'/'ui_concept_schemas_v1.json' if root else None)

    def save(self):
        """True only after writing and atomically replacing the configured file."""
        if self.path is None:return False
        name=None
        with self.lock:
            try:
                self.path.parent.mkdir(parents=True,exist_ok=True)
                with tempfile.NamedTemporaryFile(mode='w',encoding='utf-8',dir=self.path.parent,delete=False) as f:
                    name=f.name
                    json.dump({'version':1,'records':self.records,'button_hotspots':self.button_hotspots},f,separators=(',',':'))
                    f.flush();os.fsync(f.fileno())
                os.replace(name,self.path)
                self._persisted_buttons={_button_storage_key(r) for r in self.button_hotspots}
                return True
            except OSError:return False
            finally:
                if name:
                    try:os.unlink(name)
                    except OSError:pass

    def learn(self,window,episode,observation,*,native=False):
        if not observation.get('pixel_stability_verified') or observation.get('attention_mode')!='EXPLORATION':return False
        if observation.get('concept') not in CONCEPTS[:-1] or not isinstance(episode,str) or not episode:return False
        record={'app':app_scope(window),'episode':hashlib.sha256(episode.encode()).hexdigest()[:24],
            'features':observation.get('features'),'concept':observation['concept'],
            'context':observation.get('context'),'relations':observation.get('relations'),
            'box':relative(observation['box'],observation['roi']),'native':bool(native)}
        if not valid_record(record):return False
        with self.lock:
            if any(r['episode']==record['episode'] for r in self.records):return False
            self.records=(self.records+[record])[-MAX_RECORDS:]
            self.save()
        return True

    def learn_verified_hotspot(self,window,episode,observation,native,*,function_verified=False):
        # Independent current native function and geometry, never model agreement alone.
        if (function_verified is not True or observation.get('source')!='LOCAL_DESKFORGE_POINT'
                or observation.get('pixel_stability_verified') is not True
                or observation.get('concept') not in CONCEPTS[:-1]
                or not isinstance(episode,str) or not episode or not native):
            return False
        from situated_desktop_intent import intersection,rect
        box=rect(native.get('rect'));region=rect(observation.get('roi'))
        if not box or not region or intersection(box,region)!=box:return False
        point=observation.get('point')
        if not point or not (box[0]<=point[0]<box[2] and box[1]<=point[1]<box[3]):return False
        record={'app':app_scope(window),'episode':hashlib.sha256(episode.encode()).hexdigest()[:24],
            'features':observation.get('features'),'concept':observation['concept'],
            'context':'other','relations':['none'],'box':relative(box,region),
            'native':True,'source':'deskforge_native_verified'}
        if not valid_record(record):return False
        with self.lock:
            if any(r['episode']==record['episode'] for r in self.records):return False
            self.records=(self.records+[record])[-MAX_RECORDS:]
            self.save()
        return True

    def learn_button_hotspot(self,window,buttons,button,observation,*,native_hit_verified=False):
        """Store only a DeskForge point corroborated by the exact current UIA button.
        A coordinate is an attention hint, never authority or successful action.
        """
        if native_hit_verified is not True or observation.get('source')!='LOCAL_DESKFORGE_POINT' or observation.get('pixel_stability_verified') is not True:return False
        layout=_button_layout(window,buttons)
        point=observation.get('point')
        if not layout or not isinstance(point,(tuple,list)) or len(point)!=2 or any(type(x) is not int for x in point):return False
        x,y=point;hits=[b for b in buttons if b['rect'][0]<=x<b['rect'][2] and b['rect'][1]<=y<b['rect'][3]]
        if len(hits)!=1 or hits[0]!=button:return False
        l,t,r,b=window['rect']
        row={'app':app_scope(window),'layout':layout,'button':_button_key(button),
             'point':[round((x-l)/(r-l)*1000),round((y-t)/(b-t)*1000)],'source':'deskforge_native_button'}
        if not valid_button_hotspot(row):return False
        with self.lock:
            self.button_hotspots=[old for old in self.button_hotspots if (old['app'],old['layout'],old['button'])!=(row['app'],row['layout'],row['button'])]
            self.button_hotspots=(self.button_hotspots+[row])[-MAX_RECORDS:]
            saved=self.save()
            return 'PERSISTED' if saved else 'SESSION_ONLY'

    def button_hotspot(self,window,buttons,button):
        layout=_button_layout(window,buttons)
        if not layout:return None
        key=app_scope(window),layout,_button_key(button)
        with self.lock:
            matches=[row for row in self.button_hotspots if (row['app'],row['layout'],row['button'])==key]
            if len(matches)!=1:return None
            persisted=_button_storage_key(matches[0]) in self._persisted_buttons
        l,t,r,b=window['rect'];px,py=matches[0]['point']
        point=(l+round(px*(r-l)/1000),t+round(py*(b-t)/1000))
        hits=[c for c in buttons if c['rect'][0]<=point[0]<c['rect'][2] and c['rect'][1]<=point[1]<c['rect'][3]]
        if len(hits)!=1 or hits[0]!=button:return None
        return {'point':point,'requires_native_revalidation':True,'action_authorized':False,
                'persistence':'PERSISTED' if persisted else 'SESSION_ONLY'}

    def has_verified_hotspots(self,window,concept):
        scope=app_scope(window)
        with self.lock:
            return sum(r.get('source')=='deskforge_native_verified' and r['app']==scope and r['concept']==concept
                       for r in self.records)>=MIN_SUPPORT

    def predict_verified_hotspot(self,window,features,concept):
        # Only within the same app and a strongly matching current layout.
        # Three independent episodes, no transfer and periodic re-exploration.
        import numpy as np
        with self.lock:
            self.hotspot_steps+=1
            if self.hotspot_steps%5==0:return None
            scope=app_scope(window);query=self.vector(features);current=set(features)
            matches=[r for r in self.records if r.get('source')=='deskforge_native_verified'
                and r['app']==scope and r['concept']==concept
                and len(current&set(r['features']))/len(current|set(r['features']))>=.75
                and float(np.real(np.vdot(query,self.vector(r['features'])))/self.engine.dim)>=.85]
            if len(matches)<MIN_SUPPORT:return None
            box=[round(median(r['box'][i] for r in matches)) for i in range(4)]
            if not valid_box(box) or any(max(abs(r['box'][i]-box[i]) for i in range(4))>70 for r in matches):
                return None
            return {'box':box,'support':len(matches),'requires_revalidation':True,'action_authorized':False}

    def vector(self,features):
        key=tuple(sorted(features))
        if key not in self.vectors:
            if len(self.vectors)>=MAX_RECORDS+8:self.vectors.pop(next(iter(self.vectors)))
            self.vectors[key]=self.engine.bundle([self.engine.generate_vector('ui-layout:'+x) for x in key])
        return self.vectors[key]

    def predict(self,window,features,concept):
        # Repeated model agreement remains provisional; never treated as
        # independently confirmed semantics or myelinated executable skill.
        with self.lock:
            self.steps+=1
            if concept not in CONCEPTS[:-1] or self.steps%5==0:return {'mode':'EXPLORATION'}
            import numpy as np
            query=self.vector(features);current=set(features);scope=app_scope(window)
            matches=[]
            for r in self.records:
                if r['concept']!=concept:continue
                overlap=len(current&set(r['features']))/len(current|set(r['features']))
                score=float(np.real(np.vdot(query,self.vector(r['features'])))/self.engine.dim)
                if overlap>=.5 and score>=.72:matches.append(r)
            for scope_mode,group in [('INSTANCE_SCHEMA',[r for r in matches if r['app']==scope]),('TRANSFER_SCHEMA',matches)]:
                if len(group)<MIN_SUPPORT:continue
                # Context and layout consensus must agree; transfer needs
                # more than one observed application identity.
                contexts={r['context'] for r in group}
                if len(contexts)!=1:continue
                if scope_mode=='TRANSFER_SCHEMA' and len({r['app'] for r in group})<2:continue
                box=[round(median(r['box'][i] for r in group)) for i in range(4)]
                if not valid_box(box) or any(max(abs(r['box'][i]-box[i]) for i in range(4))>180 for r in group):continue
                relations=[x for x in RELATIONS if sum(x in r['relations'] for r in group)/len(group)>=.67]
                return {'mode':scope_mode,'box':box,'support':len(group),'native_support':sum(r['native'] for r in group),
                        'context':next(iter(contexts)),'relations':relations,'requires_revalidation':True,
                        'action_authorized':False,'semantic_verified':False}
            return {'mode':'EXPLORATION'}

    def summary(self):
        with self.lock:
            return {'episodes':len(self.records),'concepts':sorted({r['concept'] for r in self.records}),
                    'native_corroborated':sum(r['native'] for r in self.records),
                    'verified_hotspots':sum(r.get('source')=='deskforge_native_verified' for r in self.records),
                    'deskforge_button_hotspots':len(self.button_hotspots),
                    'deskforge_button_hotspots_persisted':sum(_button_storage_key(r) in self._persisted_buttons for r in self.button_hotspots),
                    'status':'PROVISIONAL_ATTENTION_MEMORY','action_authorized':False}
