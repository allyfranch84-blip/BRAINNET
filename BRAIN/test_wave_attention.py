import json
import numpy as np
from wave_attention import ShadowAttention
from waves import WaveMonitor
from wave_scope import indexed_task, wave_origin
from situation_fhrr_index import SituationFHRRIndex, IndexedSnapshot


def test_selectivity_and_reference_ablation():
    a=ShadowAttention()
    parts={'vision':np.array([1,0]),'hmem':np.array([0,1])}
    a.compare([.81,.8],[np.array([0,1]),np.array([1,0])],np.array([1,0]),parts,reference_index=1)
    s=a.snapshot()
    assert s['latest']['gates']['vision']['gate']==1
    assert s['latest']['gates']['hmem']['gate']==0
    assert s['counts']['changed_vs_uniform']==1
    assert s['counts']['focused_reference_hits']==1
    assert s['counts']['baseline_reference_hits']==s['counts']['uniform_reference_hits']==0
    assert not s['production_result_changed']
    json.dumps(s,allow_nan=False)
    s['latest']['gates']['vision']['gate']=0
    assert a.snapshot()['latest']['gates']['vision']['gate']==1


def test_opposing_and_expired_context():
    now=[10.]
    m=WaveMonitor(clock=lambda:now[0])
    with indexed_task('A'):
        with wave_origin('vision'):
            m.observe('binding',np.array([-1,0]))
    parts=m.attention.capture(m.scoped,'A',2)
    m.attention.compare([.8,.7],[np.array([1,0]),np.array([0,1])],np.array([1,0]),parts)
    assert m.attention.snapshot()['latest']['gates']['vision']['gate']==0
    now[0]+=1
    assert m.attention.capture(m.scoped,'B',2) is None
    now[0]+=12
    assert m.attention.capture(m.scoped,'A',2) is None


def test_invalid_and_weak_context():
    a=ShadowAttention()
    a.compare([.8,.7],[np.ones(2),np.ones(2)],np.ones(2),{'vision':np.array([np.nan,0])})
    assert a.snapshot()['counts']['invalid']==1
    a.compare([.81,.8],[np.array([0,1]),np.array([1,0])],np.array([1,0]),{'vision':np.array([.001,0])})
    assert not a.snapshot()['latest']['focused_top_changed']
    assert a.snapshot()['counts']['reference_cases']==0


class Engine:
    dim=2
    def __init__(self):
        self.wave_monitor=WaveMonitor(clock=lambda:10.)
    def text_to_hypervector(self,text):
        if text=='query':
            v=np.array([.8,.7])
        else:
            v=np.array([1,0]) if text.endswith('A') else np.array([0,1])
        return self.wave_monitor.observe('bundling',v)
    def similarity(self,a,b):
        return float(np.vdot(a,b).real)


def test_index_keeps_original_result_and_reports_attention():
    e=Engine(); i=SituationFHRRIndex(e,clock=lambda:10.)
    for sid in ['A','B']:
        i.put(IndexedSnapshot('task',sid,1.,'test',20.,'OBSERVED',{'target':sid}))
    result=i.search('task','query',exact_snapshot_id='B')
    assert [r['snapshot'].snapshot_id for r in result]==['A','B']
    s=e.wave_monitor.snapshot()['attention']
    assert s['counts']['evaluated']==s['counts']['reference_cases']==1
    assert s['counts']['baseline_reference_hits']==0
    assert 'task' not in json.dumps(s)
