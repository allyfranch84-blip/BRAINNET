"""Bounded autobiographical metadata in the existing H-MEM database.

No raw conversations, images, coordinates, credentials, model outputs, motor
grants or generated facts. A previous observation is not current evidence.
The sole adaptive policy requests a fresh read-only catalogue check after an
actual model-transport 404. It cannot authorize any operation.
"""
from contextlib import closing
import json
from pathlib import Path
import re
import sqlite3
from threading import RLock
import time
import uuid

MAX_HISTORY=32
MAX_MODELS=8
FUNCTIONS=frozenset(('message_composer','search_query','document_editor','form_field'))
MODEL=re.compile(r'[A-Za-z0-9][A-Za-z0-9._:/-]{0,119}\Z')
TASK_STATUS=frozenset(('OBSERVED','CONVERSATION','VEHICLE_READY','EFFECT_VERIFIED','GOAL_VERIFIED',
    'TARGET_REQUIRED','CAPABILITY_REQUIRED','UNAVAILABLE','TARGET_CHANGED','GOAL_UNVERIFIED',
    'BUDGET_EXHAUSTED','ACTION_BLOCKED','INCOMPLETE','FAILED_FACTUAL','CANCELLED',
    'PLAN_PROPOSED','CLARIFICATION_REQUIRED','OBSERVED_SAMPLE','PERCEPTION_INCOMPLETE'))

def _initial():
    return {'version':1,'revision':0,'facts':{},'history':[],'sessions':0,'session':None,
            'outcomes':{},'visual_policy':{},'native_policy':{}}

def _valid_model(v):return isinstance(v,str) and MODEL.fullmatch(v) is not None and '..' not in v

def _facts_safe(facts):
    from genisis_self import _COMPONENTS
    # Only explicit structural keys, never unstructured content from a provider.
    components={'components.'+label for label,_ in _COMPONENTS}
    caps={'capabilities.'+k for k in ('desktop_cursor','desktop_cursor_click','desktop_control_focus',
        'browser_cursor','browser_navigation','screen_observation','interface_observation',
        'visual_diagram','observed_drawing','video_comprehension','visual_imagination','own_selector','image_generation')}
    keys=components|caps|{'profile','configured_model','model_role','automatic_model_selection',
        'vision.reader','vision.status','audio.reader','audio.status','body.reader','body.status',
        'body.own_cursor_status','body.own_cursor_source','perception.reader','perception.spatial',
        'perception.windows','perception.uia','video.status','video.audio'}
    result={}
    for k,v in facts.items():
        if k not in keys:continue
        if k=='configured_model':
            result[k]=v if _valid_model(v) else 'UNKNOWN'
        elif type(v) is bool or (isinstance(v,str) and re.fullmatch(r'[A-Za-z0-9_]{1,80}',v)):
            result[k]=v
    return result

def _validated_history(row):
    if not isinstance(row,dict) or type(row.get('revision')) is not int or not 1<=row['revision']<=10**12:
        raise ValueError('history revision')
    if row.get('source') not in ('IDLE','BEFORE_TASK','AFTER_TASK','QUERY','TASK') or type(row.get('baseline')) is not bool:
        raise ValueError('history source')
    import math
    if type(row.get('time')) not in (int,float) or not math.isfinite(row['time']) or row['time']<0:raise ValueError('history time')
    changes=row.get('changes')
    if not isinstance(changes,list) or len(changes)>64:raise ValueError('history changes')
    for item in changes:
        if not isinstance(item,dict) or set(item)!={'property','before','now'} or not isinstance(item['property'],str):raise ValueError('history change')
        for key in ('before','now'):
            f={item['property']:item[key]}
            if _facts_safe(f)!=f:raise ValueError('history value')
    return row

