import pytest
from PIL import Image
from visual_object_appearance import compare_appearance, _descriptor

LEFT = (32,64,64,96)
RIGHT = (72,64,104,96)
RED = (220,32,32)
BLUE = (32,32,220)


def sample(*items):
    frame = Image.new('RGB',(256,256))
    rows = []
    for box, pattern in items:
        x,y,X,Y = box
        frame.paste(RED,box)
        if pattern == 'vertical':
            frame.paste(BLUE,(x,y,(x+X)//2,Y))
        elif pattern == 'horizontal':
            frame.paste(BLUE,(x,y,X,(y+Y)//2))
        rows.append({'class_id':41,'box':[v/256 for v in box]})
    receipt = {'schema':'brainnet.object_candidates.v1',
               'model':'YOLOX-Nano-COCO-416-raw','model_calls':1,
               'status':'CANDIDATES' if rows else 'EMPTY_SAMPLE',
               'preprocessing_profile':'bgr_raw_v1','candidates':rows,
               'semantic_verified':False,'action_authorized':False}
    return receipt,frame


def compare(a,b,**overrides):
    kwargs = dict(previous_scope='fixture',current_scope='fixture',
                  previous_at=1.,current_at=1.25,authorized=True,spatial=True)
    kwargs.update(overrides)
    return compare_appearance(a[0],b[0],a[1],b[1],**kwargs)


def pairs(r):
    return [(x['previous_index'],x['current_index']) for x in r['associations']]


def test_grid_preserves_total_and_global_counts():
    a = sample((LEFT,'vertical'))
    box = a[0]['candidates'][0]['box']
    g = _descriptor(a[1],box)
    s = _descriptor(a[1],box,spatial=True)
    assert len(g)==64 and len(s)==256 and sum(s)==sum(g)==1024
    assert [sum(s[i::64]) for i in range(64)]==g


def test_pattern_swap():
    a = sample((LEFT,'vertical'),(RIGHT,'horizontal'))
    b = sample((LEFT,'horizontal'),(RIGHT,'vertical'))
    assert pairs(compare(a,b,spatial=False))==[]
    r = compare(a,b)
    assert pairs(r)==[(0,1),(1,0)]
    assert r['appearance_method']=='rgb64_grid2x2_intersection_v1'
    assert not r['identity_verified'] and not r['action_authorized']
    assert not r['descriptor_persisted']


def test_ambiguous_same_pattern():
    a = sample((LEFT,'vertical'),(RIGHT,'vertical'))
    assert pairs(compare(a,a))==[]


def test_rotation_changes_descriptor_and_can_lose_link():
    a,b = sample((LEFT,'vertical')),sample((LEFT,'horizontal'))
    assert pairs(compare(a,b,spatial=False))==[(0,0)]
    assert pairs(compare(a,b))==[]


def test_same_appearance_does_not_prove_identity():
    a = sample((LEFT,'vertical'))
    r = compare(a,a)
    assert pairs(r)==[(0,0)] and not r['identity_verified']


@pytest.mark.parametrize('overrides,status',[
    ({'authorized':False},'AUTHORIZATION_REQUIRED'),
    ({'spatial':'true'},'INVALID_APPEARANCE_MODE'),
    ({'current_scope':'other'},'SCOPE_MISMATCH'),
    ({'current_at':4.},'INVALID_INTERVAL'),
])
def test_gate(overrides,status):
    a = sample((LEFT,'vertical'))
    assert compare(a,a,**overrides)['status']==status
