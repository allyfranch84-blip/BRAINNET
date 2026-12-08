"""K05d.10: compare call-local reuse with frozen K05d.9; synthetic only."""
import hashlib
import json
import platform
import random
import statistics
import sys
import time
from pathlib import Path

import PIL
from PIL import Image
import visual_object_appearance as candidate
from test_visual_appearance_equivalence import receipt

REFERENCE = '5e0bd74e9d9cac05df652cb8c6bd6f32a10fdf72'


def run(reference_path):
    data = Path(reference_path).read_bytes()
    if hashlib.sha1(b'blob '+str(len(data)).encode()+b'\0'+data).hexdigest() != REFERENCE:
        raise ValueError('REFERENCE_BLOB_MISMATCH')
    # Load only the exact previously published local reference bytes.
    import importlib.util
    spec = importlib.util.spec_from_file_location('reference_appearance',reference_path)
    reference = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(reference)
    rng = random.Random(20261208)
    f = Image.frombytes('RGB',(256,256),rng.randbytes(256*256*3))
    g = f.copy()
    boxes = [(x/256,y/256,(x+32)/256,(y+32)/256)
             for x,y in [(16+64*(i%4),16+64*(i//4)) for i in range(12)]]
    result = []
    for n,unique in [(1,1),(12,12),(12,3),(12,1)]:
        a = receipt([{'class_id':41,'box':boxes[i%unique]} for i in range(n)])
        for spatial in (False,True):
            kwargs = dict(previous_scope='fixture',current_scope='fixture',previous_at=1.,
                          current_at=1.25,authorized=True,spatial=spatial)
            arms = {'reference':reference.compare_appearance,'reuse':candidate.compare_appearance}
            expected = arms['reference'](a,a,f,g,**kwargs)
            assert arms['reuse'](a,a,f,g,**kwargs)==expected
            samples = {k:[] for k in arms}
            for i in range(101):
                for k in (('reference','reuse') if i%2==0 else ('reuse','reference')):
                    start = time.perf_counter_ns()
                    r = arms[k](a,a,f,g,**kwargs)
                    elapsed = time.perf_counter_ns()-start
                    assert r==expected
                    samples[k].append(elapsed/1e6)
            stats = {k:dict(p50_ms=statistics.median(v),p95_ms=sorted(v)[95])
                     for k,v in samples.items()}
            result.append(dict(candidates_per_frame=n,distinct_boxes_per_frame=unique,
                               spatial=spatial,repeats_per_arm=101,
                               descriptor_calls_reference=2*n,descriptor_calls_reuse=2*unique,
                               **stats,median_speedup=stats['reference']['p50_ms']/stats['reuse']['p50_ms']))
    return dict(schema='brainnet.k05d10.call_local_reuse.v1',reference_blob=REFERENCE,
                python=platform.python_version(),pillow=PIL.__version__,platform=platform.platform(),
                cases=result,receipt_equivalence=True,synthetic_only=True,
                real_detector_calls=0,production_promoted=False,action_authorized=False)


if __name__=='__main__':
    if len(sys.argv)!=2:
        raise SystemExit('Usage: python lab_r01_appearance_reuse.py /path/to/frozen_reference.py')
    print(json.dumps(run(sys.argv[1]),indent=2,allow_nan=False))
