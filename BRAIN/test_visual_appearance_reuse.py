"""Call-local descriptor reuse: same decisions, no stale cross-frame cache."""
import random
import pytest
from PIL import Image
import visual_object_appearance as appearance
from test_visual_appearance_equivalence import receipt

BOX = (.125, .125, .375, .375)
OTHER = (.5, .5, .75, .75)


def rows(*boxes):
    return [{'class_id':41,'box':box} for box in boxes]


def compare(a,b,f,g,**kw):
    args = dict(previous_scope='s',current_scope='s',previous_at=1.,
                current_at=1.25,authorized=True)
    args.update(kw)
    return appearance.compare_appearance(receipt(a),receipt(b),f,g,**args)


@pytest.mark.parametrize('spatial',[False,True])
def test_duplicate_regions_reuse_once_per_frame(monkeypatch,spatial):
    f = Image.new('RGB',(128,128),'red')
    g = Image.new('RGB',(128,128),'blue')
    calls = []
    original = appearance._descriptor
    def counted(frame,box,**kw):
        calls.append((id(frame),tuple(box)))
        return original(frame,box,**kw)
    monkeypatch.setattr(appearance,'_descriptor',counted)
    r = compare(rows(BOX,BOX,OTHER),rows(BOX,BOX,OTHER),f,g,spatial=spatial)
    assert calls == [(id(f),BOX),(id(f),OTHER),(id(g),BOX),(id(g),OTHER)]
    assert r['appearance_previous_eligible']==r['appearance_current_eligible']==3
    assert r['associations']==[] and not r['descriptor_persisted']


def test_changed_pixels_between_calls_not_reused():
    f = Image.new('RGB',(128,128),'red')
    g = f.copy()
    assert len(compare(rows(BOX),rows(BOX),f,g)['associations'])==1
    g.paste('blue',(0,0,128,128))
    assert compare(rows(BOX),rows(BOX),f,g)['associations']==[]


def test_no_reuse_across_frames_even_if_same_object(monkeypatch):
    f = Image.new('RGB',(128,128),'red')
    original = appearance._descriptor
    calls = []
    def counted(frame,box,**kw):
        calls.append(tuple(box))
        return original(frame,box,**kw)
    monkeypatch.setattr(appearance,'_descriptor',counted)
    compare(rows(BOX,BOX),rows(BOX,BOX),f,f)
    assert calls==[BOX,BOX]
    compare(rows(BOX,BOX),rows(BOX,BOX),f,f,authorized=False)
    assert calls==[BOX,BOX]


def test_ineligible_class_not_processed(monkeypatch):
    f = Image.new('RGB',(128,128),'red')
    def unexpected(*a,**kw):
        raise AssertionError('unexpected descriptor')
    monkeypatch.setattr(appearance,'_descriptor',unexpected)
    x=[{'class_id':0,'box':BOX}]
    assert compare(x,x,f,f)['appearance_previous_eligible']==0