def _load(raw):
    if len(raw)>200000:raise ValueError('continuity size')
    s=json.loads(raw)
    if isinstance(s,dict) and set(s)==set(_initial())-{'native_policy'} and s.get('version')==1:
        s['native_policy']={}
    if not isinstance(s,dict) or set(s)!=set(_initial()) or s['version']!=1:raise ValueError('continuity schema')
    if any(type(s[k]) is not int or not 0<=s[k]<=10**12 for k in ('revision','sessions')):raise ValueError('continuity count')
    if not isinstance(s['facts'],dict) or _facts_safe(s['facts'])!=s['facts']:raise ValueError('continuity facts')
    if not isinstance(s['history'],list) or len(s['history'])>MAX_HISTORY:raise ValueError('continuity history')
    for row in s['history']:_validated_history(row)
    # Historical rows are returned only as counts; no arbitrary persisted text
    # becomes a prompt or instruction.
    if not isinstance(s['outcomes'],dict) or any(k not in TASK_STATUS|{'OTHER'} or type(v) is not int or not 0<=v<=10**12 for k,v in s['outcomes'].items()):raise ValueError('continuity outcomes')
    if not isinstance(s['visual_policy'],dict) or len(s['visual_policy'])>MAX_MODELS or any(not _valid_model(k) or type(v) is not int or not 1<=v<=1000 for k,v in s['visual_policy'].items()):raise ValueError('continuity policy')
    if not isinstance(s['native_policy'],dict) or any(k not in FUNCTIONS or type(v) is not int or not 1<=v<=1000 for k,v in s['native_policy'].items()):raise ValueError('native policy')
    if s['session'] is not None and (not isinstance(s['session'],str) or not re.fullmatch('[a-f0-9]{32}',s['session'])):raise ValueError('continuity session')
    return s

class SelfContinuity:
    def __init__(self,path):
        self.path=Path(path)
        self.session=uuid.uuid4().hex
        self.lock=RLock()
        self.state=_initial()
        self.persistence='NOT_LOADED'

    def observe(self,facts,*,outcome=None,visual=None,structural=None,source='TASK'):
        current=_facts_safe(facts)
        with self.lock:
            try:
                with closing(sqlite3.connect(self.path,timeout=.15)) as conn,conn:
                    conn.execute('CREATE TABLE IF NOT EXISTS hmem_self_continuity (slot INTEGER PRIMARY KEY CHECK(slot=1), payload TEXT NOT NULL)')
                    conn.execute('BEGIN IMMEDIATE')
                    row=conn.execute('SELECT payload FROM hmem_self_continuity WHERE slot=1').fetchone()
                    state=_load(row[0]) if row else _initial()
                    previous=state['facts']
                    resumed=bool(previous) and state['session']!=self.session
                    new_session=state['session']!=self.session
                    changes=[{'property':k,'before':previous.get(k,'UNKNOWN'),'now':current.get(k,'UNKNOWN')}
                             for k in sorted(previous.keys()|current.keys())
                             if previous and previous.get(k,'UNKNOWN')!=current.get(k,'UNKNOWN')]
                    if new_session:
                        state['sessions']+=1
                        state['session']=self.session
                    if not previous or changes:
                        state['revision']+=1
                        state['facts']=current
                        state['history']=(state['history']+[{'revision':state['revision'],'time':time.time(),
                            'source':source if source in ('IDLE','BEFORE_TASK','AFTER_TASK','QUERY') else 'TASK',
                            'changes':changes,'baseline':not previous}])[-MAX_HISTORY:]
                    if outcome is not None:
                        key=outcome if isinstance(outcome,str) and outcome in TASK_STATUS else 'OTHER'
                        state['outcomes'][key]=min(10**12,state['outcomes'].get(key,0)+1)
                    if isinstance(visual,dict):
                        model=visual.get('model')
                        if _valid_model(model):
                            policy=state['visual_policy']
                            if visual.get('transport_404') is True:
                                policy[model]=min(1000,policy.get(model,0)+1)
                                while len(policy)>MAX_MODELS:del policy[next(iter(policy))]
                            elif visual.get('catalog_present') is True or visual.get('candidate') is True:
                                policy.pop(model,None)
                    if isinstance(structural,dict) and structural.get('concept') in FUNCTIONS:
                        key=structural['concept'];native=state['native_policy']
                        if structural.get('revoke') is True:native.pop(key,None)
                        elif structural.get('verified_focus') is True:native[key]=min(1000,native.get(key,0)+1)
                    if new_session or not previous or changes or outcome is not None or visual or structural:
                        raw=json.dumps(state,ensure_ascii=False,separators=(',',':'))
                        conn.execute('INSERT OR REPLACE INTO hmem_self_continuity(slot,payload) VALUES(1,?)',(raw,))
                self.state=state
                self.persistence='H_MEM_LOCAL'
                return {'revision':state['revision'],'baseline':not previous,'changes':changes,
                        'scope':'PERSISTENT_HOST_METADATA','resumed':resumed,
                        'sessions':state['sessions'],'history_count':len(state['history']),
                        'learning_verified':False,'persistence':self.persistence}
            except (sqlite3.Error,OSError,ValueError,TypeError,KeyError):
                self.persistence='UNAVAILABLE'
                return None

    def summary(self):
        with self.lock:
            return {'persistence':self.persistence,'revision':self.state['revision'],
                'sessions':self.state['sessions'],'history_count':len(self.state['history']),
                'outcome_count':sum(self.state['outcomes'].values()),
                'adaptive_routes':(len(self.state['visual_policy'])+sum(v>=2 for v in self.state['native_policy'].values())) if self.persistence=='H_MEM_LOCAL' else 0,
                'historical_only':True,'action_authorized':False}

    def history(self):
        from copy import deepcopy
        with self.lock:
            return deepcopy(self.state['history'][-8:]) if self.persistence=='H_MEM_LOCAL' else []

    def learned_function(self,concept):
        with self.lock:
            return self.persistence=='H_MEM_LOCAL' and concept in FUNCTIONS and self.state['native_policy'].get(concept,0)>=2

    def needs_catalog_check(self,model):
        with self.lock:
            return self.persistence=='H_MEM_LOCAL' and _valid_model(model) and self.state['visual_policy'].get(model,0)>0

