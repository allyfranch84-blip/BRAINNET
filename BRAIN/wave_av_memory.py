"""Bounded, explicit AV metadata persistence in the existing HMEM database.
Trusted caller supplies live capture+storage consent and a live scope predicate.
No native capture on recall, no raw media, no automatic recording.
"""
from contextlib import closing
import json
import sqlite3
from math import isfinite
from pathlib import Path
from time import monotonic, time
from uuid import uuid4
from wave_av_acquisition import acquire_pair
from visual_temporal import window_context_matches

MAX_SCOPE = 16
MAX_TOTAL = 256
MAX_BYTES = 2048
TABLE = 'hmem_wave_av_receipts'
SCHEMA = '''CREATE TABLE IF NOT EXISTS hmem_wave_av_receipts (
 capture_id TEXT PRIMARY KEY, scope TEXT NOT NULL, episode_id TEXT NOT NULL,
 recorded_at REAL NOT NULL, receipt TEXT NOT NULL,
 FOREIGN KEY(episode_id) REFERENCES hmem_nodes(node_id) ON DELETE CASCADE)'''


def _allowed(predicate):
    try:
        return callable(predicate) and predicate() is True
    except Exception:
        return False


def _scope(value):
    return isinstance(value,str) and 1<=len(value)<=80 and value!='semantic-public' and all(c.isascii() and (c.isalnum() or c in '_-') for c in value)


def _connect(path, mode):
    con=sqlite3.connect(Path(path).resolve().as_uri()+'?mode='+mode,uri=True,timeout=.5)
    con.execute('PRAGMA foreign_keys=ON')
    if mode=='ro': con.execute('PRAGMA query_only=ON')
    return con


def _exists(con):
    return con.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?",(TABLE,)).fetchone() is not None


def _anchor(con,scope,eid):
    return con.execute('SELECT context_tuple,timestamp,step_idx FROM hmem_nodes WHERE node_id=? AND session_id=?',(eid,scope)).fetchone()


def _number(v,lo,hi):
    return type(v) in (int,float) and isfinite(v) and lo<=v<=hi


def _canonical(events):
    if not isinstance(events,list) or not 1<=len(events)<=2:
        raise ValueError('INVALID_EVENTS')
    result=[]; last=0.
    for i,event in enumerate(events):
        source=('visual_roi','audio_output')[i]
        timing=('HOST_SAMPLE_ENVELOPE_NOT_DEVICE_TIMESTAMP','HOST_POLL_AND_READ_NOT_DEVICE_TIMESTAMP')[i]
        if event['source']!=source or event['status']!=('BASELINE','OBSERVED')[i] or event['timing_basis']!=timing:
            raise ValueError('INVALID_SOURCE')
        start,end=event['started'],event['ended']
        if not _number(start,last,10.) or not _number(end,start,10.) or (i==0 and start!=0):
            raise ValueError('INVALID_INTERVAL')
        metrics=event['metrics']
        bounds=({'capture_pixels':(1,307200)} if i==0 else
                {'rms':(0,1),'peak':(0,1),'clipped_fraction':(0,1),'sample_duration_ms':(1,200)})
        if set(metrics)!=set(bounds) or any(not _number(metrics[k],*bounds[k]) for k in bounds):
            raise ValueError('INVALID_METRICS')
        if i==0 and type(metrics['capture_pixels']) is not int: raise ValueError('INVALID_PIXELS')
        result.append(dict(source=source,status=event['status'],started=start,ended=end,timing_basis=timing,metrics=dict(metrics)))
        last=end
    return result


def _result(status,**extra):
    return dict(status=status,persisted=False,execution_authorized=False,**extra)


