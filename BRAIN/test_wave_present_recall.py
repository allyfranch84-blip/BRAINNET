import hashlib
import numpy as np
from wave_scope import task_scope
from wave_present_recall import PresentRecall
from waves import WaveMonitor
from situation_fhrr_index import SituationFHRRIndex, IndexedSnapshot


def present(app='paint.exe', now=10.):
    return {'at':now,'focus_state':'OBSERVED','foreground':3,
            'external_foreground':{'hwnd':3,'owned':False,'minimized':False,'app':app,'title':'private title'},
            'channels':{k:{'status':'OBSERVED','started':now-.1,'ended':now} for k in ('spatial','windows')}}


class Engine:
    dim=256
    def __init__(self):self.wave_monitor=WaveMonitor(clock=lambda:10.)
    def generate_vector(self,label):
        seed=int.from_bytes(hashlib.sha256(label.encode()).digest()[:8],'little')
        return np.exp(1j*np.random.default_rng(seed).uniform(-np.pi,np.pi,self.dim)).astype(np.complex64)
    def text_to_hypervector(self,text):return np.ones(self.dim,dtype=np.complex64)
    def similarity(self,q,v):return float(np.vdot(q,v).real/self.dim)


def test_fresh_and_task_isolation():
    r=PresentRecall(clock=lambda:10.)
    assert r.capture(lambda:present(),'a') is None
    token=task_scope.set('a')
    try:
        a=r.capture(lambda:present(),'a')
        assert len(a)==32 and a==r.capture(lambda:present('PAINT.EXE'),'a')
        assert r.capture(lambda:present(),'b') is None
        assert r.capture(lambda:present(now=9.),'a') is None
        s=present();s['channels']['windows']['status']='STALE'
        assert r.capture(lambda:s,'a') is None
        s=present();s['external_foreground']['owned']=True
        assert r.capture(lambda:s,'a') is None
    finally:task_scope.reset(token)


def test_context_changes_shadow_not_production():
    e=Engine();s=[present('other.exe')];i=SituationFHRRIndex(e,clock=lambda:10.,present_reader=lambda:s[0])
    token=task_scope.set('task')
    try:
        i.put(IndexedSnapshot('task','a',1.,'test',20.,'OBSERVED',{'state':'start'}))
        s[0]=present()
        i.put(IndexedSnapshot('task','b',2.,'test',20.,'OBSERVED',{'state':'next'}))
        rows=i.search('task','state')
        assert [x['snapshot'].snapshot_id for x in rows]==['a','b']
        r=e.wave_monitor.snapshot()['present_recall']
        assert r['latest']['same_application']==1 and r['latest']['top_changed']
        assert not r['production_result_changed'] and 'paint.exe' not in repr(r) and 'private title' not in repr(r)
        assert all('application' not in x['snapshot'].fields for x in rows)
    finally:task_scope.reset(token)


def test_stale_and_changed_context_not_used():
    r=PresentRecall(clock=lambda:10.);e=Engine();token=task_scope.set('a')
    try:
        a=r.capture(lambda:present(),'a');b=r.capture(lambda:present('other.exe'),'a')
        states=iter([present(),present('other.exe')])
        r.compare(lambda:next(states),'a',e,[1.,.99],[b,a])
        assert r.snapshot()['counts']['context_changed']==1 and r.snapshot()['latest'] is None
        r.compare(lambda:present(now=8.),'a',e,[1.,.99],[b,a])
        assert r.snapshot()['counts']['unavailable']==1
    finally:task_scope.reset(token)


def test_eviction_replacement_and_pressure():
    e=Engine();s=[present()];i=SituationFHRRIndex(e,clock=lambda:10.,max_bytes=e.dim*8,present_reader=lambda:s[0])
    token=task_scope.set('task')
    try:
        def put(sid):i.put(IndexedSnapshot('task',sid,1.,'test',20.,'OBSERVED',{'state':'start'}))
        put('a');assert len(i._present_anchors)==1
        put('b');assert set(i._present_anchors)=={('task','b')}
        e.wave_monitor.auxiliary.receipt_reader=lambda:{'state':'HIGH_LOAD'}
        put('b');assert not i._present_anchors
        assert i.search('task','state')[0]['snapshot'].snapshot_id=='b'
    finally:task_scope.reset(token)


def test_no_implicit_scope_or_new_capture():
    e=Engine();calls=[];i=SituationFHRRIndex(e,clock=lambda:10.,present_reader=lambda:calls.append(1) or present())
    for sid in ('a','b'):
        i.put(IndexedSnapshot('task',sid,1.,'test',20.,'OBSERVED',{'state':'start'}))
    assert len(i.search('task','state'))==2 and calls==[] and not i._present_anchors
