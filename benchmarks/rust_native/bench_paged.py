"""Synthetic memory/latency study. RSS is process-wide, not allocation attribution."""
import json
import time
import numpy as np
import psutil
from adapter import dense, compact_prepare, compact_search
from paged_probe import PagedRows, runs, span_search


def run():
    rng=np.random.default_rng(42); proc=psutil.Process(); dim=10000; n=1000
    m=np.empty((n,dim),dtype=np.complex64)
    for row in m:
        row[:]=np.exp(1j*rng.uniform(-np.pi,np.pi,dim).astype(np.float32))
    queries=[m[i].copy() for i in (0,1,2,3)]
    result={}
    for layout in ('clustered','random'):
        for count in (50,200,800):
            e=np.zeros(n,dtype=bool); e[:count]=True
            if layout=='random': rng.shuffle(e)
            t=time.perf_counter_ns(); spans=runs(e); span_build=(time.perf_counter_ns()-t)/1e6
            t=time.perf_counter_ns(); cache=compact_prepare(m,e); copy_build=(time.perf_counter_ns()-t)/1e6
            methods={'dense':lambda q:dense(m,q,e),'compact':lambda q:compact_search(cache,q),'spans':lambda q:span_search(m,q,spans)}
            durations={name:[] for name in methods}; cpu={name:[] for name in methods}
            for q in queries:
                ref=dense(m,q,e)
                for fn in methods.values():
                    ids,scores=fn(q); np.testing.assert_array_equal(ids,ref[0]); np.testing.assert_allclose(scores,ref[1],atol=1e-6,rtol=1e-5)
            for _ in range(10):
                for q in queries:
                    for name in rng.permutation(list(methods)):
                        t=time.perf_counter_ns(); c=time.process_time_ns(); methods[name](q)
                        cpu[name].append((time.process_time_ns()-c)/1e6); durations[name].append((time.perf_counter_ns()-t)/1e6)
            result[f'{layout}_{count}']={'spans':len(spans),'snapshot_bytes':cache[0].nbytes+cache[1].nbytes,'span_build_ms':span_build,'copy_build_ms':copy_build,'rss_with_snapshot_bytes':proc.memory_info().rss,'timing':{name:{'median_ms':float(np.median(x)),'p95_ms':float(np.percentile(x,95)),'cpu_median_ms':float(np.median(cpu[name]))} for name,x in durations.items()}}
            del cache,methods
    page=[]; q=queries[0]
    for layout in ('clustered','scattered'):
        store=PagedRows(5000,dim,64); before=proc.memory_info().rss
        slots=list(range(100)) if layout=='clustered' else list(map(int,rng.choice(5000,100,replace=False)))
        for i in slots: store.put(i,q)
        page.append({'layout':layout,'rows':len(slots),'allocated_bytes':store.allocated_bytes,'rss_before':before,'rss_after':proc.memory_info().rss})
        for i in slots: store.remove(i)
        assert store.allocated_bytes==0
    return {'matrix_bytes':m.nbytes,'cases':result,'pages':page}


if __name__=='__main__': print(json.dumps(run(),indent=2))
