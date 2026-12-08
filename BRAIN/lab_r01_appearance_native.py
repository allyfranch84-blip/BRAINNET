"""K05d.9: local exact-output microbenchmark, no pixels from private sources."""
import hashlib
import json
import platform
import random
import statistics
import time
from pathlib import Path

import PIL
from PIL import Image
import visual_object_appearance as appearance
from test_visual_appearance_equivalence import reference_descriptor, receipt


def run():
    rng = random.Random(20261208)
    frame = Image.frombytes('RGB',(256,256),rng.randbytes(256*256*3))
    other = frame.copy()
    native = appearance._descriptor
    out = []
    for count in (1,12):
        rows = [{'class_id':41,'box':(x/256,y/256,(x+32)/256,(y+32)/256)}
                for x,y in [(rng.randrange(225),rng.randrange(225)) for _ in range(count)]]
        a,b = receipt(rows),receipt(list(reversed(rows)))
        for spatial in (False,True):
            kw = dict(previous_scope='s',current_scope='s',previous_at=1.,
                      current_at=1.25,authorized=True,spatial=spatial)
            def invoke():
                return appearance.compare_appearance(a,b,frame,other,**kw)
            arms = {'reference':reference_descriptor,'native':native}
            durations = {k:[] for k in arms}
            try:
                appearance._descriptor = reference_descriptor
                expected = invoke()
                appearance._descriptor = native
                assert invoke() == expected
                for i in range(101):
                    order = ('reference','native') if i%2==0 else ('native','reference')
                    for k in order:
                        appearance._descriptor = arms[k]
                        start = time.perf_counter_ns()
                        result = invoke()
                        elapsed = time.perf_counter_ns()-start
                        assert result == expected
                        durations[k].append(elapsed/1e6)
            finally:
                appearance._descriptor = native
            stats = {k:{'p50_ms':statistics.median(v),'p95_ms':sorted(v)[95]}
                     for k,v in durations.items()}
            out.append({'candidates_per_frame':count,'spatial':spatial,'repeats_per_arm':101,
                        **stats,'median_speedup':stats['reference']['p50_ms']/stats['native']['p50_ms']})
    def blob(path):
        data = Path(path).read_bytes()
        return hashlib.sha1(b'blob '+str(len(data)).encode()+b'\0'+data).hexdigest()
    return {'schema':'brainnet.k05d9.native_histogram_equivalence.v1',
            'reference_blob':'63b6a6cfe94596ac2f2052527021a8196d15a50d',
            'candidate_blob':blob(appearance.__file__),
            'test_blob':blob(Path(__file__).with_name('test_visual_appearance_equivalence.py')),
            'python':platform.python_version(),'pillow':PIL.__version__,
            'platform':platform.platform(),'cases':out,'receipt_equivalence':True,
            'synthetic_only':True,'real_detector_calls':0,'production_promoted':False,
            'action_authorized':False}


if __name__ == '__main__':
    print(json.dumps(run(),indent=2,allow_nan=False))
