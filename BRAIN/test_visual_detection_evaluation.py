import pytest
from visual_detection_evaluation import evaluate_frame


def box(cls=2, coords=(.1,.1,.5,.5), score=None):
    result = {'class_id': cls, 'box': list(coords)}
    if score is not None:
        result['score'] = score
    return result


def receipt(*rows):
    return {'schema': 'brainnet.object_candidates.v1', 'model': 'YOLOX-Nano-COCO-416-raw',
            'status': 'CANDIDATES' if rows else 'EMPTY_SAMPLE', 'model_calls': 1,
            'candidates': list(rows), 'semantic_verified': False, 'action_authorized': False}


def test_exact_match_and_duplicate_prediction():
    r = evaluate_frame(receipt(box(score=.8), box(score=.9)), [box()], exhaustive=True)
    assert (r['tp'],r['fp'],r['fn']) == (1,1,0)
    assert r['matches'] == [{'candidate_index':1,'annotation_index':0,'iou':1.}]
    assert r['precision']==.5 and r['recall']==1.
    assert not r['annotation_truth_verified'] and not r['action_authorized']


def test_wrong_class_and_disjoint_box_are_errors():
    r = evaluate_frame(receipt(box(cls=1,score=.9),box(coords=(.6,.6,.9,.9),score=.8)),
                       [box()], exhaustive=True)
    assert (r['tp'],r['fp'],r['fn']) == (0,2,1)


def test_iou_threshold_and_stable_matching():
    gt = [box(coords=(0,0,1,1))]
    p = receipt(box(coords=(0,0,.5,1),score=.8))
    assert evaluate_frame(p,gt,exhaustive=True)['tp']==1
    assert evaluate_frame(p,gt,exhaustive=True,iou_threshold=.51)['tp']==0


def test_empty_completed_sample_and_negative_image():
    r=evaluate_frame(receipt(),[box()],exhaustive=True)
    assert (r['tp'],r['fp'],r['fn'],r['precision'],r['recall'])==(0,0,1,None,0.)
    r=evaluate_frame(receipt(box(score=.8)),[],exhaustive=True)
    assert (r['tp'],r['fp'],r['fn'],r['precision'],r['recall'])==(0,1,0,0.,None)
    r=evaluate_frame(receipt(),[],exhaustive=True)
    assert r['precision'] is None and r['recall'] is None


@pytest.mark.parametrize('status',['UNAVAILABLE','CANCELLED','BUSY','DISABLED'])
def test_failure_is_not_a_negative_detection(status):
    with pytest.raises(ValueError,match='COMPLETED_DETECTOR_RECEIPT_REQUIRED'):
        evaluate_frame(dict(receipt(),status=status),[],exhaustive=True)


def test_annotation_and_score_validation():
    with pytest.raises(ValueError,match='EXHAUSTIVE_ANNOTATIONS_REQUIRED'):
        evaluate_frame(receipt(),[],exhaustive=False)
    with pytest.raises(ValueError,match='DUPLICATE_ANNOTATION'):
        evaluate_frame(receipt(),[box(),box()],exhaustive=True)
    with pytest.raises(ValueError,match='INVALID_NORMALIZED_BOX'):
        evaluate_frame(receipt(),[box(coords=(.2,.2,.2,.5))],exhaustive=True)
    with pytest.raises(ValueError,match='INVALID_COCO_CLASS_INDEX'):
        evaluate_frame(receipt(),[box(cls=90)],exhaustive=True)
    with pytest.raises(ValueError,match='INVALID_CANDIDATE'):
        evaluate_frame(receipt(box(score=float('nan'))),[],exhaustive=True)


def test_detector_explicit_environment_profile_is_validated(monkeypatch):
    from PIL import Image
    from visual_object_detector import detect_configured
    monkeypatch.setenv('BRAINNET_VISUAL_YOLOX_ONNX','configured.onnx')
    monkeypatch.setenv('BRAINNET_VISUAL_YOLOX_PROFILE','unsupported')
    receipt=detect_configured(Image.new('RGB',(20,20)))
    assert receipt['status']=='UNAVAILABLE' and receipt['reason']=='INVALID_PREPROCESS_PROFILE'
    assert receipt['model_calls']==0
    # Explicit caller retains priority over the environment.
    receipt=detect_configured(Image.new('RGB',(20,20)),profile='rgb_imagenet_v1',active=lambda:False)
    assert receipt['status']=='CANCELLED' and receipt['model_calls']==0
