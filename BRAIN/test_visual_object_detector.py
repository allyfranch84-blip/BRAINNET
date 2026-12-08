import math
import numpy as np
from PIL import Image
import pytest
import visual_object_detector as d


def raw():
    return np.zeros((1, 3549, 85), dtype=np.float32)


def candidate(a, row, cls=0, score=.9):
    a[0,row,:4] = [0, 0, np.log(4), np.log(4)]
    a[0,row,4] = score
    a[0,row,5+cls] = .9


def test_prepare_bgr_and_padding():
    b, size = d.prepare(Image.new('RGB', (200,100), (12,34,56)))
    assert b.shape == (1,3,416,416) and size == (416,208)
    assert b[0,:,0,0].tolist() == [56,34,12]
    assert b[0,:,300,10].tolist() == [114,114,114]


def test_decode_class_and_normalized_box():
    a = raw()
    candidate(a, 52*10+10, 2)
    out = d.decode(a,(416,208))
    assert len(out)==1 and out[0]['label']=='car'
    assert out[0]['box']==[.1538,.3077,.2308,.4615]
    assert out[0]['score']==.81


def test_padding_candidate_rejected_and_empty_not_absence():
    a=raw();candidate(a,52*40+10)
    assert d.decode(a,(416,208))==[]


def test_invalid_output_fails_closed():
    with pytest.raises(ValueError): d.decode(np.zeros((1,3549,84)),(416,416))
    a=raw();a[0,1,4]=np.nan
    with pytest.raises(ValueError): d.decode(a,(416,416))
    a=raw();a[0,1,4]=2
    with pytest.raises(ValueError): d.decode(a,(416,416))


def test_nms_classwise():
    a=raw();candidate(a,52*10+10);candidate(a,52*10+11,score=.8);candidate(a,52*10+12,2)
    a[0,52*10+11,0]=-1; a[0,52*10+12,0]=-2
    out=d.decode(a,(416,416))
    assert [r['label'] for r in out]==['person','car']


def test_disabled_and_missing_hash_do_not_run(monkeypatch,tmp_path):
    monkeypatch.delenv('BRAINNET_VISUAL_YOLOX_ONNX',raising=False)
    assert d.detect_configured(None)['status']=='DISABLED'
    monkeypatch.setenv('BRAINNET_VISUAL_YOLOX_ONNX',str(tmp_path/'m.onnx'))
    monkeypatch.delenv('BRAINNET_VISUAL_YOLOX_SHA256',raising=False)
    r=d.detect_configured(None)
    assert r['status']=='UNAVAILABLE' and r['model_calls']==0


def test_forward_fixture_and_cancel(monkeypatch):
    class Net:
        def setInput(self,b): assert b.shape==(1,3,416,416)
        def forward(self):
            a=raw();candidate(a,52*10+10,2);return a
    monkeypatch.setattr(d,'_CACHE',None)
    monkeypatch.setattr(d,'_load',lambda *a: Net())
    monkeypatch.setenv('BRAINNET_VISUAL_YOLOX_ONNX','fixture')
    monkeypatch.setenv('BRAINNET_VISUAL_YOLOX_SHA256','a'*64)
    r=d.detect_configured(Image.new('RGB',(416,416)))
    assert r['status']=='CANDIDATES' and r['model_calls']==1 and not r['action_authorized'] and not r['semantic_verified']
    checks=iter([True,True,False]); r=d.detect_configured(Image.new('RGB',(416,416)),active=lambda:next(checks))
    assert r['status']=='CANCELLED' and not r['candidates'] and r['model_calls']==1


@pytest.mark.parametrize('draw', [False, True])
def test_kernel_monitor_consumer(monkeypatch, draw):
    import ast
    import os
    import time
    from pathlib import Path
    from threading import Event
    from types import SimpleNamespace as NS
    from unittest.mock import Mock
    import adaptive_resource_controller
    import perceptual_present
    tree = ast.parse(Path(__file__).with_name('BRAINNET.py').read_text(encoding='utf-8-sig'))
    cls = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == 'BrainnetBridge')
    fn = next(n for n in cls.body if isinstance(n, ast.FunctionDef) and n.name == '_read_visible_content')
    ns = {'os': os, 'time': time}
    exec(compile(ast.Module(body=[fn], type_ignores=[]), 'kernel_readout', 'exec'), ns)
    rect = (0, 0, 200, 100)
    snap = {'channels': {'spatial': {'status': 'OBSERVED', 'value': {'monitors': [{'device': 'DISPLAY1', 'rect': rect}]}}}}
    monkeypatch.setattr(perceptual_present, 'describe_monitor', lambda *a: {'reply': 'inventário de teste'})
    v = NS(capture_screen_region=Mock(return_value=Image.new('RGB', (200, 100))),
           extrair_texto_e_coordenadas=Mock(return_value=[]))
    b = NS(_kernel=NS(perceptual_present=NS(snapshot=lambda: snap), vision=v, get_foveal_attention=Mock()))
    receipt = d._receipt('CANDIDATES', model_calls=1,
                         candidates=[{'label': 'car', 'class_id': 2, 'box': [.1, .1, .5, .5], 'score': .8}])
    def detector(frame, *, active):
        assert frame is v.capture_screen_region.return_value and active()
        return receipt
    detect = Mock(side_effect=detector)
    monkeypatch.setattr(d, 'detect_configured', detect)
    monkeypatch.setenv('BRAINNET_VISUAL_YOLOX_ONNX', 'fixture')
    budget = NS(cancellation_event=Event(), deadline_monotonic=time.monotonic()+30, check_active=Mock())
    token = adaptive_resource_controller.current_task_budget.set(budget)
    try:
        out = ns[fn.name](b, number=1, include_visual_map=draw)
    finally:
        adaptive_resource_controller.current_task_budget.reset(token)
    v.capture_screen_region.assert_called_once_with(rect)
    assert not out['dispatched']
    if draw:
        detect.assert_not_called()
        assert out['status'] == 'FRAME_OBSERVED' and out['visual_features']['model_calls'] == 0
    else:
        detect.assert_called_once()
        assert out['status'] == 'EMPTY_SAMPLE'
        assert out['visual_features']['object_detector'] == receipt
        assert out['visual_features']['model_calls'] == 1
        assert 'Candidatos COCO: car' in out['reply']


