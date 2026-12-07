from types import SimpleNamespace
import numpy as np
from situation_fhrr_index import SituationFHRRIndex, IndexedSnapshot
from wave_shadow_recall import ShadowRecall


class Engine:
    dim=2
    def __init__(self):
        self.context=np.array([0,1],dtype=np.complex64)
        self.wave_monitor=SimpleNamespace(scoped=SimpleNamespace(context_vector=lambda *, task_id:self.context.copy() if task_id=="task" else None),shadow_recall=ShadowRecall())
    def text_to_hypervector(self,text):
        if text=='query':
            self.context=np.array([1,0],dtype=np.complex64)
            return np.array([.8,.7])
        if text=='error':
            raise ValueError('query error')
        return np.array([1,0]) if text.endswith('A') else np.array([0,1])
    def similarity(self,a,b):
        return np.vdot(a,b).real


def setup():
    e=Engine(); index=SituationFHRRIndex(e,clock=lambda:10.)
    for task,sid,target in [('task','a','A'),('task','b','B'),('other','private','B')]:
        index.put(IndexedSnapshot(task,sid,1.,'test',20.,'OBSERVED',{'target':target}))
    return e,index


def test_shadow_prequery_context_and_scope():
    e,index=setup()
    result=index.search('task','query')
    assert [r['snapshot'].snapshot_id for r in result]==['a','b']
    s=e.wave_monitor.shadow_recall.snapshot()
    assert s['counts']['changed']==1 and s['latest']['candidates']==2
    del e.wave_monitor
    assert index.search('task','query')==result


def test_shadow_failure_preserves_normal_and_exact_fallback():
    e,index=setup()
    def fail(*args):
        raise RuntimeError('shadow failed')
    e.wave_monitor.shadow_recall.compare=fail
    assert index.search('task','query')[0]['match']=='associative'
    e.wave_monitor.shadow_recall.capture=fail
    assert index.search('task','error',exact_snapshot_id='b')[0]['match']=='exact'
