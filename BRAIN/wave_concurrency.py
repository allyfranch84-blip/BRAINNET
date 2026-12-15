"""Completed host interval overlap, not processor execution or device synchronization."""
from itertools import combinations
from functools import wraps
from time import monotonic

GROUPS = {
    'perception': ('spatial','windows','uia','visual_roi','visual_peripheral'),
    'audio': ('microphone','audio_output'),
    'memory': ('moac','situation','hmem_recall','hmem_record','pdag_recall','pdag_update'),
    'motor': ('motor',),
    'command': ('host_command',),
    'inference': ('host_inference',),
    'expression': ('host_expression',),
    'action_worker': ('host_action',),
    'verification': ('host_verification',),
}


def summarize_intervals(history, now, window):
    """Union durations by group; clip intervals to the observation window.

    Count all retained attempts, not just successful observations. Command is
    an envelope that can contain memory and motor; overlap is not independence.
    """
    events={}; counts=dict.fromkeys(GROUPS,0)
    for group,sources in GROUPS.items():
        for source in sources:
            for row in history.get(source,()):
                a,b=max(now-window,row['started']),min(now,row['ended'])
                if b<a:
                    continue
                counts[group]+=1
                if b==a:
                    continue
                events.setdefault(a,[]).append((group,1))
                events.setdefault(b,[]).append((group,-1))
    active=dict.fromkeys(GROUPS,0); durations=dict.fromkeys(GROUPS,0.)
    overlaps={p:0. for p in combinations(GROUPS,2)}
    previous=now-window; multi=0.; peak=0
    for t,changes in sorted(events.items()):
        dt=t-previous
        present=[g for g in GROUPS if active[g]>0]
        if dt>0:
            for g in present: durations[g]+=dt
            for p in combinations(present,2): overlaps[p]+=dt
            if len(present)>1: multi+=dt
            peak=max(peak,len(present))
        for group,delta in changes: active[group]+=delta
        previous=t
    return {'schema':'waves.concurrency.v1','status':'RECORDED_INTERVALS' if any(counts.values()) else 'EMPTY',
            'window_ms':window*1000,'groups':{g:{'intervals':counts[g],'covered_ms':durations[g]*1000} for g in GROUPS},
            'pairs':[{'a':a,'b':b,'overlap_ms':v*1000} for (a,b),v in overlaps.items() if v>0],
            'multi_group_ms':multi*1000,'peak_groups':peak,'completed_intervals_only':True,
            'command_is_envelope':True,'parallel_execution_verified':False,'action_authorized':False,
            'action_worker_is_envelope':True,'expression_is_gui_dispatch':True,
            'same_task_overlap_verified':False,'goal_effect_verified':False}


def observe_command(fn):
    """Observe host return/exception, not physical completion or success."""
    @wraps(fn)
    def wrapped(self,*args,**kwargs):
        started=monotonic(); status='FAILED'
        try:
            result=fn(self,*args,**kwargs)
            status='COMPLETED'
            return result
        finally:
            try:
                from temporal_evidence import publish_temporal
                publish_temporal(self._kernel,'host_command',status,started,monotonic())
            except Exception:
                pass
    return wrapped


def runtime_activity(kernel, bridge):
    """Best-effort counts of existing host workers; never start or stop them."""
    def alive(thread):
        return bool(thread is not None and thread.is_alive())
    lock=getattr(kernel,'_runtime_task_lock',None)
    registered=None
    if lock is not None and lock.acquire(blocking=False):
        try:
            registered=len(kernel._runtime_tasks)
        finally:
            lock.release()
    present=getattr(kernel,'perceptual_present',None)
    observer=getattr(kernel,'_adaptive_observer',None)
    actuator=getattr(kernel,'bridge',None)
    ear=getattr(bridge,'_ear',None)
    return {'schema':'waves.runtime_activity.v1','registered_tasks':registered,
            'registered_includes_pending_authorization':True,
            'present_workers':sum(alive(t) for t in getattr(present,'_threads',())),
            'adaptive_observer_alive':alive(getattr(observer,'_thread',None)),
            'microphone_worker_alive':alive(getattr(ear,'_thread',None)),
            'actuator_workers':sum(not w.done() for w in getattr(actuator,'_workers',())),
            'physical_input_exclusive':True,'atomic_snapshot':False,'action_authorized':False}


def record_inference_intervals(owner,budget):
    """Emit host-side terminal inference intervals at budget exit; no remote claim."""
    try:
        from temporal_evidence import publish_temporal
        rows=[]
        for op in budget.snapshot().get('operations',{}).values():
            if op.get('kind')!='inference' or op.get('status') not in ('FINISHED','REMOTE_UNCONFIRMED'):
                continue
            started=op.get('started'); elapsed=op.get('elapsed_s')
            if type(started) not in (int,float) or type(elapsed) not in (int,float) or elapsed<0:
                continue
            rows.append((started+elapsed,started,'COMPLETED' if op['status']=='FINISHED' else 'PARTIAL'))
        for ended,started,status in sorted(rows):
            publish_temporal(owner,'host_inference',status,started,ended)
    except Exception:
        pass



def perception_during_inference(history, now, window):
    """Receipts delivered during retained host inference intervals, not GPU work.

    Distinguish useful observations from failed attempts. A completed interval
    is measured retrospectively; no claim about an inference still in flight.
    """
    intervals=[(max(now-window,r['started']),min(now,r['ended']))
               for r in history.get('host_inference',()) if r['status']=='COMPLETED']
    intervals=[(a,b) for a,b in intervals if b>a]
    merged=[]
    for a,b in sorted(intervals):
        if merged and a<=merged[-1][1]:
            merged[-1]=(merged[-1][0],max(b,merged[-1][1]))
        else:
            merged.append((a,b))
    coverage=sum(b-a for a,b in merged)
    good={'spatial':('OBSERVED','PARTIAL'),'windows':('OBSERVED','PARTIAL'),
          'uia':('OBSERVED','PARTIAL'),'visual_roi':('BASELINE','CHANGED','STABLE'),
          'visual_peripheral':('BASELINE','CHANGED','STABLE'),
          'microphone':('CAPTURED',),'audio_output':('OBSERVED',)}
    sources={}
    for name,statuses in good.items():
        attempts=useful=0; longest=0.
        for a,b in merged:
            times=[]
            for row in history.get(name,()):
                t=row['received_at']
                if a<=t<b:
                    attempts+=1
                    if row['status'] in statuses and a<=row['started']<=row['ended']<=t:
                        useful+=1;times.append(t)
            edges=[a,*sorted(times),b]
            longest=max(longest,max(y-x for x,y in zip(edges,edges[1:])))
        sources[name]={'receipts':attempts,'acquired_and_delivered':useful,
                       'max_gap_ms':longest*1000 if merged else None}
    return {'schema':'waves.perceptual_continuity.v1',
            'status':'RECORDED' if merged else 'NO_CONFIRMED_HOST_INTERVAL',
            'host_interval_ms':coverage*1000,'intervals':len(merged),'sources':sources,
            'partial_inference_excluded':True,'retained_receipts_only':True,
            'physical_parallelism_verified':False,'action_authorized':False}
