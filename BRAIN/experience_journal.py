"""Append-only journal of verified motor effects, separate from legacy databases.

An effect receipt is not proof of the user's final goal. No replay or authority
is derived from a stored sequence. GHRR is a derived, versioned representation.
"""
from contextlib import closing
from pathlib import Path
import hashlib
import json
import sqlite3
import time
import uuid

SCHEMA="""CREATE TABLE IF NOT EXISTS verified_experiences (
    id TEXT PRIMARY KEY,
    task_id TEXT NOT NULL,
    timestamp REAL NOT NULL,
    label TEXT NOT NULL,
    payload_json TEXT NOT NULL,
    ghrr_blob BLOB NOT NULL,
    ghrr_dim INTEGER NOT NULL,
    encoding TEXT NOT NULL,
    checksum TEXT NOT NULL
)"""
ENCODING='ghrr-ordered-effect-v1'
DIM=256
ALLOWED=frozenset(('open_app','move_to','move'))

def _json(value):
    return json.dumps(value,sort_keys=True,ensure_ascii=False,separators=(',',':'),allow_nan=False)

def verified_receipt(plan,result):
    """Only complete effect-verified plans; reject partial or input-only plans."""
    from motor_intent import validate_plan
    validate_plan(plan)
    steps=plan['steps']
    if plan['status']!='execute' or result.get('status')!='EFFECT_VERIFIED':
        return None
    if (result.get('dispatched') is False or result.get('effect_verified') is False
            or result.get('effect_investigation') is not None
            or result.get('input_only_steps',0)!=0):
        return None
    # If the existing adapter supplies individual motor results, a
    # contradictory or incomplete receipt must not enter the journal.
    motor=result.get('motor_results')
    if motor is not None:
        if (not isinstance(motor,list) or not motor or len(motor)!=len(steps)
                or any(not isinstance(r,dict) or r.get('status')!='EFFECT_VERIFIED'
                       or r.get('action')!=step['action'] for r,step in zip(motor,steps))):
            return None
    if any(s['action'] not in ALLOWED for s in steps):
        return None
    groups=result.get('sequence_results')
    # The central executor uses sequence receipts for multi-step plans
    # containing open_app/move_to. A global status cannot replace them.
    needs_groups=len(steps)>1 and any(s['action']!='move' for s in steps)
    if needs_groups and groups is None:
        return None
    if groups is not None:
        if (not isinstance(groups,list) or not groups
                or type(result.get('completed_steps')) is not int
                or type(result.get('total_steps')) is not int
                or result['completed_steps']!=len(steps)
                or result['total_steps']!=len(steps)
                or type(result.get('input_only_steps')) is not int
                or result['input_only_steps']!=0):
            return None
        actual=[]
        for group in groups:
            if (not isinstance(group,dict) or group.get('status')!='EFFECT_VERIFIED'
                    or group.get('postconditions_verified') is not True
                    or type(group.get('start_step')) is not int
                    or group['start_step']!=len(actual)+1
                    or not isinstance(group.get('steps'),list) or not group['steps']
                    or group.get('expected')!=[['effect_verified'] for _ in group['steps']]):
                return None
            actual.extend(group['steps'])
            if len(actual)>len(steps) or actual!=steps[:len(actual)]:
                return None
        if actual!=steps:
            return None
    window=result.get('context_window') or {}
    app=str(window.get('app',''))[:120]
    # Do not persist HWND, coordinates, titles, chat text or free-form replies.
    # For sequences, only explicit target/qualifier identities are known here.
    label=' '.join(filter(None,[app]+[
        ' '.join(str(s[k]) for k in ('action','app','target','direction') if k in s)
        for s in steps]))
    payload={'steps':steps,'app':app or None,'effect_verified':True,
             'goal_verified':False,'execution_authorized':False,
             'scope':'complete_effect_receipt',
             'source':'motor_executor','context_revalidation_required':True}
    return label,payload

def experience_projection(plan,result):
    """Reuse verified receipt admission; no GHRR encoding or disk access."""
    try:
        receipt=verified_receipt(plan,result)
    except (ValueError,KeyError,TypeError,AttributeError):
        return None
    if receipt is None:return None
    _,payload=receipt
    return {'status':'COMPLETE_EFFECT_RECEIPT','step_count':len(payload['steps']),
            'effect_verified':True,'goal_verified':False,
            'execution_authorized':False,'context_revalidation_required':True}


