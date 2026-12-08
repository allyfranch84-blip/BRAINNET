"""Explicit, bounded AV observation for a selected episode; volatile only.

Trusted caller supplies a live capture predicate and a scoped episode reader.
No new authorization, worker, automatic recording, media retention or database write.
"""
from math import isfinite
from time import monotonic
from audio_perception import observe_system_audio
from visual_temporal import TemporalRegion, window_context_matches


def _number(value):
    return type(value) in (int, float) and isfinite(value)


def acquire_pair(reader, scope, episode_id, *, authorized, visual_args,
                 backend=None, clock=monotonic):
    """One ROI then one output-mix sample. Host intervals are not sensor clocks."""
    result = {'schema':'waves.av_acquisition.v1','status':'UNAVAILABLE',
              'clock':'MONOTONIC_HOST_SESSION','events':[], 'episode_linked':False,
              'persisted':False,'sensor_sync_verified':False,'causality_verified':False,
              'same_source_verified':False,'same_experience_verified':False,
              'acquisition_mode':'SEQUENTIAL','execution_authorized':False}
    revoked = False
    def allowed():
        nonlocal revoked
        if not revoked:
            try:
                revoked = not (callable(authorized) and authorized() is True)
            except Exception:
                revoked = True
        return not revoked
    def anchor():
        node=reader.get_episodic_node(episode_id)
        return (node.get('node_id'),node.get('session_id'),node.get('context')) if isinstance(node,dict) else None
    if not allowed():
        return {**result,'status':'AUTHORIZATION_REQUIRED'}
    try:
        if not isinstance(scope,str) or not scope or not isinstance(episode_id,str) or not 1<=len(episode_id)<=128:
            return result
        initial=anchor()
        if initial is None or initial[:2]!=(episode_id,scope):
            return result
        if not isinstance(visual_args,dict) or set(visual_args)!={'app','roi','context','capture','process_started'}:
            return result
        # Freeze the caller's target before visual or audio observations.
        original = visual_args['app']
        if not isinstance(original, dict):
            return result
        app = {k:original.get(k) for k in ('hwnd','pid','process_started','window_rect')}
        if isinstance(app['window_rect'], (list,tuple)):
            app['window_rect'] = tuple(app['window_rect'])
        visual_args = {**visual_args, 'app':app}
        context_lost = False
        def audio_allowed():
            nonlocal context_lost
            if not allowed() or context_lost:
                return False
            context_lost = not window_context_matches(
                app['hwnd'], app['pid'], app['process_started'], app['window_rect'],
                visual_args['context'], visual_args['process_started'])
            return not context_lost
        # Fresh baseline avoids carrying ROI samples across invocations or scopes.
        region=TemporalRegion(clock=clock)
        def guarded_capture(roi):
            if not allowed():
                raise PermissionError('CAPTURE_REVOKED')
            return visual_args['capture'](roi)
        start=clock()
        if not allowed():
            return {**result,'status':'AUTHORIZATION_REQUIRED'}
        vis=region.sample(**{**visual_args,'capture':guarded_capture},authorized=True)
        end=clock()
        region.clear()
        if not allowed():
            return {**result,'status':'AUTHORIZATION_REQUIRED'}
        events=[]
        if (vis.get('status')=='BASELINE' and vis.get('capture_performed') is True
                and all(_number(v) for v in (start,end,vis.get('observed_at')))
                and 0<=start<=vis['observed_at']<=end):
            events.append({'source':'visual_roi','status':'BASELINE','started':start,'ended':end,
                           'timing_basis':'HOST_SAMPLE_ENVELOPE_NOT_DEVICE_TIMESTAMP',
                           'metrics':{'capture_pixels':vis['capture_pixels']}})
        # Never open system output after a failed or invalid ROI observation.
        if events:
            if anchor()!=initial:
                return {**result,'status':'EPISODE_CHANGED'}
            if not audio_allowed():
                return {**result,'status':'AUTHORIZATION_REQUIRED' if revoked else 'CONTEXT_CHANGED'}
            audio=observe_system_audio(authorized=audio_allowed,backend=backend,clock=clock)
            now=clock()
            if not audio_allowed() or audio.get('status')=='AUTHORIZATION_REQUIRED':
                return {**result,'status':'AUTHORIZATION_REQUIRED' if revoked else 'CONTEXT_CHANGED'}
            if (audio.get('status')=='OBSERVED' and all(_number(v) for v in (audio.get('started'),audio.get('ended'),now))
                    and end<=audio['started']<=audio['ended']<=now):
                metrics=audio['metrics']
                events.append({'source':'audio_output','status':'OBSERVED',
                               'started':audio['started'],'ended':audio['ended'],
                               'timing_basis':'HOST_POLL_AND_READ_NOT_DEVICE_TIMESTAMP',
                               'metrics':{k:metrics[k] for k in ('rms','peak','clipped_fraction','sample_duration_ms')}})
        if not allowed():
            return {**result,'status':'AUTHORIZATION_REQUIRED'}
        if anchor()!=initial:
            return {**result,'status':'EPISODE_CHANGED'}
        if not allowed():
            return {**result,'status':'AUTHORIZATION_REQUIRED'}
        if events and not audio_allowed():
            return {**result,'status':'AUTHORIZATION_REQUIRED' if revoked else 'CONTEXT_CHANGED'}
        # Explicit caller link, not evidence that the old episode and new samples
        # describe the same experience. No episode identifier in the result.
        return {**result,'status':'HOST_PAIR_OBSERVED' if len(events)==2 else 'PARTIAL' if events else 'NO_OBSERVATION',
                'episode_linked':bool(events),'events':events,
                'missing_sources':[s for s in ('visual_roi','audio_output') if s not in {e['source'] for e in events}],
                'host_gap_ms':(events[1]['started']-events[0]['ended'])*1000 if len(events)==2 else None}
    except Exception:
        return result
