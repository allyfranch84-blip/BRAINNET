"""Reproducible synthetic benchmark; run explicitly, never on the live task path."""
import time
import numpy as np
from wave_multipolar import encode, decode, keyed_bundle, keyed_recover, signed_cosines


def run():
    rng=np.random.default_rng(2026)
    d,k=10000,8
    for case in ('independent','correlated'):
        phase=rng.uniform(-np.pi,np.pi,(k,d)) if case=='independent' else rng.uniform(-np.pi,np.pi,(1,d))+rng.normal(0,.15,(k,d))
        a=np.exp(1j*phase).astype(np.complex64)
        for m in (1,2,4,8):
            results=[]
            for enc,dec in ((lambda:encode(a,m),lambda x:decode(x,k)),(lambda:keyed_bundle(a,m),lambda x:keyed_recover(x,k))):
                times=[]
                for _ in range(10):
                    t=time.perf_counter()
                    b=dec(enc())
                    times.append((time.perf_counter()-t)*1000)
                results.append((round(float(signed_cosines(a,b).mean()),4),round(float(np.linalg.norm(a-b)/np.linalg.norm(a)),4),round(float(np.median(times)),3)))
            print(case,m,m*d*8,results)


if __name__=='__main__':
    run()