def encode_steps(steps):
    from ghrr_core import GHRRHyperdimensionalEngine
    import numpy as np
    engine=GHRRHyperdimensionalEngine(dim=DIM,matrix_size=2)
    if not steps:
        raise ValueError('empty experience')
    vectors=[engine.generate_vector(ENCODING+':'+_json(step)) for step in steps]
    vector=vectors[0]
    for item in vectors[1:]:
        vector=engine.bind(vector,item)
    if not np.isfinite(vector).all():
        raise ValueError('invalid GHRR')
    return vector.astype('<c8',copy=False).tobytes()

class ExperienceJournal:
    def __init__(self,directory):
        self.path=Path(directory)/'experience_journal.db'

    def append(self,task_id,plan,result):
        receipt=verified_receipt(plan,result)
        if receipt is None:
            return None
        label,payload=receipt
        data=_json(payload)
        blob=encode_steps(payload['steps'])
        checksum=hashlib.sha256(data.encode('utf-8')+blob).hexdigest()
        record_id=uuid.uuid4().hex
        # Separate database, short busy timeout, no migration of legacy memory.
        with closing(sqlite3.connect(self.path,timeout=.15)) as conn,conn:
            conn.execute(SCHEMA)
            conn.execute('INSERT INTO verified_experiences VALUES (?,?,?,?,?,?,?,?,?)',
                (record_id,str(task_id)[:128],time.time(),label,data,blob,DIM,ENCODING,checksum))
        return record_id


def describe_experience(directory, record_id, *, budget=None):
    """Translate a historical receipt into a non-executable concept card."""
    from memory_recall import read_record

    record = read_record(directory, 'verified_experiences', record_id, budget=budget)
    if record['status'] != 'OBSERVED':
        return {'status': record['status'], 'execution_authorized': False}
    from motor_intent import validate_plan

    try:
        receipt = json.loads(record['payload'])
        if receipt.get('effect_verified') is not True:
            raise ValueError('unverified effect')
        plan = validate_plan({'status': 'execute', 'steps': receipt['steps']})
        names = {'open_app': 'Disponibilizar janela', 'move_to': 'Localizar controle e posicionar cursor',
                 'move': 'Deslocar cursor'}
        stages = [names[step['action']] for step in plan['steps']]
    except (ValueError, KeyError, TypeError, AttributeError):
        return {'status': 'INCONCLUSIVE', 'execution_authorized': False}
    # A cancellation while validating the historical payload must not
    # release an otherwise valid concept card to the active task.
    if budget is not None:
        try:
            if budget.check_active() is False:
                return {'status':'CANCELLED_OR_EXPIRED','execution_authorized':False}
        except Exception:
            return {'status':'CANCELLED_OR_EXPIRED','execution_authorized':False}
    return {'status': 'OBSERVED', 'record_id': record_id, 'app': receipt.get('app'),
            'stages': stages, 'execution_authorized': False, 'goal_verified': False,
            'requirements': ['Revalidar aplicativo, janela e alvo no contexto atual.',
                             'Obter autorização atual antes de uma nova execução.']}


# Same journal implementation, separate local table for decision evidence.
# The public request is represented by a digest, not copied into the journal.
# Only fixed labels and verified receipts are retained. No stored authority.
_DECISION_SCHEMA="""CREATE TABLE IF NOT EXISTS decider_routes (
    task_id TEXT PRIMARY KEY, fingerprint TEXT NOT NULL, schema TEXT NOT NULL,
    created REAL NOT NULL, capability TEXT NOT NULL, strategy TEXT NOT NULL,
    confidence REAL NOT NULL, source TEXT NOT NULL, outcome TEXT NOT NULL,
    verified INTEGER NOT NULL
)"""

def decision_journal():
    import os
    root=os.getenv('LOCALAPPDATA')
    if not root or not Path(root).is_absolute():return None
    directory=Path(root)/'BRAINNET'
    directory.mkdir(parents=True,exist_ok=True)
    return ExperienceJournal(directory)

def _decision_fingerprint(text):
    return hashlib.sha256(('decider-route-v1\0'+text).encode('utf-8')).hexdigest()

