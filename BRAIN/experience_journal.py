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


def teacher_open_verified(app,plan,result):
    """Admission for the experimental public application-open goal."""
    from intent_grounding import canonical_app
    import math
    window=result.get('context_window') or {}
    return bool(app and canonical_app(app)==app
                and plan=={'status':'execute','steps':[{'action':'open_app','target':app}]}
                and result.get('status')=='EFFECT_VERIFIED'
                and result.get('dispatched') is True
                and canonical_app(window.get('app',''))==app
                and type(window.get('hwnd')) is int and window['hwnd']>0
                and type(window.get('pid')) is int and window['pid']>0
                and type(window.get('started')) in (int,float)
                and math.isfinite(window['started']) and window['started']>0
                and experience_projection(plan,result) is not None)


class ExperienceJournal:
    def __init__(self,directory):
        self.path=Path(directory)/'experience_journal.db'

    def append(self,task_id,plan,result,*,teacher_app=None):
        receipt=verified_receipt(plan,result)
        if receipt is None:
            return None
        label,payload=receipt
        if teacher_app is not None:
            if (result.get('motor_source')!='FREE_TEACHER'
                    or not teacher_open_verified(teacher_app,plan,result)):
                return None
            label='teacher-open:v1:'+teacher_app
            payload={**payload,'lesson_app':teacher_app,'source':'verified_local_teacher_open'}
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


    def recall_teacher_open(self,text,*,budget):
        """Read the existing journal; re-ground a previously verified public skill.

        The stored plan never supplies permission or live window identity.
        """
        from intent_grounding import public_teacher_app, ground_plan
        from memory_recall import read_record
        app=public_teacher_app(text)
        if app is None or not self.path.is_file():
            return None
        deadline=min(budget.deadline_monotonic,time.monotonic()+.3)
        try:
            budget.check_active()
            with closing(sqlite3.connect(self.path.resolve().as_uri()+'?mode=ro',uri=True,timeout=.1)) as conn:
                conn.execute('PRAGMA query_only=ON')
                conn.set_progress_handler(lambda:int(budget.cancellation_event.is_set()
                                                      or time.monotonic()>=deadline),1000)
                row=conn.execute('SELECT id FROM verified_experiences WHERE label=? ORDER BY timestamp DESC LIMIT 1',
                                 ('teacher-open:v1:'+app,)).fetchone()
            if row is None:
                return None
            record=read_record(self.path.parent,'verified_experiences',row[0],budget=budget)
            if record.get('status')!='OBSERVED' or not record.get('integrity_checked'):
                return None
            data=json.loads(record['payload'])
            expected=[{'action':'open_app','target':app}]
            if (data.get('lesson_app')!=app or data.get('source')!='verified_local_teacher_open'
                    or data.get('steps')!=expected or data.get('effect_verified') is not True
                    or data.get('execution_authorized') is not False
                    or data.get('context_revalidation_required') is not True):
                return None
            budget.check_active()
            return ground_plan(text,{'status':'execute','steps':expected})
        except (sqlite3.Error,ValueError,TypeError,KeyError,OSError):
            return None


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
