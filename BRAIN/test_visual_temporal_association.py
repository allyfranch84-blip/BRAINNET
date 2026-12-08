import pytest
from visual_temporal import associate_object_samples


def row(cls=2, box=(.1,.1,.5,.5)):
    return {'class_id':cls,'box':list(box)}


def receipt(*rows):
    return {'schema':'brainnet.object_candidates.v1','model':'YOLOX-Nano-COCO-416-raw',
            'status':'CANDIDATES' if rows else 'EMPTY_SAMPLE','model_calls':1,
            'preprocessing_profile':'bgr_raw_v1','candidates':list(rows),
            'semantic_verified':False,'action_authorized':False}


def compare(a,b,**kwargs):
    args=dict(previous_scope='test-scope',current_scope='test-scope',previous_at=1.,current_at=1.25)
    args.update(kwargs)
    return associate_object_samples(a,b,**args)


def test_mutual_unique_overlap_is_hypothesis():
    r=compare(receipt(row()),receipt(row(box=(.12,.1,.52,.5))))
    assert r['status']=='COMPARED' and len(r['associations'])==1
    assert r['associations'][0]['iou'] > .8
    assert not r['identity_verified'] and not r['action_authorized']
    assert r['previous_unassociated']==r['current_unassociated']==[]


def test_one_to_many_and_many_to_one_are_ambiguous():
    for a,b in [(receipt(row()),receipt(row(),row())),(receipt(row(),row()),receipt(row()))]:
        r=compare(a,b)
        assert r['associations']==[]
        assert r['ambiguous_previous'] and r['ambiguous_current']


def test_wrong_class_and_disjoint_do_not_associate():
    r=compare(receipt(row()),receipt(row(cls=1),row(box=(.6,.6,.9,.9))))
    assert r['associations']==[] and r['previous_unassociated']==[0]
    assert r['current_unassociated']==[0,1] and not r['ambiguous_current']


def test_completed_empty_is_not_failed_sample():
    r=compare(receipt(row()),receipt())
    assert r['status']=='COMPARED' and r['previous_unassociated']==[0]
    assert compare(receipt(row()),dict(receipt(),status='CANCELLED'))['status']=='SAMPLE_UNAVAILABLE'


@pytest.mark.parametrize('kwargs,status',[
    ({'current_scope':'another'},'SCOPE_MISMATCH'),
    ({'current_at':1.},'INVALID_INTERVAL'),
    ({'current_at':4.},'INVALID_INTERVAL'),
    ({'current_at':float('nan')},'INVALID_INTERVAL'),
])
def test_scope_and_interval(kwargs,status):
    r=compare(receipt(row()),receipt(row()),**kwargs)
    assert r['status']==status and r['associations']==[]


def test_profile_change_and_invalid_geometry():
    assert compare(receipt(row()),dict(receipt(row()),preprocessing_profile='rgb_imagenet_v1'))['status']=='PROFILE_CHANGED'
    assert compare(receipt(row()),receipt(row(box=(.2,.2,.2,.3))))['status']=='SAMPLE_UNAVAILABLE'