def _decision_verified(text,receipt,result):
    # First learned capability: a fully verified native Start effect.
    # Other routes have diagnostic receipts, not independently judged goals.
    from system_intent import start_menu_goal,system_sequence
    mode=start_menu_goal(text)
    native=system_sequence(text)
    if receipt.get('capability')=='native_system_sequence' and receipt.get('strategy')=='sequence' and native:
        rows=result.get('sequence_results')
        return bool(result.get('status')=='EFFECT_VERIFIED' and result.get('goal_verified') is True
                    and result.get('operational_route')=='NATIVE_SYSTEM_SEQUENCE'
                    and isinstance(rows,list) and len(rows)==len(native['steps'])
                    and all(r.get('step')==step and r.get('status')=='EFFECT_VERIFIED'
                            and r.get('goal_verified') is True and r.get('dispatched') is True
                            for r,step in zip(rows,native['steps'])))
    return bool(receipt.get('capability')=='open_start_menu' and receipt.get('strategy')=='direct_native'
        and mode and result.get('status')=='EFFECT_VERIFIED'
        and result.get('operational_route')=='NATIVE_START_MENU' and result.get('activation_method')==mode
        and result.get('dispatched') is True and result.get('goal_verified') is True)

def record_decider(journal,text,task_id,receipt,result):
    from intent_translation import CAPABILITIES,DECIDER_PLANS,DECIDER_SCHEMA_VERSION
    import math,re
    if journal is None:return 'JOURNAL_UNAVAILABLE'
    cap=receipt.get('capability')
    plan=receipt.get('strategy')
    if cap not in CAPABILITIES:cap='uncertain'
    if plan not in DECIDER_PLANS:plan='abstain'
    source=receipt.get('source')
    if source not in ('CLOUD','LOCAL_MEMORY','LOCAL_FALLBACK'):source='LOCAL_FALLBACK'
    confidence=receipt.get('confidence')
    if type(confidence) not in (int,float) or not math.isfinite(confidence) or not 0<=confidence<=1:confidence=0.
    outcome=result.get('status')
    if not isinstance(outcome,str) or not re.fullmatch('[A-Z_]{1,64}',outcome):outcome='UNCONFIRMED'
    if not isinstance(task_id,str) or not re.fullmatch('[a-f0-9]{32}',task_id):return 'JOURNAL_UNAVAILABLE'
    eligible=source in ('CLOUD','LOCAL_MEMORY') and receipt.get('code')=='TRANSLATED'
    verified=int(eligible and _decision_verified(text,receipt,result))
    if eligible and not verified and result.get('status')=='EFFECT_VERIFIED' and result.get('goal_verified') is True:
        from system_intent import start_menu_goal,system_sequence
        mode=start_menu_goal(text);native=system_sequence(text)
        if (cap=='open_start_menu' and plan=='direct_native' and mode and result.get('operational_route')=='NATIVE_START_MENU'
                and result.get('activation_method')==mode and result.get('dispatched') is False):
            verified=2  # independently observed satisfied state, not a new demonstration
        elif cap=='native_system_sequence' and plan=='sequence' and native and result.get('operational_route')=='NATIVE_SYSTEM_SEQUENCE':
            rows=result.get('sequence_results')
            if isinstance(rows,list) and len(rows)==len(native['steps']) and all(r.get('step')==step and r.get('goal_verified') is True for r,step in zip(rows,native['steps'])):
                verified=2
    with closing(sqlite3.connect(journal.path,timeout=.15)) as conn,conn:
        conn.execute(_DECISION_SCHEMA)
        conn.execute('INSERT OR IGNORE INTO decider_routes VALUES(?,?,?,?,?,?,?,?,?,?)',
            (task_id,_decision_fingerprint(text),DECIDER_SCHEMA_VERSION,time.time(),cap,plan,float(confidence),source,outcome,verified))
        conn.execute('DELETE FROM decider_routes WHERE task_id IN (SELECT task_id FROM decider_routes ORDER BY created DESC LIMIT -1 OFFSET 512)')
    return 'VERIFIED_EXPERIENCE_SAVED' if verified==1 else 'STATE_VERIFIED_NOT_NEW_EXPERIENCE' if verified==2 else 'DECISION_LOGGED_NOT_LEARNED'