def capture_and_store(reader, scope, episode_id, *, authorized, scope_live, visual_args,
                      backend=None, clock=monotonic, wall_clock=time):
    """One explicitly consented acquisition; commit only bounded metadata."""
    from adaptive_resource_controller import current_task_budget, BudgetExhausted
    budget=current_task_budget.get()
    denial=None
    def allowed():
        nonlocal denial
        if denial is not None:
            return False
        if current_task_budget.get() is not budget:
            denial='CONTEXT_CHANGED'
            return False
        if budget is not None:
            try:
                budget.check_active()
            except BudgetExhausted:
                denial='BUDGET_EXHAUSTED'
                return False
        if not _allowed(authorized) or not _allowed(scope_live):
            denial='AUTHORIZATION_REQUIRED'
            return False
        return True
    if not allowed(): return _result(denial)
    if not _scope(scope) or getattr(reader,'scope',None)!=scope or not isinstance(episode_id,str) or not 1<=len(episode_id)<=128:
        return _result('UNAVAILABLE')
    try:
        path=reader.path
        original=visual_args['app']
        app={k:original.get(k) for k in ('hwnd','pid','process_started','window_rect')}
        if isinstance(app['window_rect'],(tuple,list)):
            app['window_rect']=tuple(app['window_rect'])
        visual_args={**visual_args,'app':app}
        def context_matches():
            return window_context_matches(app['hwnd'],app['pid'],app['process_started'],
                app['window_rect'],visual_args['context'],visual_args['process_started'])
        with closing(_connect(path,'ro')) as con:
            anchor=_anchor(con,scope,episode_id)
            if anchor is None: return _result('UNAVAILABLE')
            if _exists(con) and (con.execute('SELECT count(*) FROM hmem_wave_av_receipts WHERE scope=?',(scope,)).fetchone()[0]>=MAX_SCOPE or con.execute('SELECT count(*) FROM hmem_wave_av_receipts').fetchone()[0]>=MAX_TOTAL):
                return _result('CAPACITY_LIMIT')
        receipt=acquire_pair(reader,scope,episode_id,authorized=allowed,visual_args=visual_args,backend=backend,clock=clock)
        if not allowed(): return _result(denial)
        if receipt['status'] not in ('HOST_PAIR_OBSERVED','PARTIAL') or not receipt['episode_linked']:
            return _result(receipt['status'])
        origin=receipt['events'][0]['started']
        events=_canonical([{**e,'started':e['started']-origin,'ended':e['ended']-origin} for e in receipt['events']])
        raw=json.dumps(events,separators=(',',':'),allow_nan=False)
        stamp=wall_clock()
        if len(raw.encode('utf-8'))>MAX_BYTES or not _number(stamp,1,253402300799): return _result('INVALID_RECORD')
        with closing(_connect(path,'rw')) as con:
            con.execute('BEGIN IMMEDIATE')
            if not allowed(): return _result(denial)
            if _anchor(con,scope,episode_id)!=anchor or not context_matches():
                return _result('CONTEXT_CHANGED')
            con.execute(SCHEMA)
            if (con.execute('SELECT count(*) FROM hmem_wave_av_receipts WHERE scope=?',(scope,)).fetchone()[0]>=MAX_SCOPE or con.execute('SELECT count(*) FROM hmem_wave_av_receipts').fetchone()[0]>=MAX_TOTAL):
                return _result('CAPACITY_LIMIT')
            con.execute('INSERT INTO hmem_wave_av_receipts VALUES (?,?,?,?,?)',(uuid4().hex,scope,episode_id,stamp,raw))
            if not context_matches(): return _result('CONTEXT_CHANGED')
            if not allowed(): return _result(denial)
            con.commit()
        return {**_result('STORED_METADATA',events=len(events)),'persisted':True}
    except Exception:
        return _result('UNAVAILABLE')


def recall_acquisitions(reader,scope,episode_id,*,expected_anchor=None):
    result=dict(status='UNAVAILABLE',records=[],sensor_sync_verified=False,
                same_experience_verified=False,execution_authorized=False,
                clock='RELATIVE_HOST_PER_CAPTURE_NOT_DEVICE_TIME')
    try:
        if not _scope(scope) or reader.scope!=scope: return result
        with closing(_connect(reader.path,'ro')) as con:
            # Anchor and rows belong to the same read transaction.
            con.execute('BEGIN')
            anchor=_anchor(con,scope,episode_id)
            if anchor is None: return result
            if expected_anchor is not None and anchor!=expected_anchor:
                return {**result,'status':'ANCHOR_CHANGED'}
            if not _exists(con): return {**result,'status':'NO_STORED_ACQUISITIONS'}
            rows=con.execute('''SELECT recorded_at,CASE WHEN length(CAST(receipt AS BLOB))<=? THEN receipt END
                FROM hmem_wave_av_receipts WHERE scope=? AND episode_id=? ORDER BY recorded_at,capture_id LIMIT ?''',
                (MAX_BYTES,scope,episode_id,MAX_SCOPE+1)).fetchall()
        if len(rows)>MAX_SCOPE: return {**result,'status':'TRUNCATED'}
        records=[]
        for stamp,raw in rows:
            if not _number(stamp,1,253402300799) or not isinstance(raw,str): return result
            events=_canonical(json.loads(raw))
            records.append(dict(recorded_at_unix=stamp,events=events,missing_sources=[] if len(events)==2 else ['audio_output']))
        return {**result,'status':'STORED_ACQUISITIONS' if records else 'NO_STORED_ACQUISITIONS','records':records}
    except Exception:
        return result


def delete_scope_receipts(con,scope):
    """Part of existing scope deletion transaction; no table creation on delete."""
    if not _scope(scope): raise ValueError('INVALID_SCOPE')
    if _exists(con): con.execute('DELETE FROM hmem_wave_av_receipts WHERE scope=?',(scope,))
