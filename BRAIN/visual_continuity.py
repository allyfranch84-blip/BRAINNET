"""Continuous peripheral vision; optional configured local detector, no LLM, disk or actuator."""
from threading import Event, Lock, Thread
from copy import deepcopy
from time import monotonic
from PIL import Image, ImageChops


def peripheral_delta(previous, current):
    """Exact differences on the already reduced RGB grid, not object motion.

    A cell changed when any channel differs. Intensity is the mean over
    cells of the maximum absolute RGB channel difference (0..255).
    A baseline has no comparison and must not look like zero change.
    """
    if previous is None:
        return None, {}
    red, green, blue = ImageChops.difference(previous, current).split()
    delta = ImageChops.lighter(ImageChops.lighter(red, green), blue)
    hist = delta.histogram()
    cells = delta.width * delta.height
    return delta.getbbox(), {
        'changed_fraction': (cells-hist[0])/cells,
        'mean_max_rgb_delta': sum(i*n for i,n in enumerate(hist))/cells,
    }


class ContinuousVision:
    def __init__(self,engine=None):
        self.engine=engine
        self._lock = Lock()
        self._stop = Event()
        self._thread = None
        self._state = {'status': 'IDLE'}

    def snapshot(self):
        with self._lock:
            return {**deepcopy(self._state), 'action_authorized': False,
                    'semantic_verified': False, 'llm_calls': 0}

    def stop(self):
        with self._lock:
            self._stop.set()
            was_live=self._state.get('status') in ('STARTING','SAMPLING')
            self._state = {'status': 'STOPPED'}
            if was_live:
                try:
                    temporal=getattr(getattr(self.engine,'wave_monitor',None),'temporal',None)
                    if temporal is not None:
                        ended=monotonic()
                        temporal.publish('visual_peripheral','CANCELLED',ended,ended,terminal=True)
                except Exception:
                    pass
        return self.snapshot()

    def close(self, timeout=2):
        self.stop()
        with self._lock:
            thread=self._thread
        if thread is not None:thread.join(timeout)
        return thread is None or not thread.is_alive()

    def start(self, *, rect, capture, valid, seconds, fps, authorized=False, automatic=False, busy=lambda:False, monitor=None):
        if authorized is not True:
            raise PermissionError('EXPLICIT_CAPTURE_AUTHORIZATION_REQUIRED')
        if ((automatic is True and (seconds is not None or type(fps) is not int or not 1<=fps<=2))
                or (automatic is not True and (type(seconds) is not int or not 1<=seconds<=60))
                or type(fps) is not int or not 1 <= fps <= 120
                or not isinstance(rect, (tuple, list)) or len(rect) != 4
                or any(type(v) is not int for v in rect)
                or rect[2] <= rect[0] or rect[3] <= rect[1]
                or (rect[2]-rect[0])*(rect[3]-rect[1]) > 8294400):
            raise ValueError('INVALID_CAPTURE_BUDGET')
        rect = tuple(rect)
        with self._lock:
            if self._thread is not None and self._thread.is_alive():
                return {'status': 'BUSY', 'action_authorized': False}
            self._stop.clear()
            self._state = {'status': 'STARTING', 'frames': 0, 'requested_fps': fps, 'automatic': automatic is True,'monitor':monitor,'rect':rect}
            self._thread = Thread(target=self._run, args=(rect, capture, valid, seconds, fps, automatic is True, busy, monitor), name='brainnet-genesis', daemon=True)
            self._thread.start()
        return self.snapshot()

    def _run(self, rect, capture, valid, seconds, fps, automatic, busy, monitor):
        start = monotonic()
        deadline = float('inf') if automatic else start + seconds
        previous = None
        frames = changed = stable = 0
        status = 'COMPLETED'
        scene=None;last_change_at=0;last_change_bbox=None;last_analysis=None;analysis_status='NOT_RUN'
        last_temporal=None
        if automatic:
            from genesis_scene import SceneAccumulator
            accumulator=SceneAccumulator(self.engine)
        try:
            while not self._stop.is_set() and monotonic() < deadline:
                tick = monotonic()
                if valid() is not True:
                    status = 'TARGET_CHANGED'
                    break
                frame = capture(rect)
                if frame.size != (rect[2]-rect[0], rect[3]-rect[1]):
                    status = 'CAPTURE_UNAVAILABLE'
                    break
                if self._stop.is_set() or monotonic() >= deadline:
                    break
                if valid() is not True:
                    status = 'TARGET_CHANGED'
                    break
                small = frame.convert('RGB').resize((160, 90), Image.Resampling.BOX)
                baseline=previous is None
                box, change_metrics = peripheral_delta(previous, small)
                if not baseline:
                    changed += int(box is not None)
                    stable = stable + 1 if box is None else 0
                previous = small
                sampled_at=monotonic()
                if box is not None:
                    last_change_at=sampled_at
                    last_change_bbox=box
                # Only a composite from this accepted frame can be observed.
                scene_vector = None
                # Deep peripheral analysis is bounded and yields to foreground.
                if automatic and not busy() and (last_analysis is None or sampled_at-last_analysis>=4 or (last_change_at>last_analysis and sampled_at-last_analysis>=1.5)):
                    last_analysis=sampled_at
                    try:
                        from visual_feature_scan import scan_frame
                        from visual_object_detector import detect_configured
                        reduced=frame.copy()
                        reduced.thumbnail((640,640),Image.Resampling.BOX)
                        summary=scan_frame(reduced,monitor or 1)['summary']
                        detector=detect_configured(reduced,active=lambda:not self._stop.is_set() and valid() is True and not busy())
                        if not self._stop.is_set() and valid() is True:
                            scene=accumulator.update(summary,detector,sampled_at)
                            analysis_status=scene['status']
                            scene_vector=accumulator.vector
                    except Exception as exc:
                        scene=None
                        analysis_status='UNAVAILABLE_'+type(exc).__name__
                del frame
                if self._stop.is_set() or valid() is not True:
                    status='TARGET_CHANGED';break
                frames += 1
                elapsed = monotonic()-start
                cost = monotonic()-tick
                # Automatic background observation yields to foreground tasks;
                # no backlog and no catch-up bursts. Manual FPS stays explicit.
                target_fps = (.5 if busy() else 1 if stable>=6 else fps) if automatic else fps
                interval = max(1/target_fps,cost*8) if automatic else 1/fps
                with self._lock:
                    if self._stop.is_set():
                        break
                    self._state = {'status': 'SAMPLING', 'frames': frames,
                                   'changed_samples': changed, 'requested_fps': fps,
                                   'sample_fps': frames/max(elapsed, 1e-9),
                                   'automatic': automatic, 'target_fps': 1/interval,
                                   'last_sample_ms': cost*1000,
                                   'changed_grid_bbox': box, 'grid_size': (160, 90),
                                   'pixel_change_metrics': change_metrics,
                                   'observed_at': sampled_at,'monitor':monitor,'rect':rect,
                                   'last_change_at':last_change_at,'last_change_bbox':last_change_bbox,
                                   'scene':scene,'analysis_status':analysis_status}
                    # Expose the actual completed scene composite, rather than
                    # only its intermediate feature seeds. This background
                    # worker has no task scope: do not grant scoped recall
                    # or identity/semantic authority. Existing monitor limits apply.
                    if scene_vector is not None:
                        try:
                            from wave_scope import wave_origin
                            monitor_owner=getattr(self.engine,'wave_monitor',None)
                            if monitor_owner is not None:
                                with wave_origin('vision'):
                                    monitor_owner.observe('bundling',scene_vector)
                        except Exception:
                            pass
                    # Reuse the actual already-acquired frame interval, not
                    # analysis/inference time. Bounded metadata only. Keep
                    # focal ROI evidence separate from peripheral sampling.
                    if last_temporal is None or sampled_at-last_temporal>=.5:
                        last_temporal=sampled_at
                        try:
                            temporal=getattr(getattr(self.engine,'wave_monitor',None),'temporal',None)
                            if temporal is not None:
                                temporal.publish('visual_peripheral',
                                    'BASELINE' if baseline else 'CHANGED' if box is not None else 'STABLE',
                                    tick,sampled_at,metrics=change_metrics)
                        except Exception:
                            pass
                self._stop.wait(max(0, min(deadline, tick+interval)-monotonic()))
        except Exception:
            status = 'CAPTURE_UNAVAILABLE'
        finally:
            previous = None
            with self._lock:
                if not self._stop.is_set():
                    # A terminal stream is not a live sample; invalidate
                    # freshness even if its last frame is only milliseconds old.
                    try:
                        temporal=getattr(getattr(self.engine,'wave_monitor',None),'temporal',None)
                        if temporal is not None:
                            ended=monotonic()
                            temporal.publish('visual_peripheral',
                                'CONTEXT_CHANGED' if status=='TARGET_CHANGED' else 'UNAVAILABLE',ended,ended,terminal=True)
                    except Exception:
                        pass
                    self._state = {'status': status, 'frames': frames, 'changed_samples': changed,
                                   'requested_fps': fps, 'automatic': automatic,
                                   'sample_fps': frames/max(monotonic()-start, 1e-9)}
