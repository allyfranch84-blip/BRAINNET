"""Continuous peripheral vision; optional configured local detector, no LLM, disk or actuator."""
from threading import Event, Lock, Thread
from copy import deepcopy
from time import monotonic
from PIL import Image, ImageChops


def wave_step(level, fraction, dt, *, busy, economy, attention):
    # Exponential attack and slower release, independent of sampling rate.
    from math import exp
    stimulus = max(float(attention), min(1.,max(0.,(fraction-.002)/.07)))
    target = 0. if busy or economy else stimulus
    tau = .95 if target>level else 3.5
    level += (target-level)*(1-exp(-min(1.,max(0.,dt))/tau))
    return 0. if level<.005 else level


def peripheral_vector(small, dimension, geometry=None):
    """Encode coarse spatial color with fixed position/phase bindings, no token cache."""
    import numpy as np
    if type(dimension) is not int or not 1<=dimension<=16384:
        raise ValueError('INVALID_VISUAL_DIMENSION')
    color=np.asarray(small.resize((4,4),Image.Resampling.BOX),dtype=np.float32).reshape(-1)
    # Stable random Fourier projections. Same input maps to the same unit phasors.
    rng=np.random.default_rng(73109)
    phase=rng.uniform(-np.pi,np.pi,dimension).astype(np.float32)
    for idx in range(0,len(color),8):
        signs=rng.integers(0,2,(8,dimension),dtype=np.int8)*2-1
        phase+=np.sum(signs*color[idx:idx+8,None],axis=0)/640.
    vector=np.exp(1j*phase).astype(np.complex64)
    if geometry is not None and geometry.shape==vector.shape:
        vector=np.exp(1j*np.angle(vector+.65*geometry)).astype(np.complex64)
    return vector


