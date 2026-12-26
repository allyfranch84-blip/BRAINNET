"""Optional CPU YOLOX-Nano COCO raw-head inference on an existing frame.
No capture, network, model download, persistence or action authority.
"""
import hashlib
import os
from pathlib import Path
import threading
import time

SIZE = 416
PREPROCESS_PROFILES = ('bgr_raw_v1', 'rgb_imagenet_v1')
LABELS = tuple('person,bicycle,car,motorcycle,airplane,bus,train,truck,boat,traffic light,fire hydrant,stop sign,parking meter,bench,bird,cat,dog,horse,sheep,cow,elephant,bear,zebra,giraffe,backpack,umbrella,handbag,tie,suitcase,frisbee,skis,snowboard,sports ball,kite,baseball bat,baseball glove,skateboard,surfboard,tennis racket,bottle,wine glass,cup,fork,knife,spoon,bowl,banana,apple,sandwich,orange,broccoli,carrot,hot dog,pizza,donut,cake,chair,couch,potted plant,bed,dining table,toilet,tv,laptop,mouse,remote,keyboard,cell phone,microwave,oven,toaster,sink,refrigerator,book,clock,vase,scissors,teddy bear,hair drier,toothbrush'.split(','))
_LOCK = threading.Lock()
_CACHE = None


def _receipt(status, **kwargs):
    return {'schema': 'brainnet.object_candidates.v1', 'status': status,
            'model': 'YOLOX-Nano-COCO-416-raw', 'candidates': [],
            'model_calls': 0, 'semantic_verified': False,
            'action_authorized': False, **kwargs}


def prepare(frame, *, profile='bgr_raw_v1'):
    """Explicit input contract; caller must verify it against the model revision."""
    if profile not in PREPROCESS_PROFILES:
        raise ValueError('INVALID_PREPROCESS_PROFILE')
    import cv2
    import numpy as np
    from PIL import Image
    if not isinstance(frame, Image.Image) or not 0 < frame.width * frame.height <= 8_400_000:
        raise ValueError('INVALID_FRAME')
    w, h = frame.size
    scale = min(SIZE / w, SIZE / h)
    rw, rh = max(1, int(w * scale)), max(1, int(h * scale))
    bgr = cv2.cvtColor(np.asarray(frame.convert('RGB')), cv2.COLOR_RGB2BGR)
    canvas = np.full((SIZE, SIZE, 3), 114, dtype=np.uint8)
    canvas[:rh, :rw] = cv2.resize(bgr, (rw, rh), interpolation=cv2.INTER_LINEAR)
    if profile == 'rgb_imagenet_v1':
        # Reference preprocessing in YOLOX tag 0.1.1rc0.
        rgb = canvas[:, :, ::-1].astype(np.float32) / 255.0
        rgb -= np.array([.485, .456, .406], dtype=np.float32)
        rgb /= np.array([.229, .224, .225], dtype=np.float32)
        canvas = rgb
    return np.ascontiguousarray(canvas.transpose(2, 0, 1)[None], dtype=np.float32), (rw, rh)