def recall_decider(journal,text):
    from intent_translation import parse,DECIDER_SCHEMA_VERSION
    from system_intent import start_menu_goal,system_sequence
    if journal is None:return None
    if start_menu_goal(text) is not None:capability,strategy,target='open_start_menu','direct_native',text
    elif system_sequence(text) is not None:capability,strategy,target='native_system_sequence','sequence',''
    else:return None
    try:
        with closing(sqlite3.connect(journal.path,timeout=.15)) as conn:
            params=(_decision_fingerprint(text),DECIDER_SCHEMA_VERSION)
            rows=conn.execute('SELECT capability,strategy,confidence,source,verified FROM decider_routes WHERE fingerprint=? AND schema=? ORDER BY created DESC LIMIT 512',params).fetchall()
    except sqlite3.Error:return None
    if not rows or not rows[0][4]:return None
    # A verified candidate may be reused only for a known native goal.
    # Three independently verified effect episodes consolidate it; cache
    # hits do not count as new teacher evidence. Failed effect invalidates reuse.
    consecutive=[]
    for row in rows:
        if row[:2]!=(capability,strategy) or not row[4]:break
        consecutive.append(row)
    teachers=[r for r in consecutive if r[3]=='CLOUD' and r[4]==1]
    verified_effects=sum(r[4]==1 for r in consecutive)
    if len(teachers)<1:return None
    decision,code=parse(json.dumps({'capability':capability,'target':target},ensure_ascii=False),text)
    if decision is None:return None
    return decision,{'stage':'DECIDER','source':'LOCAL_MEMORY','code':'TRANSLATED','schema':DECIDER_SCHEMA_VERSION,
        'model':'perplexity/pplx-decider-v1.3:free','capability':capability,'strategy':strategy,
        'confidence':min(r[2] for r in teachers),'verified_teacher_episodes':len(teachers),
        'consolidation':'CONSOLIDATED' if verified_effects>=3 else 'VERIFIED_CANDIDATE',
        'verified_effect_episodes':verified_effects,
        'remote_request':False,'action_authorized':False}


# Typed task receipts: persist each observed native skill step immediately.
# Failed or input-only steps are diagnostics, never learned skills.
_APP_SEARCH_SCHEMA="""CREATE TABLE IF NOT EXISTS app_search_receipts(
    task_id TEXT NOT NULL, ordinal INTEGER NOT NULL, created REAL NOT NULL,
    app_fingerprint TEXT NOT NULL, step TEXT NOT NULL, status TEXT NOT NULL,
    code TEXT NOT NULL, verified INTEGER NOT NULL, dispatched INTEGER NOT NULL,
    PRIMARY KEY(task_id,ordinal))"""


def record_app_search_step(journal,task_id,app,ordinal,receipt):
    import re
    if journal is None or not isinstance(task_id,str) or not re.fullmatch('[a-f0-9]{32}',task_id):return False
    if type(ordinal) is not int or not 1<=ordinal<=4:return False
    step=receipt.get('step');status=receipt.get('status');code=receipt.get('code')
    if step not in ('open_start','type_query','select_app','confirm_app') or status not in ('VERIFIED','DISPATCHED','UNCONFIRMED','UNAVAILABLE'):return False
    if not isinstance(code,str) or not re.fullmatch('[A-Z_]{1,80}',code):return False
    if not isinstance(app,dict) or not isinstance(app.get('id'),str):return False
    fingerprint=hashlib.sha256(('start-app-v1\0'+app['id']).encode('utf-8')).hexdigest()
    with closing(sqlite3.connect(journal.path,timeout=.15)) as conn,conn:
        conn.execute(_APP_SEARCH_SCHEMA)
        conn.execute('INSERT OR IGNORE INTO app_search_receipts VALUES(?,?,?,?,?,?,?,?,?)',
                     (task_id,ordinal,time.time(),fingerprint,step,status,code,int(receipt.get('verified') is True),int(receipt.get('dispatched') is True)))
        conn.execute('DELETE FROM app_search_receipts WHERE rowid IN (SELECT rowid FROM app_search_receipts ORDER BY created DESC LIMIT -1 OFFSET 2048)')
    return True
