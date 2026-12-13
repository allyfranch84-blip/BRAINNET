from threading import Event, Thread
from types import SimpleNamespace
import numpy as np
from wave_auxiliary_budget import WaveAuxiliaryBudget
from wave_concurrency import record_inference_intervals
from temporal_evidence import TemporalEvidence
from waves import WaveMonitor
from situation_fhrr_index import SituationFHRRIndex, IndexedSnapshot


def test_slice_and_exception_release():
    now=[1.]; gate=WaveAuxiliaryBudget(clock=lambda:now[0],task_reader=lambda:None)
    s=gate.session()
    def slow():now[0]+=.04;return 7
    assert s.run(slow)==7 and s.run(lambda:9) is None
    def broken():raise ValueError('probe')
    assert gate.session().run(broken) is None
    assert gate.session().run(lambda:9)==9
    assert gate.snapshot()['counts']['slice']==1 and gate.snapshot()['counts']['failed']==1


def test_pressure_and_task_deadline_do_not_cancel():
    ev=Event(); task=SimpleNamespace(cancellation_event=ev,deadline_monotonic=1.05)
    receipt={'state':'NORMAL'}
    gate=WaveAuxiliaryBudget(clock=lambda:1.,task_reader=lambda:task,receipt_reader=lambda:receipt)
    assert gate.session().run(lambda:1) is None and not ev.is_set()
    task.deadline_monotonic=2.;receipt['state']='CRITICAL'
    assert gate.session().run(lambda:1) is None and not ev.is_set()
    receipt['state']='NORMAL'; assert gate.session().run(lambda:1)==1
    ev.set();assert gate.session().run(lambda:1) is None
    assert gate.snapshot()['counts']['task_margin']==2 and gate.snapshot()['counts']['pressure']==1


def test_concurrent_probe_never_waits():
    gate=WaveAuxiliaryBudget(task_reader=lambda:None); entered=Event(); release=Event()
    def work():entered.set();assert release.wait(2.)
    t=Thread(target=lambda:gate.session().run(work));t.start()
    try:
        assert entered.wait(2.)
        assert gate.session().run(lambda:1) is None
        assert gate.snapshot()['counts']['busy']==1
    finally:release.set();t.join(2.)
    assert not t.is_alive()


def test_pressure_preserves_search_and_skips_optional_work():
    class Engine:
        dim=4
        def __init__(self):self.wave_monitor=WaveMonitor(clock=lambda:10.)
        def text_to_hypervector(self,text):return np.ones(4,dtype=np.complex64)
        def similarity(self,a,b):return np.vdot(a,b).real
    e=Engine();i=SituationFHRRIndex(e,clock=lambda:10.)
    for sid in ('a','b'):i.put(IndexedSnapshot('task',sid,1.,'test',20.,'OBSERVED',{'target':sid}))
    baseline=i.search('task','query')
    e.wave_monitor.auxiliary.receipt_reader=lambda:{'state':'HIGH_LOAD'}
    before=e.wave_monitor.reconstruction.snapshot()['counts']['evaluated']
    assert i.search('task','query')==baseline
    assert e.wave_monitor.reconstruction.snapshot()['counts']['evaluated']==before
    assert e.wave_monitor.snapshot()['auxiliary_budget']['counts']['pressure']>=4


def test_terminal_inference_intervals_no_payload():
    b=TemporalEvidence(clock=lambda:20.)
    owner=SimpleNamespace(vsa=SimpleNamespace(wave_monitor=SimpleNamespace(temporal=b)))
    budget=SimpleNamespace(snapshot=lambda:{'operations':{
        'secret1':{'kind':'inference','status':'REMOTE_UNCONFIRMED','started':12.,'elapsed_s':2.,'prompt':'secret'},
        'secret2':{'kind':'inference','status':'FINISHED','started':10.,'elapsed_s':2.},
        'secret3':{'kind':'inference','status':'RUNNING','started':15.}}})
    record_inference_intervals(owner,budget)
    r=b.snapshot()
    assert r['channels']['host_inference']['accepted']==2
    assert r['history']['host_inference'][-1]['status']=='PARTIAL'
    assert r['concurrency']['groups']['inference']['covered_ms']==4000
    assert 'secret' not in repr(r)



def test_minimal_resource_receipt_without_observer_blocks_optional_work(monkeypatch):
    import workspace_runtime
    from wave_auxiliary_budget import resource_receipt
    import sys
    now=[10.]
    readings=[]
    ram=[512*1024*1024]
    def virtual():
        readings.append(1)
        return SimpleNamespace(available=ram[0])
    monkeypatch.setitem(sys.modules,'psutil',SimpleNamespace(virtual_memory=virtual))
    # Inject the same clock for sampling only; no physical measurement.
    original=workspace_runtime.auxiliary_resource_receipt
    monkeypatch.setattr(workspace_runtime,'auxiliary_resource_receipt',
        lambda k:original(k,clock=lambda:now[0]))
    kernel=SimpleNamespace(_adaptive_observer=None)
    gate=WaveAuxiliaryBudget(clock=lambda:now[0],task_reader=lambda:None,
                            receipt_reader=lambda:resource_receipt(kernel))
    assert gate.session().run(lambda:1) is None
    assert gate.session().run(lambda:2) is None
    assert len(readings)==1
    assert resource_receipt(kernel)['state']=='CRITICAL'
    assert resource_receipt(kernel)['cpu_pct'] is None
    now[0]+=2
    ram[0]=4096*1024*1024
    assert resource_receipt(kernel)['state']=='UNKNOWN'
    assert gate.session().run(lambda:3)==3
    kernel._last_on_demand_cpu=(now[0],91.)
    assert gate.session().run(lambda:4) is None
    now[0]+=11
    assert resource_receipt(kernel)['state']=='UNKNOWN'
    assert gate.snapshot()['counts']['pressure']==3


def test_existing_observer_pressure_cannot_be_overridden(monkeypatch):
    from wave_auxiliary_budget import resource_receipt
    import workspace_runtime
    def forbidden(*a,**k):raise AssertionError('no duplicate collection under observer veto')
    monkeypatch.setattr(workspace_runtime,'auxiliary_resource_receipt',forbidden)
    receipt={'state':'HIGH_LOAD','timestamp':1.}
    kernel=SimpleNamespace(_adaptive_observer=SimpleNamespace(latest_resource_receipt=lambda:receipt))
    assert resource_receipt(kernel)==receipt