def decode(raw, extent):
    import numpy as np
    a = np.asarray(raw)
    rw, rh = extent
    if a.shape != (1, 3549, 85) or not np.isfinite(a).all():
        raise ValueError('INVALID_RAW_HEAD')
    if not (1 <= rw <= SIZE and 1 <= rh <= SIZE):
        raise ValueError('INVALID_EXTENT')
    a = a[0]
    if (a[:, 4:] < 0).any() or (a[:, 4:] > 1).any():
        raise ValueError('INVALID_SCORES')
    classes = a[:, 5:].argmax(axis=1)
    scores = a[:, 4] * a[np.arange(len(a)), classes + 5]
    grid, strides = [], []
    for stride in (8, 16, 32):
        yy, xx = np.mgrid[:SIZE//stride, :SIZE//stride]
        grid.extend(zip(xx.ravel(), yy.ravel()))
        strides.extend([stride] * xx.size)
    rows = []
    for i in np.argsort(-scores, kind='stable')[:128]:
        score = float(scores[i])
        if score < .35:
            break
        x, y, lw, lh = map(float, a[i, :4])
        if not (-12 <= lw <= 8 and -12 <= lh <= 8):
            continue
        stride = strides[i]
        cx, cy = (x + grid[i][0])*stride, (y + grid[i][1])*stride
        if not (0 <= cx < rw and 0 <= cy < rh):
            continue
        bw, bh = np.exp(lw)*stride, np.exp(lh)*stride
        box = (max(0., cx-bw/2)/rw, max(0., cy-bh/2)/rh,
               min(rw, cx+bw/2)/rw, min(rh, cy+bh/2)/rh)
        if box[2] <= box[0] or box[3] <= box[1]:
            continue
        # A box must remain non-degenerate at the published precision.
        rounded = tuple(round(float(v), 4) for v in box)
        if rounded[2] <= rounded[0] or rounded[3] <= rounded[1]:
            continue
        cls = int(classes[i])
        def overlaps(other):
            p = other[0]
            inter = max(0, min(box[2], p[2])-max(box[0], p[0]))*max(0, min(box[3], p[3])-max(box[1], p[1]))
            union = (box[2]-box[0])*(box[3]-box[1])+(p[2]-p[0])*(p[3]-p[1])-inter
            return other[1] == cls and inter/union > .45
        if any(overlaps(r) for r in rows):
            continue
        rows.append((box, cls, score))
        if len(rows) == 12:
            break
    return [{'box': [round(float(v), 4) for v in box], 'class_id': cls,
             'label': LABELS[cls], 'score': round(score, 4)} for box, cls, score in rows]


def _load(path, digest):
    import cv2
    import numpy as np
    if not Path(path).is_absolute() or not path.lower().endswith('.onnx'):
        raise ValueError('INVALID_MODEL_PATH')
    if len(digest) != 64 or any(c not in '0123456789abcdef' for c in digest):
        raise ValueError('MODEL_HASH_REQUIRED')
    with open(path, 'rb') as f:
        data = f.read(16*1024*1024+1)
    if not data or len(data) > 16*1024*1024 or hashlib.sha256(data).hexdigest() != digest:
        raise ValueError('MODEL_HASH_OR_SIZE_MISMATCH')
    net = cv2.dnn.readNetFromONNX(np.frombuffer(data, dtype=np.uint8))
    net.setPreferableBackend(cv2.dnn.DNN_BACKEND_OPENCV)
    net.setPreferableTarget(cv2.dnn.DNN_TARGET_CPU)
    return net


def detect_configured(frame, *, active=lambda: True, profile=None):
    """Trusted path/hash opt-in. Alternate profile requires an explicit caller.

    Profile selection is explicit via caller or BRAINNET_VISUAL_YOLOX_PROFILE.
    The legacy raw-BGR default remains unchanged without configuration.
    """
    global _CACHE
    if profile is None:
        profile=os.getenv('BRAINNET_VISUAL_YOLOX_PROFILE','bgr_raw_v1')
    path = os.getenv('BRAINNET_VISUAL_YOLOX_ONNX', '')
    digest = os.getenv('BRAINNET_VISUAL_YOLOX_SHA256', '').lower()
    if not path:
        return _receipt('DISABLED')
    if profile not in PREPROCESS_PROFILES:
        return _receipt('UNAVAILABLE', reason='INVALID_PREPROCESS_PROFILE')
    if not active():
        return _receipt('CANCELLED')
    if not _LOCK.acquire(blocking=False):
        return _receipt('BUSY')
    started, calls = time.perf_counter(), 0
    try:
        key = (path, digest)
        if _CACHE is None or _CACHE[0] != key:
            _CACHE = None
            _CACHE = (key, _load(path, digest))
        blob, extent = prepare(frame, profile=profile)
        if not active():
            return _receipt('CANCELLED')
        net = _CACHE[1]
        net.setInput(blob)
        calls = 1
        candidates = decode(net.forward(), extent)
        if not active():
            return _receipt('CANCELLED', model_calls=calls)
        return _receipt('CANDIDATES' if candidates else 'EMPTY_SAMPLE', candidates=candidates,
                        model_calls=calls, preprocessing_profile=profile,
                        processing_ms=round((time.perf_counter()-started)*1000, 2))
    except Exception as exc:
        return _receipt('UNAVAILABLE', model_calls=calls, reason=type(exc).__name__)
    finally:
        _LOCK.release()
