import pytest
from PIL import Image
from visual_object_appearance import compare_appearance
from visual_temporal import associate_object_samples


def sample(*items):
    frame=Image.new('RGB',(200,200))
    rows=[]
    for cls,box,color in items:
        frame.paste(color,tuple(round(v*200) for v in box))
        rows.append({'class_id':cls,'box':box})
    receipt={'schema':'brainnet.object_candidates.v1','model':'YOLOX-Nano-COCO-416-raw',
             'status':'CANDIDATES' if rows else 'EMPTY_SAMPLE','model_calls':1,
             'preprocessing_profile':'bgr_raw_v1','candidates':rows,
             'semantic_verified':False,'action_authorized':False}
    return receipt,frame


LEFT=(.1,.2,.2,.4)
RIGHT=(.25,.2,.35,.4)
RED=(255,0,0)
BLUE=(0,0,255)


def compare(a,b,**kwargs):
    args=dict(previous_scope='s',current_scope='s',previous_at=1.,current_at=1.25,authorized=True)
    args.update(kwargs)
    return compare_appearance(a[0],b[0],a[1],b[1],**args)


def pairs(r):
    return [(x['previous_index'],x['current_index']) for x in r['associations']]


def test_distinct_colors_recover_swap_where_iou_fails():
    a=sample((41,LEFT,RED),(41,RIGHT,BLUE))
    b=sample((41,LEFT,BLUE),(41,RIGHT,RED))
    baseline=associate_object_samples(a[0],b[0],previous_scope='s',current_scope='s',previous_at=1.,current_at=1.25)
    assert pairs(baseline)==[(0,0),(1,1)]
    r=compare(a,b)
    assert pairs(r)==[(0,1),(1,0)]
    assert not r['identity_verified'] and not r['action_authorized'] and not r['descriptor_persisted']


def test_identical_colors_are_ambiguous():
    a=sample((41,LEFT,RED),(41,RIGHT,RED))
    r=compare(a,a)
    assert pairs(r)==[] and r['ambiguous_previous']==[0,1]


def test_color_change_and_large_displacement_abstain():
    a=sample((41,LEFT,RED))
    assert pairs(compare(a,sample((41,LEFT,BLUE))))==[]
    assert pairs(compare(a,sample((41,(.7,.2,.8,.4),RED))))==[]


def test_ineligible_classes_not_compared():
    a=sample((0,LEFT,RED),(2,RIGHT,BLUE))
    r=compare(a,a)
    assert pairs(r)==[] and r['appearance_previous_eligible']==0


def test_tiny_box_and_empty_samples():
    a=sample((41,(.1,.2,.11,.21),RED))
    assert pairs(compare(a,a))==[]
    assert compare(sample(),sample())['status']=='COMPARED'


@pytest.mark.parametrize('kwargs,status',[
    ({'authorized':False},'AUTHORIZATION_REQUIRED'),
    ({'current_scope':'other'},'SCOPE_MISMATCH'),
    ({'current_at':4.},'INVALID_INTERVAL'),
])
def test_authority_scope_interval(kwargs,status):
    a=sample((41,LEFT,RED))
    assert compare(a,a,**kwargs)['status']==status


def test_frame_size_and_cancel():
    a=sample((41,LEFT,RED))
    assert compare(a,(a[0],Image.new('RGB',(201,200))))['status']=='FRAME_MISMATCH'
    assert compare(a,(dict(a[0],status='CANCELLED'),a[1]))['status']=='SAMPLE_UNAVAILABLE'
