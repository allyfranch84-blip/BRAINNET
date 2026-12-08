import pytest
from visual_detection_evaluation import evaluate_association


def compared(n, m, *pairs):
    return {'schema':'brainnet.visual.association.v1','status':'COMPARED',
            'associations':[{'previous_index':i,'current_index':j} for i,j in pairs],
            'previous_unassociated':[i for i in range(n) if i not in {a for a,b in pairs}],
            'current_unassociated':[j for j in range(m) if j not in {b for a,b in pairs}],
            'identity_verified':False,'semantic_verified':False,'action_authorized':False}


def test_correct_link_and_reordering():
    r=evaluate_association(compared(2,2,(0,1),(1,0)),['a','b'],['b','a'])
    assert (r['tp'],r['fp'],r['fn'])==(2,0,0)
    assert r['precision']==r['recall']==1
    assert not r['identity_verified'] and not r['sequence_tracking_measured']


def test_crossing_wrong_links():
    r=evaluate_association(compared(2,2,(0,0),(1,1)),['a','b'],['b','a'])
    assert (r['tp'],r['fp'],r['fn'],r['wrong_instance_links'])==(0,2,2,2)


def test_ambiguity_abstention_misses_visible_links():
    r=evaluate_association(compared(2,2),['a','b'],['a','b'])
    assert (r['tp'],r['fp'],r['fn'])==(0,0,2)
    assert r['precision'] is None and r['recall']==0


def test_false_detection_link_not_ground_truth():
    r=evaluate_association(compared(1,1,(0,0)),[None],[None])
    assert (r['tp'],r['fp'],r['fn'],r['false_detection_links'])==(0,1,0,1)
    assert r['recall'] is None


def test_disappearance_and_new_instance_not_missed_link():
    r=evaluate_association(compared(1,1),['a'],['b'])
    assert r['tp']==r['fp']==r['fn']==0 and r['recall'] is None


@pytest.mark.parametrize('status',['SAMPLE_UNAVAILABLE','SCOPE_MISMATCH','INVALID_INTERVAL'])
def test_unavailable_is_not_an_abstention(status):
    with pytest.raises(ValueError,match='COMPLETED_ASSOCIATION_REQUIRED'):
        evaluate_association(dict(compared(1,1),status=status),['a'],['a'])


def test_invalid_ids_links_and_partition():
    with pytest.raises(ValueError,match='DUPLICATE_INSTANCE_ID'):
        evaluate_association(compared(2,1),['a','a'],['a'])
    with pytest.raises(ValueError,match='INVALID_OR_DUPLICATE_LINK'):
        evaluate_association(compared(1,2,(0,0),(0,1)),['a'],['a','b'])
    with pytest.raises(ValueError,match='INCONSISTENT_ASSOCIATION_RECEIPT'):
        evaluate_association(dict(compared(1,1),previous_unassociated=[]),['a'],['a'])
