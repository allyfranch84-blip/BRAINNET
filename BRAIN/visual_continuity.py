"""Opt-in continuous peripheral vision; no model, disk, or actuator."""
from threading import Event, Lock, Thread
from time import monotonic
from PIL import Image, ImageChops


class ContinuousVision:
    def __init__(self):
        self._lock = Lock()
        self._stop = Event()
        self._thread = None
        self._state = {'status': 'IDLE'}

    def snapshot(self):
        with self._lock:
            return {**self._state, 'action_authorized': False,
                    'semantic_verified': False, 'llm_calls': 0}

    def stop(self):
        with self._lock:
            self._stop.set()
            self._state = {'status': 'STOPPED'}
        return self.snapshot()

    def start(self, *, rect, capture, valid, seconds, fps, authorized=False):
        if authorized is not True:
            raise PermissionError('EXPLICIT_CAPTURE_AUTHORIZATION_REQUIRED')
        if (type(seconds) is not int or not 1 <= seconds <= 60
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
            self._state = {'status': 'STARTING', 'frames': 0, 'requested_fps': fps}
            self._thread = Thread(target=self._run, args=(rect, capture, valid, seconds, fps), daemon=True)
            self._thread.start()
        return self.snapshot()

    def _run(self, rect, capture, valid, seconds, fps):
        start = monotonic()
        deadline = start + seconds
        previous = None
        frames = changed = 0
        status = 'COMPLETED'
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
                del frame
                box = None
                if previous is not None:
                    # Exact difference in reduced RGB space, not proof of full-frame stability.
                    box = ImageChops.difference(previous, small).getbbox()
                    changed += int(box is not None)
                previous = small
                frames += 1
                elapsed = monotonic()-start
                with self._lock:
                    if self._stop.is_set():
                        break
                    self._state = {'status': 'SAMPLING', 'frames': frames,
                                   'changed_samples': changed, 'requested_fps': fps,
                                   'sample_fps': frames/max(elapsed, 1e-9),
                                   'last_sample_ms': (monotonic()-tick)*1000,
                                   'changed_grid_bbox': box, 'grid_size': (160, 90),
                                   'observed_at': monotonic()}
                self._stop.wait(max(0, min(deadline, tick+1/fps)-monotonic()))
        except Exception:
            status = 'CAPTURE_UNAVAILABLE'
        finally:
            previous = None
            with self._lock:
                if not self._stop.is_set():
                    self._state = {'status': status, 'frames': frames, 'changed_samples': changed,
                                   'requested_fps': fps, 'sample_fps': frames/max(monotonic()-start, 1e-9)}