@pytest.mark.parametrize('size', [(200,100),(100,200),(416,416)])
def test_explicit_legacy_rgb_profile(size):
    image = Image.new('RGB', size, (12,34,56))
    raw, extent = d.prepare(image)
    legacy, legacy_extent = d.prepare(image, profile='rgb_imagenet_v1')
    assert extent == legacy_extent
    assert legacy.shape == (1,3,416,416) and legacy.dtype == np.float32
    assert legacy.flags.c_contiguous
    # Independent reference arithmetic in float64, cast only at the end.
    expected = ((np.array([12,34,56], dtype=np.float64)/255 - [.485,.456,.406])/[.229,.224,.225]).astype(np.float32)
    padding = ((114/255 - np.array([.485,.456,.406]))/[.229,.224,.225]).astype(np.float32)
    np.testing.assert_allclose(legacy[0,:,0,0], expected, atol=5e-7, rtol=0)
    assert raw[0,:,0,0].tolist() == [56,34,12]
    if size[0] != size[1]:
        np.testing.assert_allclose(legacy[0,:,-1,-1], padding, atol=5e-7, rtol=0)
        assert raw[0,:,-1,-1].tolist() == [114,114,114]


def test_invalid_profile_does_not_load_or_forward(monkeypatch):
    monkeypatch.setenv('BRAINNET_VISUAL_YOLOX_ONNX','fixture')
    def fail(*args):
        pytest.fail('invalid profile reached model loader')
    monkeypatch.setattr(d,'_load',fail)
    monkeypatch.setattr(d,'_CACHE',None)
    with pytest.raises(ValueError,match='INVALID_PREPROCESS_PROFILE'):
        d.prepare(Image.new('RGB',(2,2)),profile='unknown')
    result = d.detect_configured(None,profile='unknown')
    assert result['status']=='UNAVAILABLE' and result['reason']=='INVALID_PREPROCESS_PROFILE'
    assert result['model_calls']==0 and not result['action_authorized']


def test_explicit_profile_reaches_forward_and_receipt(monkeypatch):
    class Net:
        def setInput(self,blob):
            expected = (np.array([12,34,56])/255 - [.485,.456,.406])/[.229,.224,.225]
            np.testing.assert_allclose(blob[0,:,0,0],expected,atol=5e-7,rtol=0)
        def forward(self):
            return np.zeros((1,3549,85),dtype=np.float32)
    monkeypatch.setattr(d,'_CACHE',None)
    monkeypatch.setattr(d,'_load',lambda *a:Net())
    monkeypatch.setenv('BRAINNET_VISUAL_YOLOX_ONNX','fixture')
    monkeypatch.setenv('BRAINNET_VISUAL_YOLOX_SHA256','a'*64)
    r=d.detect_configured(Image.new('RGB',(416,416),(12,34,56)),profile='rgb_imagenet_v1')
    assert r['status']=='EMPTY_SAMPLE' and r['model_calls']==1
    assert r['preprocessing_profile']=='rgb_imagenet_v1'
    assert not r['semantic_verified'] and not r['action_authorized']


def _raw():
    return np.zeros((1,3549,85),dtype=np.float32)


def _put(a, row, *, x=0, y=0, w=2, h=2, cls=2, score=.9):
    a[0,row,:4] = [x,y,math.log(w),math.log(h)]
    a[0,row,4] = score
    a[0,row,5+cls] = .95


@pytest.mark.parametrize('row,extent,expected', [
    (52*10+10,(416,208),[.1731,.3462,.2115,.4231]),
    (2704+26*5+5,(208,416),[.3077,.1538,.4615,.2308]),
    (3380+13*2+2,(416,416),[.0769,.0769,.2308,.2308]),
])
def test_decode_three_scales_and_extents(row,extent,expected):
    a=_raw(); _put(a,row)
    out=d.decode(a,extent)
    assert len(out)==1 and out[0]['class_id']==2
    assert out[0]['box']==expected


def test_rounded_zero_area_is_not_a_candidate():
    a=_raw(); _put(a,530,w=math.exp(-12),h=math.exp(-12))
    assert d.decode(a,(416,416))==[]


def test_degenerate_high_scores_do_not_consume_twelve_candidate_slots():
    a=_raw()
    for i in range(12):
        _put(a,530+i,w=math.exp(-12),h=math.exp(-12),score=.99)
    for i in range(13):
        _put(a,1040+i*3,w=1,h=1,score=.8)
    out=d.decode(a,(416,416))
    assert len(out)==12
    assert all(r['box'][0]<r['box'][2] and r['box'][1]<r['box'][3] for r in out)
    assert all(r['score']==.76 for r in out)


def test_clipped_box_positive_area():
    a=_raw(); _put(a,0,x=.25,y=.25,w=4,h=4)
    assert d.decode(a,(416,208))[0]['box']==[0.,0.,.0433,.0865]
