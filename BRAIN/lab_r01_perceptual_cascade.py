"""K05d.8: counterfactual cascade replay on frozen reports, not inference."""
import hashlib
import json
from pathlib import Path

SOURCES = (
    ('HN_R01_APPEARANCE_STRESS_RESULT.json', '110d5b3c0a777717f95d0ec3919b3788434833fc'),
    ('HN_R01_APPEARANCE_PHOTO_RESULT.json', '5b9aba66eebb1f29740cd6708a9a41649a1d278d'),
)
ARMS = ('geometry', 'appearance', 'geometry_then_appearance')


def load_frozen(root, name, digest):
    data = (root / name).read_bytes()
    actual = hashlib.sha1(b'blob ' + str(len(data)).encode() + b'\0' + data).hexdigest()
    if actual != digest:
        raise ValueError('SOURCE_BLOB_MISMATCH:' + name)
    return json.loads(data)


def use_appearance(arm, emitted_geometry_links):
    return arm == 'appearance' or (arm == 'geometry_then_appearance' and emitted_geometry_links == 0)


def replay(root):
    stress, photo = (load_frozen(root, *spec) for spec in SOURCES)
    if (stress['schema'] != 'brainnet.k05d5.synthetic_appearance_stress.v1'
            or photo['schema'] != 'brainnet.k05d7.photo_transform_diagnostic.v1'
            or photo['negative_pairs'] != 0):
        raise ValueError('SOURCE_PROTOCOL_MISMATCH')
    synthetic, photograph = {}, {}
    for arm in ARMS:
        t = dict(tp=0, fp=0, fn=0, appearance_calls=0)
        for row in stress['rows']:
            g = row['iou_unique']
            use = use_appearance(arm, g['tp'] + g['fp'])
            # The sum TP+FP is exactly the observable count of emitted links.
            # Their correctness is not used in the route decision.
            outcome = row['appearance'] if use else g
            t['appearance_calls'] += int(use)
            for key in ('tp', 'fp', 'fn'):
                t[key] += outcome[key]
        tp, fp, fn = t['tp'], t['fp'], t['fn']
        t['precision'] = tp/(tp+fp) if tp+fp else None
        t['recall'] = tp/(tp+fn) if tp+fn else None
        synthetic[arm] = t
        hits = calls = 0
        for row in photo['rows']:
            use = use_appearance(arm, int(row['iou_unique']))
            calls += int(use)
            hits += int(row['global_rgb'] if use else row['iou_unique'])
        photograph[arm] = dict(links_recovered=hits, expected_links=len(photo['rows']),
                               appearance_calls=calls)
    failures = [r['case'] for r in stress['rows']
                if r['iou_unique']['tp'] + r['iou_unique']['fp'] > 0
                and r['iou_unique']['fp'] > r['appearance']['fp']]
    # This gate rejects the candidate relative to always-appearance on these
    # seen fixtures; passing it would NOT establish independent efficacy.
    rejected = synthetic['geometry_then_appearance']['fp'] > synthetic['appearance']['fp']
    return {'schema':'brainnet.k05d8.cascade_counterfactual.v1',
            'source_blobs':dict(SOURCES), 'synthetic':synthetic, 'photograph':photograph,
            'unsafe_early_accept_cases':failures, 'candidate_rejected':rejected,
            'counterfactual_only':True, 'independent_evaluation':False,
            'actual_cascade_latency_measured':False, 'real_detector_calls':0,
            'production_promoted':False, 'action_authorized':False}


if __name__ == '__main__':
    print(json.dumps(replay(Path(__file__).resolve().parents[1]/'docs'), indent=2, allow_nan=False))
