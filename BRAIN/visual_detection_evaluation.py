"""K05c.4: score completed detector receipts against exhaustive box annotations.
Laboratory only. No image capture, model call, persistence or action authority.
This is fixed-operating-point evaluation, not COCO AP or identity verification.
"""
import math


def _number(value):
    return type(value) in (int, float) and math.isfinite(value)


def _box(value):
    if (not isinstance(value, (list, tuple)) or len(value) != 4
            or not all(_number(v) and 0 <= v <= 1 for v in value)
            or not (value[0] < value[2] and value[1] < value[3])):
        raise ValueError('INVALID_NORMALIZED_BOX')
    return tuple(value)


def _class(value):
    if type(value) is not int or not 0 <= value < 80:
        raise ValueError('INVALID_COCO_CLASS_INDEX')
    return value


def _iou(a, b):
    inter = max(0, min(a[2], b[2])-max(a[0], b[0])) * max(0, min(a[3], b[3])-max(a[1], b[1]))
    return inter / ((a[2]-a[0])*(a[3]-a[1])+(b[2]-b[0])*(b[3]-b[1])-inter)


def evaluate_frame(receipt, annotations, *, exhaustive, iou_threshold=.5):
    """Annotations use contiguous COCO class indices, not sparse category IDs.
    Caller attests exhaustive annotations in the same original-image coordinate
    frame; crowd/ignore/unknown regions must be excluded from this protocol.
    A completed empty sample is scored, a failed inference is never scored.
    """
    if exhaustive is not True:
        raise ValueError('EXHAUSTIVE_ANNOTATIONS_REQUIRED')
    if not _number(iou_threshold) or not 0 < iou_threshold <= 1:
        raise ValueError('INVALID_IOU_THRESHOLD')
    if (not isinstance(receipt, dict) or receipt.get('schema') != 'brainnet.object_candidates.v1'
            or receipt.get('model') != 'YOLOX-Nano-COCO-416-raw'
            or receipt.get('status') not in ('CANDIDATES', 'EMPTY_SAMPLE')
            or type(receipt.get('model_calls')) is not int or receipt['model_calls'] != 1
            or receipt.get('semantic_verified') is not False
            or receipt.get('action_authorized') is not False):
        raise ValueError('COMPLETED_DETECTOR_RECEIPT_REQUIRED')
    candidates = receipt.get('candidates')
    if (not isinstance(candidates, list) or len(candidates) > 12
            or bool(candidates) != (receipt['status'] == 'CANDIDATES')):
        raise ValueError('INVALID_CANDIDATE_LIST')
    if not isinstance(annotations, list) or len(annotations) > 128:
        raise ValueError('INVALID_ANNOTATIONS')
    gt = []
    for row in annotations:
        if not isinstance(row, dict) or set(row) != {'class_id', 'box'}:
            raise ValueError('INVALID_ANNOTATION')
        gt.append((_class(row['class_id']), _box(row['box'])))
    if len(set(gt)) != len(gt):
        raise ValueError('DUPLICATE_ANNOTATION')
    pred = []
    for row in candidates:
        if (not isinstance(row, dict) or not {'class_id','box','score'} <= row.keys()
                or not _number(row['score']) or not 0 <= row['score'] <= 1):
            raise ValueError('INVALID_CANDIDATE')
        pred.append((_class(row['class_id']), _box(row['box']), row['score']))
    unmatched = set(range(len(gt)))
    matches, false_positive = [], []
    # Score-ordered greedy matching, class-aware; ties use original row index.
    for i in sorted(range(len(pred)), key=lambda i: (-pred[i][2], i)):
        cls, box, _ = pred[i]
        choices = [(_iou(box, gt[j][1]), j) for j in unmatched if gt[j][0] == cls]
        overlap, j = max(choices, key=lambda x: (x[0], -x[1]), default=(0., -1))
        if overlap >= iou_threshold:
            unmatched.remove(j)
            matches.append({'candidate_index': i, 'annotation_index': j, 'iou': overlap})
        else:
            false_positive.append(i)
    tp, fp, fn = len(matches), len(false_positive), len(unmatched)
    return {'schema': 'brainnet.visual_box_evaluation.v1', 'iou_threshold': iou_threshold,
            'tp': tp, 'fp': fp, 'fn': fn, 'precision': tp/(tp+fp) if tp+fp else None,
            'recall': tp/(tp+fn) if tp+fn else None, 'matches': matches,
            'false_positive_indices': false_positive, 'false_negative_indices': sorted(unmatched),
            'annotation_exhaustiveness_attested': True, 'annotation_truth_verified': False,
            'semantic_verified': False, 'action_authorized': False}