def visual_feedback(result):
    goal=result.get('situated_goal')
    if not isinstance(goal,dict):return None
    model=goal.get('visual_model')
    if not _valid_model(model):return None
    diag=goal.get('visual_diagnostic')
    diag=diag if isinstance(diag,dict) else {}
    return {'model':model,'transport_404':goal.get('visual_status')=='VISUAL_UNAVAILABLE'
                and diag.get('stage')=='INFERENCE' and diag.get('http_status')==404,
            'candidate':goal.get('visual_status')=='VISUAL_CANDIDATE',
            'catalog_present':goal.get('genisis_catalog')=='MODEL_PRESENT'}

def structural_feedback(result):
    """Two observed focus effects can prioritize a fresh *read-only* location.
    No semantic truth, identity persistence or reuse of earlier coordinates."""
    goal=result.get('situated_goal')
    if not isinstance(goal,dict) or goal.get('target_role')!='text_entry' or goal.get('target_concept') not in FUNCTIONS:return None
    concept=goal['target_concept']
    if goal.get('control_resolution')=='UIA_LEARNED_UNIQUE_FUNCTION' and result.get('status')!='OBSERVED':
        return {'concept':concept,'revoke':True}
    fusion=goal.get('functional_fusion')
    if (result.get('status')=='EFFECT_VERIFIED' and result.get('dispatched') is True
        and goal.get('goal') in ('focus_field','interact_control')
        and all(goal.get(k) is True for k in ('effect_verified','focus_requested','window_verified','control_verified'))
        and goal.get('physical_input_dispatched') is False
        and isinstance(fusion,dict) and fusion.get('concept')==concept and fusion.get('reobserved') is True
        and 'UIA' in (fusion.get('sources') or ())):
        return {'concept':concept,'verified_focus':True}
    return None

def catalog_preflight(store,model,endpoint,budget,*,probe=None):
    """A learned scheduling preference, always revalidated; no model download."""
    if store is None or not store.needs_catalog_check(model):return None
    budget.check_active()
    if budget.deadline_monotonic-time.monotonic()<4:return None
    if probe is None:
        from cognitive_apprenticeship import visual_model_inventory
        probe=visual_model_inventory
    row=probe(endpoint=endpoint,model=model,timeout=2)
    budget.check_active()
    status=row.get('status') if isinstance(row,dict) else None
    return status if status in ('MODEL_PRESENT','MODEL_MISSING','CATALOG_UNREACHABLE','UNKNOWN') else 'UNKNOWN'
