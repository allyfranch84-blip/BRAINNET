"""K05d.5: deterministic synthetic RGB robustness probe; no inference or capture."""
import json
from PIL import Image
from visual_temporal import associate_object_samples
from visual_object_appearance import compare_appearance
from visual_detection_evaluation import evaluate_association

SIZE = 256
LEFT = (32, 64, 64, 96)
RIGHT = (72, 64, 104, 96)
RED = (220, 32, 32)
BLUE = (32, 32, 220)


def sample(*items):
    frame = Image.new('RGB', (SIZE, SIZE), (0, 0, 0))
    ids, rows = [], []
    for ident, box, color, pattern in items:
        x, y, X, Y = box
        frame.paste(color, box)
        if pattern == 'stripe10':
            frame.paste((0, 0, 0), (x, y, x+3, Y))
        elif pattern == 'stripe25':
            frame.paste((0, 0, 0), (x, y, x+8, Y))
        elif pattern == 'vertical':
            frame.paste(BLUE, (x, y, (x+X)//2, Y))
        elif pattern == 'horizontal':
            frame.paste(BLUE, (x, y, X, (y+Y)//2))
        ids.append(ident)
        rows.append({'class_id': 41, 'box': [v/SIZE for v in box]})
    receipt = {'schema': 'brainnet.object_candidates.v1',
               'model': 'YOLOX-Nano-COCO-416-raw',
               'status': 'CANDIDATES' if rows else 'EMPTY_SAMPLE',
               'model_calls': 1, 'candidates': rows,
               'preprocessing_profile': 'bgr_raw_v1',
               'semantic_verified': False, 'action_authorized': False}
    return frame, receipt, ids


def cases():
    def obj(ident='a', box=LEFT, color=RED, pattern=None):
        return (ident, box, color, pattern)
    a = sample(obj())
    return {
        'unchanged': (a, sample(obj())),
        'same_bin_lighting': (a, sample(obj(color=(205, 20, 20)))),
        'cross_bin_lighting': (a, sample(obj(color=(180, 32, 32)))),
        'scale_x2': (a, sample(obj(box=(16, 48, 80, 112)))),
        'partial_occlusion_9pct': (a, sample(obj(pattern='stripe10'))),
        'partial_occlusion_25pct': (a, sample(obj(pattern='stripe25'))),
        'distinct_color_swap': (sample(obj(), obj('b', RIGHT, BLUE)),
                                sample(obj('b', LEFT, BLUE), obj('a', RIGHT))),
        'same_color_swap': (sample(obj(), obj('b', RIGHT)),
                            sample(obj('b'), obj('a', RIGHT))),
        'same_histogram_texture_swap': (
            sample(obj(pattern='vertical'), obj('b', RIGHT, RED, 'horizontal')),
            sample(obj('b', LEFT, RED, 'horizontal'), obj('a', RIGHT, RED, 'vertical'))),
        'replacement_same_color': (a, sample(obj('b'))),
        'different_color_replacement': (a, sample(obj('b', color=BLUE))),
        'no_current_candidate': (a, sample()),
    }


def run():
    rows = []
    kwargs = dict(previous_scope='synthetic', current_scope='synthetic',
                  previous_at=1., current_at=1.25)
    for name, (a, b) in cases().items():
        baseline = associate_object_samples(a[1], b[1], **kwargs)
        appearance = compare_appearance(a[1], b[1], a[0], b[0], authorized=True, **kwargs)
        metrics = {}
        for key, receipt in (('iou_unique', baseline), ('appearance', appearance)):
            report = evaluate_association(receipt, a[2], b[2])
            metrics[key] = {k: report[k] for k in ('tp', 'fp', 'fn')}
        rows.append({'case': name, **metrics})
    totals = {}
    for method in ('iou_unique', 'appearance'):
        m = {key: sum(row[method][key] for row in rows) for key in ('tp', 'fp', 'fn')}
        tp, fp, fn = m['tp'], m['fp'], m['fn']
        m.update(precision=tp/(tp+fp) if tp+fp else None,
                 recall=tp/(tp+fn) if tp+fn else None)
        totals[method] = m
    return {'schema': 'brainnet.k05d5.synthetic_appearance_stress.v1',
            'rows': rows, 'totals': totals, 'real_detector_calls': 0,
            'real_video_decoded': False, 'thresholds_changed': False,
            'production_promoted': False, 'action_authorized': False}


if __name__ == '__main__':
    print(json.dumps(run(), indent=2, allow_nan=False))
