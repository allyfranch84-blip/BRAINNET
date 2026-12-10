"""Offline LRU byte-budget simulation; not a cache implementation or production trace."""
from collections import OrderedDict
import json
import numpy as np


def simulate(trace, capacity, vector_bytes=80000):
    cache=OrderedDict(); hits=0
    for key in trace:
        if key in cache:
            hits+=1; cache.move_to_end(key)
        else:
            if len(cache)>=capacity: cache.popitem(last=False)
            cache[key]=None
    return {'capacity':capacity,'hits':hits,'requests':len(trace),
            'hit_rate':hits/len(trace),'vector_payload_bytes':len(cache)*vector_bytes}


def run():
    rng=np.random.default_rng(42); n=10000; count=50000
    weights=np.arange(1,n+1,dtype=np.float64)**-1.1; weights/=weights.sum()
    traces={'uniform':rng.integers(0,n,count),'skewed':rng.choice(n,count,p=weights)}
    return {name:[simulate(trace,k) for k in (5000,838,419)] for name,trace in traces.items()}


if __name__=='__main__': print(json.dumps(run(),indent=2))
