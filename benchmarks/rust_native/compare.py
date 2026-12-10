"""Compare candidate search with build cost and randomized timing order."""
import argparse
import json
import time
import numpy as np
from adapter import dense, compact_prepare, compact_search, candidates
from phase_codec import encode, decode


def run(nodes=1000, dim=10000, fraction=.2, repeats=20, seed=42):
    rng=np.random.default_rng(seed)
    m=np.exp(1j*rng.uniform(-np.pi,np.pi,(nodes,dim)).astype(np.float32)).astype(np.complex64)
    e=rng.random(nodes)<fraction
    qs=[m[i].copy() for i in range(min(4,nodes))]
    start=time.perf_counter_ns(); cache=compact_prepare(m,e); build=(time.perf_counter_ns()-start)/1e6
    methods={'dense':lambda q: (*dense(m,q,e),'numpy'),
             'compact':lambda q: (*compact_search(cache,q),'numpy_compact'),
             'native':lambda q: candidates(m,q,e,mode='native')}
    measurements={name:[] for name in methods}; backends={name:{} for name in methods}
    for q in qs:
        ref=dense(m,q,e)
        for fn in methods.values():
            ids,scores,_=fn(q)
            np.testing.assert_array_equal(ids,ref[0]); np.testing.assert_allclose(scores,ref[1],rtol=1e-5,atol=1e-6)
    for _ in range(repeats):
        for q in qs:
            for name in rng.permutation(list(methods)):
                start=time.perf_counter_ns(); _,_,backend=methods[name](q)
                measurements[name].append((time.perf_counter_ns()-start)/1e6)
                backends[name][backend]=backends[name].get(backend,0)+1
    code=encode(m[:min(nodes,64)]); decoded=decode(code)
    return {'nodes':nodes,'dim':dim,'eligible':int(e.sum()),'build_ms':build,
            'matrix_bytes':m.nbytes,'snapshot_extra_bytes':cache[0].nbytes+cache[1].nbytes,
            'phase16_max_abs_error':float(np.max(np.abs(decoded-m[:len(decoded)]))),
            'phase16_bytes':code.nbytes,'phase_original_bytes':decoded.nbytes,
            'measurements':{name:{'median_ms':float(np.median(ts)),'p95_ms':float(np.percentile(ts,95)),
                                  'backends':backends[name]} for name,ts in measurements.items()}}


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--nodes',type=int,default=1000); p.add_argument('--dim',type=int,default=10000)
    p.add_argument('--fraction',type=float,default=.2); p.add_argument('--repeats',type=int,default=20)
    args=p.parse_args()
    if not (1<=args.nodes<=5000 and 1<=args.dim<=10000 and 0<=args.fraction<=1 and 1<=args.repeats<=1000): p.error('invalid bounds')
    print(json.dumps(run(**vars(args)),indent=2))