class ContinuousVision:
    def __init__(self,engine=None):
        self.engine=engine
        self.mode='wave'
        self.attention_until=0.
        self._lock = Lock()
        self._stop = Event()
        self._thread = None
        self.motor_image = self.motor_sample = None
        self.motor_enabled = False
        self._state = {'status': 'IDLE'}
        self._focus_request=None

    def snapshot(self):
        with self._lock:
            row=deepcopy(self._state)
            if self._focus_request is None or self._focus_request[1]<=monotonic():
                row.pop('focal',None)
            return {**row,'action_authorized':False,'semantic_verified':False,'llm_calls':0}

    def note_focus(self,roi,*,source='DESKFORGE_ATTENTION_HINT'):
        # Only the active monitor's physical geometry. This updates priority,
        # not the last sample. The existing worker crops its next real frame.
        if source not in ('DESKFORGE_ATTENTION_HINT','HOTSPOT_ATTENTION_HINT'):return False
        if not isinstance(roi,(tuple,list)) or len(roi)!=4 or any(type(x) is not int for x in roi):return False
        with self._lock:
            bounds=self._state.get('rect')
            if self._state.get('status') not in ('STARTING','SAMPLING') or not bounds:return False
            l,t,r,b=bounds;x0,y0,x1,y1=roi
            if not (l<=x0<x1<=r and t<=y0<y1<=b):return False
            x=(x0+x1)//2;y=(y0+y1)//2
            rw=min(192,max(48,(x1-x0+1)//2));rh=min(192,max(48,(y1-y0+1)//2))
            focal=(max(l,x-rw),max(t,y-rh),min(r,x+rw),min(b,y+rh))
            self.attention_until=monotonic()+4
            self._focus_request=(focal,self.attention_until,source)
            self._state.pop('focal',None)
            return True

    def stop(self):
        with self._lock:
            self._stop.set()
            self._focus_request=None
            self.motor_image=self.motor_sample=None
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
        if ((automatic is True and (seconds is not None or type(fps) is not int or not 1<=fps<=6))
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
            self._focus_request=None
            self.motor_image=self.motor_sample=None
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
        previous_occupied=None
        level=0.; last_tick=start
        focal_request=None;last_focal_sample=0.;focal_hash=None;focal=None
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
                box = None
                fraction=0.
                baseline=previous is None
                if previous is not None:
                    # Exact difference in reduced RGB space, not proof of full-frame stability.
                    diff=ImageChops.difference(previous, small)
                    box=diff.getbbox()
                    if automatic:
                        fraction=sum(diff.convert('L').histogram()[12:])/(160*90)
                    changed += int(box is not None)
                    stable = stable + 1 if box is None else 0
                previous = small
                sampled_at=monotonic()
                if box is not None:
                    last_change_at=sampled_at
                    last_change_bbox=box
                occupied=bool(busy()) if automatic else False
                economy=self.mode=='economy'
                if automatic:
                    level=wave_step(level,fraction,tick-last_tick,busy=occupied,economy=economy,
                                    attention=sampled_at<self.attention_until)
                    last_tick=tick
                # Geometry must not go blind during prolonged foreground inference.
                # While busy, refresh only the cheap CPU layer every four seconds;
                # never schedule a competing neural detector.
                interval_analysis=4 if occupied else 8 if economy else 4-3.25*level
                if automatic and (last_analysis is None or occupied!=previous_occupied or
                        sampled_at-last_analysis >= interval_analysis):
                    previous_occupied=occupied
                    last_analysis=sampled_at
                    try:
                        from visual_feature_scan import scan_frame
                        from visual_object_detector import detect_configured
                        reduced=frame.copy()
                        side=320 if economy or occupied else round(384+256*level)
                        reduced.thumbnail((side,side),Image.Resampling.BOX)
                        from visual_shape_candidates import drawing_shapes,merge_drawings
                        import numpy as np
                        try:
                            summary=scan_frame(reduced,monitor or 1)['summary']
                        except ModuleNotFoundError as exc:
                            if exc.name!='cv2':raise
                            summary={'shape_candidates':[]}
                        extra=drawing_shapes(np.asarray(reduced.convert('RGB')))
                        summary['shape_candidates']=merge_drawings(summary['shape_candidates'],extra,16)
                        # Every bounded wave analysis renews semantic evidence.
                        # Skipping alternate analyses would erase valid object tracks.
                        detector={'status':'FOREGROUND_DEFERRED' if occupied else 'ECONOMY','candidates':[]}
                        if not economy and not occupied:
                            detector=detect_configured(frame,active=lambda:not self._stop.is_set() and valid() is True and not busy())
                        if not self._stop.is_set() and valid() is True:
                            scene=accumulator.update(summary,detector,sampled_at)
                            analysis_status=scene['status']
                    except Exception as exc:
                        scene=None
                        analysis_status='UNAVAILABLE_'+type(exc).__name__
                # Same acquired image, at most two cheap ROI reductions/second.
                # No second capture, detector or VLM; pixel change is not identity.
                with self._lock:
                    focus_request=self._focus_request
                if focus_request and sampled_at<focus_request[1]:
                    if focus_request!=focal_request:
                        focal_request=focus_request;focal_hash=None;focal=None;last_focal_sample=0.
                    if sampled_at-last_focal_sample>=.5:
                        import hashlib
                        fr=focus_request[0]
                        patch=frame.crop((fr[0]-rect[0],fr[1]-rect[1],fr[2]-rect[0],fr[3]-rect[1]))
                        marker=hashlib.sha256(patch.resize((32,32),Image.Resampling.BOX).convert('L').tobytes()).digest()
                        focal={'rect':fr,'observed_at':sampled_at,'status':
                               'BASELINE' if focal_hash is None else 'STABLE' if marker==focal_hash else 'CHANGED',
                               'source':focus_request[2],'action_authorized':False}
                        last_focal_sample=sampled_at;focal_hash=marker
                else:
                    focal_request=None;focal_hash=None;focal=None
                gray=None
                if self.motor_enabled and type(monitor) is int:
                    gray=frame.convert('L')
                    gray.thumbnail((960,540),Image.Resampling.BOX)
                del frame
                if self._stop.is_set() or valid() is not True:
                    status='TARGET_CHANGED';break
                frames += 1
                elapsed = monotonic()-start
                cost = monotonic()-tick
                # Automatic background observation yields to foreground tasks;
                # no backlog and no catch-up bursts. Manual FPS stays explicit.
                target_fps = (.5 if occupied else 1 if economy else 1+(fps-1)*level) if automatic else fps
                interval = max(1/target_fps,cost*(8-5*level if not economy else 10)) if automatic else 1/fps
                with self._lock:
                    if self._stop.is_set():
                        break
                    if self.motor_enabled and gray is not None:
                        display=dict(number=monitor,left=rect[0],top=rect[1],width=rect[2]-rect[0],height=rect[3]-rect[1])
                        grid=small.convert('L').resize((32,18),Image.Resampling.BOX)
                        self.motor_image=(tick,gray)
                        self.motor_sample=(start,display,tick,grid.tobytes())
                    else:self.motor_image=self.motor_sample=None
                    self._state = {'status': 'SAMPLING', 'frames': frames,
                                   'activation':level,'mode':self.mode if automatic else 'manual',
                                   'changed_fraction':fraction,'changed_samples': changed, 'requested_fps': fps,
                                   'sample_fps': frames/max(elapsed, 1e-9),
                                   'automatic': automatic, 'target_fps': 1/interval,
                                   'last_sample_ms': cost*1000,
                                   'changed_grid_bbox': box, 'grid_size': (160, 90),
                                   'observed_at': sampled_at,'monitor':monitor,'rect':rect,
                                   'last_change_at':last_change_at,'last_change_bbox':last_change_bbox,
                                   'scene':scene,'analysis_status':analysis_status}
                    if focal is not None and focal_request==self._focus_request:
                        self._state['focal']=dict(focal)
                    # Reuse the actual already-acquired frame interval, not
                    # analysis/inference time. Bounded metadata only. Keep
                    # focal ROI evidence separate from peripheral sampling.
                    if last_temporal is None or sampled_at-last_temporal>=.5:
                        last_temporal=sampled_at
                        try:
                            temporal=getattr(getattr(self.engine,'wave_monitor',None),'temporal',None)
                            if temporal is not None:
                                accepted=temporal.publish('visual_peripheral',
                                    'BASELINE' if baseline else 'CHANGED' if box is not None else 'STABLE',
                                    tick,sampled_at,metrics={'activation':level,'changed_fraction':fraction,
                                        'target_fps':1/interval} if automatic else None)
                                monitor_bus=self.engine.wave_monitor
                                if accepted and callable(getattr(monitor_bus,'observe_visual',None)):
                                    geometry=None
                                    if automatic and scene and scene['observed_at']>=last_change_at:
                                        geometry=accumulator.vector
                                    vector=peripheral_vector(small,self.engine.dim,geometry)
                                    self._state['visual_wave_accepted']=monitor_bus.observe_visual(vector,sampled_at)
                        except Exception:
                            self._state['visual_wave_accepted']=False
                self._stop.wait(max(0, min(deadline, tick+interval)-monotonic()))
        except Exception:
            status = 'CAPTURE_UNAVAILABLE'
        finally:
            previous = None
            with self._lock:
                self.motor_image=self.motor_sample=None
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
