"""Synthetic K05d.2 diagnostic; no video, inference, training or authority."""
import json
import math
from visual_temporal import associate_object_samples
from visual_detection_evaluation import evaluate_association


def frame(*items, scope='scene', status=None):
    # IDs belong to the oracle only, never to the association algorithm.
    rows = [{'class_id': cls, 'box': [x, .2, x+w, .4]}
            for _, cls, x, w in items]
    return {'ids': [i for i, *_ in items], 'scope': scope,
            'receipt': {'schema': 'brainnet.object_candidates.v1',
                        'model': 'YOLOX-Nano-COCO-416-raw',
                        'status': status or ('CANDIDATES' if rows else 'EMPTY_SAMPLE'),
                        'candidates': rows, 'model_calls': 1,
                        'preprocessing_profile': 'bgr_raw_v1',
                        'semantic_verified': False, 'action_authorized': False}}


def cases():
    def car(i, x, w=.2):
        return (i, 2, x, w)
    return {
        'slow': [frame(car('a', .10)), frame(car('a', .13)), frame(car('a', .16))],
        'fast': [frame(car('a', .10, .08)), frame(car('a', .23, .08)), frame(car('a', .36, .08))],
        'swap': [frame(car('a', .10), car('b', .50)), frame(car('a', .50), car('b', .10))],
        'ambiguous': [frame(car('a', .10)), frame(car('a', .11), car('b', .12))],
        'occlusion': [frame(car('a', .10)), frame(), frame(car('a', .12))],
        'false_detection': [frame(car(None, .10)), frame(car(None, .11))],
        'scene_cut': [frame(car('a', .10)), frame(car('b', .10), scope='other')],
        'unavailable': [frame(car('a', .10)), frame(status='CANCELLED'), frame(car('a', .10))],
    }


def nearest(a, b, gate):
    # Same eligible pair and class restriction; greedy center distance <= .2.
    if gate['status'] != 'COMPARED':
        return gate
    def center(row):
        x,y,X,Y = row['box']
        return ((x+X)/2, (y+Y)/2)
    pairs = sorted((math.dist(center(x),center(y)), i,j)
                   for i,x in enumerate(a) for j,y in enumerate(b)
                   if x['class_id']==y['class_id'])
    used_a, used_b, links = set(), set(), []
    for d,i,j in pairs:
        if d <= .2 and i not in used_a and j not in used_b:
            used_a.add(i); used_b.add(j)
            links.append({'previous_index':i,'current_index':j})
    return dict(gate, associations=links,
                previous_unassociated=[i for i in range(len(a)) if i not in used_a],
                current_unassociated=[j for j in range(len(b)) if j not in used_b])


def run():
    rows=[]
    for name, frames in cases().items():
        for i,(a,b) in enumerate(zip(frames, frames[1:])):
            r=associate_object_samples(a['receipt'],b['receipt'],previous_scope=a['scope'],
                current_scope=b['scope'],previous_at=i*.25,current_at=(i+1)*.25)
            row={'case':name,'pair':i,'status':r['status'],'metrics':{}}
            if r['status']=='COMPARED':
                for arm, result in [('iou_unique',r),('nearest_center',nearest(a['receipt']['candidates'],b['receipt']['candidates'],r))]:
                    row['metrics'][arm]=evaluate_association(result,a['ids'],b['ids'])
            rows.append(row)
    totals={}
    for arm in ('iou_unique','nearest_center'):
        m=[r['metrics'][arm] for r in rows if arm in r['metrics']]
        t={k:sum(x[k] for x in m) for k in ('tp','fp','fn','wrong_instance_links','false_detection_links')}
        t['precision']=t['tp']/(t['tp']+t['fp']) if t['tp']+t['fp'] else None
        t['recall']=t['tp']/(t['tp']+t['fn']) if t['tp']+t['fn'] else None
        totals[arm]=t
    return {'schema':'brainnet.k05d2.synthetic_replay.v1','rows':rows,'totals':totals,
            'compared_pairs':sum(r['status']=='COMPARED' for r in rows),
            'blocked_pairs':sum(r['status']!='COMPARED' for r in rows),
            'real_video':False,'production_promoted':False,'action_authorized':False}


if __name__=='__main__':
    print(json.dumps(run(),indent=2,allow_nan=False))
