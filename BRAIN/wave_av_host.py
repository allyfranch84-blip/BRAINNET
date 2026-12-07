"""Trusted local host boundary for one AV metadata acquisition.

No public command/remote endpoint; local UI must supply a real confirmation
callback and cancellation event. This does not grant authority to other actions.
"""
from math import isfinite
from pathlib import Path
from threading import Event
from time import monotonic, time
from episode_chat_recall import ScopedEpisodeReader
from visual_temporal import _rect
from wave_av_memory import capture_and_store, _scope

CONSENT_SECONDS = 10.


def _result(status):
    return {'status':status,'persisted':False,'execution_authorized':False}


def capture_for_active_episode(host, episode_id, *, default_path, scope_available,
                               confirm_local, cancelled, visual_args,
                               backend=None, clock=monotonic, wall_clock=time):
    """Bind explicit local confirmation to a single episode and ROI.

    Confirmation runs outside the lifecycle lock; capture and commit run under
    that lock and are rejected while a runtime task is active. The caller
    must be trusted local UI code, not a generic chat or model. Cancellation
    and deadline are cooperative; native device I/O is not preemptible.
    """
    if not isinstance(cancelled,Event) or cancelled.is_set() or not callable(confirm_local) or not callable(scope_available):
        return _result('AUTHORIZATION_REQUIRED')
    if not isinstance(episode_id,str) or not 1<=len(episode_id)<=128:
        return _result('INVALID_EPISODE')
    try:
        kernel=host._kernel
        lock=kernel._runtime_task_lock
        registry=kernel._runtime_tasks
        scope=host._active_workspace_chat
        if not _scope(scope) or not isinstance(registry,dict):
            return _result('UNAVAILABLE')
        if not isinstance(visual_args,dict) or set(visual_args)!={'app','roi','context','capture','process_started'}:
            return _result('INVALID_TARGET')
        app=visual_args['app']
        hwnd,pid,birth=(app.get(k) for k in ('hwnd','pid','process_started'))
        bounds,roi=_rect(app.get('window_rect')),_rect(visual_args['roi'])
        if (type(hwnd) is not int or hwnd<=0 or type(pid) is not int or pid<=0
                or type(birth) not in (int,float) or not isfinite(birth) or birth<=0
                or bounds is None or roi is None
                or not(bounds[0]<=roi[0]<roi[2]<=bounds[2] and bounds[1]<=roi[1]<roi[3]<=bounds[3])
                or (roi[2]-roi[0])*(roi[3]-roi[1])>307200
                or not all(callable(visual_args[k]) for k in ('context','capture','process_started'))):
            return _result('INVALID_TARGET')
        # Freeze the exact target presented to the local confirmation.
        frozen={**visual_args,'app':{'hwnd':hwnd,'pid':pid,'process_started':birth,'window_rect':bounds},'roi':roi}
        def live():
            return (not cancelled.is_set() and host._kernel is kernel
                    and host._active_workspace_chat==scope and kernel._runtime_tasks is registry
                    and not registry and scope_available(scope) is True)
        def path_now():
            memory=getattr(kernel,'_kiwix_hmem',None)
            return Path(memory.db_path if memory is not None else default_path).resolve()
        if not lock.acquire(blocking=False):
            return _result('KERNEL_BUSY')
        try:
            if not live():
                return _result('KERNEL_BUSY' if registry else 'CONTEXT_CHANGED')
            path=path_now()
            if not path.is_file():
                return _result('UNAVAILABLE')
            reader=ScopedEpisodeReader(path,scope)
            anchor=reader.get_episodic_node(episode_id)
            if anchor is None:
                return _result('UNAVAILABLE')
        finally:
            lock.release()
        # This callback MUST display the specific target and disclose the
        # system-wide audio mix and persistent metrics to the local operator.
        request={'scope':scope,'episode_id':episode_id,'hwnd':hwnd,'pid':pid,
                 'process_started':birth,'window_rect':bounds,'roi':roi,
                 'audio_source':'WASAPI_DEFAULT_OUTPUT_MIX',
                 'retention':'METADATA_UNTIL_SCOPE_DELETION_OR_EXPLICIT_CLEANUP',
                 'raw_media_retained':False,'capture_once':True}
        if cancelled.is_set() or confirm_local(request) is not True:
            return _result('AUTHORIZATION_REQUIRED')
        started=clock()
        if type(started) not in (int,float) or not isfinite(started):
            return _result('UNAVAILABLE')
        if not lock.acquire(blocking=False):
            return _result('KERNEL_BUSY')
        try:
            if not live() or path_now()!=path or reader.get_episodic_node(episode_id)!=anchor:
                return _result('KERNEL_BUSY' if registry else 'CONTEXT_CHANGED')
            def allowed():
                now=clock()
                return live() and type(now) in (int,float) and isfinite(now) and 0<=now-started<CONSENT_SECONDS
            return capture_and_store(reader,scope,episode_id,authorized=allowed,scope_live=live,
                                     visual_args=frozen,backend=backend,clock=clock,wall_clock=wall_clock)
        finally:
            lock.release()
    except Exception:
        return _result('UNAVAILABLE')