def evaluate_association(receipt, previous_ids, current_ids):
    """Score a completed pairwise association against annotated candidate IDs.

    IDs are instance labels local to one annotated sequence, never personal
    identities. None denotes an annotated false detection. Only instances
    represented by a candidate in both frames enter the link-recall denominator.
    Detector misses and full sequence tracking require separate evaluation.
    """
    def ids(values):
        if not isinstance(values, (list, tuple)) or len(values) > 12:
            raise ValueError('INVALID_INSTANCE_IDS')
        if any(v is not None and (not isinstance(v, str) or not v.strip()
                                  or len(v) > 128) for v in values):
            raise ValueError('INVALID_INSTANCE_IDS')
        known = [v for v in values if v is not None]
        if len(set(known)) != len(known):
            raise ValueError('DUPLICATE_INSTANCE_ID')
        return values

    a, b = ids(previous_ids), ids(current_ids)
    if (not isinstance(receipt, dict)
            or receipt.get('schema') != 'brainnet.visual.association.v1'
            or receipt.get('status') != 'COMPARED'
            or any(receipt.get(k) is not False for k in
                   ('identity_verified', 'semantic_verified', 'action_authorized'))):
        raise ValueError('COMPLETED_ASSOCIATION_REQUIRED')
    links = receipt.get('associations')
    if not isinstance(links, list) or len(links) > 12:
        raise ValueError('INVALID_LINKS')
    used_a, used_b, predicted = set(), set(), set()
    for link in links:
        if not isinstance(link, dict):
            raise ValueError('INVALID_LINK')
        i, j = link.get('previous_index'), link.get('current_index')
        if (type(i) is not int or type(j) is not int or not 0 <= i < len(a)
                or not 0 <= j < len(b) or i in used_a or j in used_b):
            raise ValueError('INVALID_OR_DUPLICATE_LINK')
        used_a.add(i)
        used_b.add(j)
        predicted.add((i, j))
    for key, expected in (('previous_unassociated', set(range(len(a))) - used_a),
                          ('current_unassociated', set(range(len(b))) - used_b)):
        values = receipt.get(key)
        if (not isinstance(values, list) or any(type(v) is not int for v in values)
                or sorted(values) != sorted(expected)):
            raise ValueError('INCONSISTENT_ASSOCIATION_RECEIPT')
    truth = {(i, j) for i, x in enumerate(a) for j, y in enumerate(b)
             if x is not None and x == y}
    tp, fp, fn = len(truth & predicted), len(predicted - truth), len(truth - predicted)
    return {'schema': 'brainnet.visual.link_evaluation.v1', 'tp': tp, 'fp': fp, 'fn': fn,
            'precision': tp / (tp + fp) if tp + fp else None,
            'recall': tp / (tp + fn) if tp + fn else None,
            'wrong_instance_links': sum(a[i] is not None and b[j] is not None
                                        and a[i] != b[j] for i, j in predicted),
            'false_detection_links': sum(a[i] is None or b[j] is None for i, j in predicted),
            'missed_link_indices': [list(p) for p in sorted(truth - predicted)],
            'annotation_truth_verified': False, 'sequence_tracking_measured': False,
            'identity_verified': False, 'action_authorized': False}
