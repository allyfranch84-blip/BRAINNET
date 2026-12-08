"""Exact equivalence to the previous Python histogram loop."""
import math
import random

import pytest
from PIL import Image
import visual_object_appearance as appearance


def reference_descriptor(frame, box, *, spatial=False):
    w, h = frame.size
    x, y, X, Y = box
    roi = (math.floor(x*w), math.floor(y*h), math.ceil(X*w), math.ceil(Y*h))
    if min(roi[2]-roi[0], roi[3]-roi[1]) < 8:
        return None
    reduced = frame.crop(roi).convert('RGB').resize((32, 32), Image.Resampling.BOX)
    counts = [0]*(256 if spatial else 64)
    pixels = reduced.tobytes()
    for k,(r,g,b) in enumerate(zip(pixels[::3],pixels[1::3],pixels[2::3])):
        cell = ((k//32)//16)*2 + (k%32)//16 if spatial else 0
        counts[cell*64+(r//64)*16+(g//64)*4+b//64] += 1
    return counts


@pytest.mark.parametrize('mode', ['RGB', 'RGBA', 'L', 'P', 'CMYK'])
@pytest.mark.parametrize('spatial', [False, True])
def test_exact_bins(mode, spatial):
    rng = random.Random(20261208)
    for w,h in [(8,8),(31,35),(128,96),(255,127)]:
        frame = Image.frombytes('RGB',(w,h),rng.randbytes(w*h*3)).convert(mode)
        for box in [(0,0,1,1),(.125,.125,.875,.875),(.05,.1,.75,.9),(.0,.0,.01,.01)]:
            assert appearance._descriptor(frame,box,spatial=spatial) == reference_descriptor(frame,box,spatial=spatial)


@pytest.mark.parametrize('spatial', [False, True])
def test_all_quantization_boundaries(spatial):
    levels = [0,63,64,127,128,191,192,255]
    data = bytes(v for r in levels for g in levels for b in levels for v in (r,g,b))*2
    frame = Image.frombytes('RGB',(32,32),data)
    assert appearance._descriptor(frame,(0,0,1,1),spatial=spatial) == reference_descriptor(frame,(0,0,1,1),spatial=spatial)


def receipt(rows):
    return {'schema':'brainnet.object_candidates.v1','model':'YOLOX-Nano-COCO-416-raw',
            'status':'CANDIDATES' if rows else 'EMPTY_SAMPLE','model_calls':1,
            'preprocessing_profile':'bgr_raw_v1','candidates':rows,
            'semantic_verified':False,'action_authorized':False}


@pytest.mark.parametrize('spatial', [False, True])
def test_complete_receipts(monkeypatch, spatial):
    rng = random.Random(20261208)
    optimized = appearance._descriptor
    for n in (0,1,4,12):
        for _ in range(8):
            frame = Image.frombytes('RGB',(128,128),rng.randbytes(128*128*3))
            rows = [{'class_id':rng.choice([0,39,41,45,56]),
                     'box':(x/128,y/128,(x+32)/128,(y+32)/128)}
                    for x,y in [(rng.randrange(97),rng.randrange(97)) for _ in range(n)]]
            other = list(reversed(rows))
            kwargs = dict(previous_scope='s',current_scope='s',previous_at=1.,
                          current_at=1.25,authorized=True,spatial=spatial)
            monkeypatch.setattr(appearance,'_descriptor',optimized)
            actual = appearance.compare_appearance(receipt(rows),receipt(other),frame,frame,**kwargs)
            monkeypatch.setattr(appearance,'_descriptor',reference_descriptor)
            expected = appearance.compare_appearance(receipt(rows),receipt(other),frame,frame,**kwargs)
            assert actual == expected
