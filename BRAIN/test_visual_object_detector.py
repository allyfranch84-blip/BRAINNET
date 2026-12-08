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
