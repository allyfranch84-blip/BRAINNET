"""Calibrate on synthetic train matrix; evaluate on independent synthetic holdout."""
import json
import time
import numpy as np
from adaptive_probe import calibrate, shadow, dense


def matrix(seed):
    rng=np.random.default_rng(seed)
    out=np.empty((1000,10000),dtype=np.complex64)
    for row in out:
        row[:]=np.exp(1j*rng.uniform(-np.pi,np.pi,10000).astype(np.float32))
    return out


def run():
    train, test=matrix(42),matrix(91)
    cases={}
    for name,count in [('clustered',50),('dispersed',200),('dense',800)]:
        mask=np.zeros(1000,dtype=bool)
        if name=='dispersed': mask[::5]=True
        else: mask[:count]=True
        holdout=np.roll(mask,1)
        profile=calibrate(train,train[np.flatnonzero(mask)[0]],mask,repeats=20)
        for budget in (0,80_000_000):
            receipts=[]; totals=[]
            for j in range(20):
                q=test[np.flatnonzero(holdout)[j]]
                t=time.perf_counter_ns()
                ids,scores,r=shadow(test,q,holdout,{profile.signature:profile},max_copy_bytes=budget,max_extra_ms=10.)
                totals.append((time.perf_counter_ns()-t)/1e6)
                ref=dense(test,q,holdout)
                np.testing.assert_array_equal(ids,ref[0]);np.testing.assert_array_equal(scores,ref[1])
                receipts.append(r)
            cases[f'{name}_{budget}']={'profile':vars(profile),'selected':receipts[0]['selected'],
                'matched':sum(r['match'] is True for r in receipts),'alternative_calls':sum(r['match'] is not None for r in receipts),
                'selection_ms':float(np.median([r['selection_ms'] for r in receipts])),
                'reference_ms':float(np.median([r['reference_ms'] for r in receipts])),
                'alternative_ms':float(np.median([r['alternative_ms'] for r in receipts])),
                'shadow_total_ms':float(np.median(totals)),'shadow_p95_ms':float(np.percentile(totals,95))}
    return cases


if __name__=='__main__': print(json.dumps(run(),indent=2))
