import json
import numpy as np
import pytest
from wave_reconstruction import complete_cue, ShadowReconstruction
from waves import WaveMonitor
from situation_fhrr_index import SituationFHRRIndex, IndexedSnapshot


def test_completion_preserves_cue_and_no_hidden_leakage():
    a=np.array([1,1,1j,-1j]); b=np.array([-1,-1,1,1]); mask=np.array([True,True,False,False])
    p,_=complete_cue(np.array([1,1,999,np.nan]),mask,[a,b])
    assert p['index']==0
    np.testing.assert_array_equal(p['vector'],a)
    p2,_=complete_cue(np.array([1,1,-999,999]),mask,[a,b])
    np.testing.assert_array_equal(p['vector'],p2['vector'])


def test_ambiguous_cue_abstains_and_context_can_resolve():
    a=np.array([1,1,1,1]); b=np.array([1,1,-1,-1]); mask=np.array([True,True,False,False])
    p,c=complete_cue(a,mask,[a,b],context=np.array([0,0,-.5,-.5]))
    assert p['index'] is None and p['vector'] is None
    assert c['index']==1
    np.testing.assert_array_equal(c['vector'],b)


def test_context_cannot_replace_unsupported_cue():
    q=np.ones(4); mask=np.array([True,True,False,False])
    p,c=complete_cue(q,mask,[-q,np.array([-1,-1,1,1])],context=np.array([0,0,.5,.5]))
    assert p['vector'] is None and c['vector'] is None


def test_invalid_and_no_context():
    with pytest.raises(ValueError): complete_cue(np.ones(4),np.ones(4,dtype=bool),[np.ones(4),-np.ones(4)])
    s=ShadowReconstruction(clock=lambda:10.)
    s.compare(np.ones(4),[np.ones(4),-np.ones(4)],reference_index=0)
    s.compare(np.ones(4),[np.ones(4),-np.ones(4)],reference_index=0)
    r=s.snapshot()
    assert r['counts']['evaluated']==1 and r['counts']['skipped']==1
    assert r['counts']['partial_reference_hits']==1 and r['latest']['contextual'] is None
    assert r['latest']['partial']['heldout_query_cosine']==pytest.approx(1)
    assert r['counts']['contextual_reference_cases']==0
    json.dumps(r,allow_nan=False)


class Engine:
    dim=4
    def __init__(self): self.wave_monitor=WaveMonitor(clock=lambda:10.)
    def text_to_hypervector(self,text):
        v=np.ones(4) if text=='query' or text.endswith('A') else -np.ones(4)
        return self.wave_monitor.observe('binding',v)
    def similarity(self,a,b): return float(np.vdot(a,b).real)


def test_integrated_search_preserves_scope_results_and_reference():
    e=Engine(); i=SituationFHRRIndex(e,clock=lambda:10.)
    for task,sid,target in [('task','a','A'),('task','b','B'),('other','secret','A')]:
        i.put(IndexedSnapshot(task,sid,1.,'test',20.,'OBSERVED',{'target':target}))
    result=i.search('task','query',exact_snapshot_id='a')
    assert [r['snapshot'].snapshot_id for r in result]==['a','b']
    s=e.wave_monitor.snapshot()['reconstruction']
    assert s['counts']['reference_cases']==1 and s['counts']['partial_reference_hits']==1
    assert s['latest']['candidates']==2 and 'secret' not in json.dumps(s)
    assert not s['production_result_changed']
    def fail(*args,**kwargs): raise RuntimeError('experimental')
    e.wave_monitor.reconstruction.compare=fail
    assert i.search('task','query',exact_snapshot_id='a')==result
