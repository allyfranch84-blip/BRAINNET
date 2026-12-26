from types import SimpleNamespace
from threading import Event
from PIL import Image,ImageDraw
from hyperdimensional import FHRRHyperdimensionalEngine
from genesis_scene import SceneAccumulator,associate,current_scene,planner_hint,render_scene
from visual_continuity import ContinuousVision
import time

def shape(box,kind='square'):return {'kind':kind,'box':box}
def update(acc,rows,t):return acc.update({'shape_candidates':rows},{'status':'DISABLED'},t)

def test_tracking_and_hypervector_consumed_without_identity_claim():
    engine=FHRRHyperdimensionalEngine(dimension=256)
    acc=SceneAccumulator(engine)
    a=update(acc,[shape([.1,.1,.3,.3])],1)
    b=update(acc,[shape([.15,.1,.35,.3])],2)
    assert a['fhrr_bytes']==256*8 and b['fhrr_similarity'] is not None
    assert a['candidates'][0]['track']==b['candidates'][0]['track']
    assert b['tracked']==1 and b['candidates'][0]['displacement']>0
    assert not b['identity_verified'] and not b['memory_written']
    c=update(acc,[shape([.15,.1,.35,.3])],20)
    assert c['tracked']==0 and c['fhrr_similarity'] is None

def test_ambiguity_no_track_reuse():
    acc=SceneAccumulator()
    update(acc,[shape([.1,.1,.3,.3]),shape([.11,.1,.31,.3])],1)
    b=update(acc,[shape([.12,.1,.32,.3])],2)
    assert b['tracked']==0 and b['unassociated_previous']==2

def test_worker_scene_is_real_consumer_and_scoped():
    worker=ContinuousVision(FHRRHyperdimensionalEngine(dimension=256))
    frame=Image.new('RGB',(320,240),'white')
    ImageDraw.Draw(frame).rectangle((60,60,140,140),outline='black',width=3)
    rect=(0,0,320,240)
    worker.start(rect=rect,capture=lambda r:frame.copy(),valid=lambda:True,seconds=None,
        fps=2,authorized=True,automatic=True,monitor=1)
    try:
        end=time.monotonic()+5
        while time.monotonic()<end and not worker.snapshot().get('scene'):time.sleep(.02)
        s=worker.snapshot()
        assert s['scene'] and any(r['kind']=='square' for r in s['scene']['candidates'])
        snap={'channels':{'spatial':{'status':'OBSERVED','value':{'monitors':[{'device':'DISPLAY1','rect':rect}]}}}}
        k=SimpleNamespace(visual_attention=SimpleNamespace(_continuous_vision=worker,allow_capture=True),
            perceptual_present=SimpleNamespace(snapshot=lambda:snap))
        r=current_scene(k,number=1)
        assert r['status']=='OBSERVED_SAMPLE' and planner_hint(k)['candidate_count']>0
        assert 'quadrado' in render_scene(r)
        assert current_scene(k,number=2)['status']=='SCOPE_MISMATCH'
        assert current_scene(k,clock=lambda:s['observed_at']+10)['status']=='STALE'
        k.visual_attention.allow_capture=False
        assert current_scene(k)['status']=='UNAVAILABLE'
    finally:assert worker.close()

def test_new_pixels_invalidate_old_semantic_scene():
    rect=(0,0,320,240)
    state={'status':'SAMPLING','monitor':1,'rect':rect,'observed_at':5,'last_change_at':5,
           'frames':4,'changed_samples':1,'scene':{'observed_at':4,'candidates':[shape([.1,.1,.2,.2])]}}
    k=SimpleNamespace(visual_attention=SimpleNamespace(allow_capture=True,_continuous_vision=SimpleNamespace(snapshot=lambda:state)),
        perceptual_present=SimpleNamespace(snapshot=lambda:{'channels':{'spatial':{'status':'OBSERVED','value':{'monitors':[{'device':'DISPLAY1','rect':rect}]}}}}))
    assert current_scene(k,clock=lambda:5)['scene'] is None


def test_detector_candidate_enters_same_temporal_and_fhrr_path():
    acc=SceneAccumulator(FHRRHyperdimensionalEngine(dimension=256))
    a=acc.update({'shape_candidates':[]},{'status':'CANDIDATES','model_calls':1,'candidates':[{'label':'dog','box':[.1,.1,.3,.3]}]},1)
    b=acc.update({'shape_candidates':[]},{'status':'CANDIDATES','model_calls':1,'candidates':[{'label':'dog','box':[.12,.1,.32,.3]}]},2)
    assert b['candidates'][0]['source']=='YOLOX' and b['tracked']==1
    assert a['fhrr_bytes'] and b['fhrr_similarity'] is not None
    assert b['semantic_verified'] is False



def test_planner_hint_reuses_temporal_receipts_without_observation_or_full_snapshot(monkeypatch):
    from temporal_evidence import TemporalEvidence
    b=TemporalEvidence(clock=lambda:10.)
    b.publish('audio_output','OBSERVED',9.7,9.9,metrics={'rms':.4})
    b.publish('visual_peripheral','BASELINE',9.7,9.8)
    def forbidden(*a,**k):
        raise AssertionError('no full temporal snapshot or sensor start')
    monkeypatch.setattr(b,'snapshot',forbidden)
    k=SimpleNamespace(vsa=SimpleNamespace(wave_monitor=SimpleNamespace(temporal=b)),
        get_foveal_attention=forbidden)
    r=planner_hint(k)
    assert r['status']=='UNAVAILABLE' and not r['scene_current']
    assert r['temporal_receipts']['channels']['audio_output']['status']=='OBSERVED'
    assert r['temporal_receipts']['channels']['visual_peripheral']['status']=='BASELINE'
    assert not r['temporal_receipts']['semantic_verified']
    assert not r['action_authorized']


def test_busy_foreground_retains_light_geometry_without_neural_detector(monkeypatch):
    import visual_object_detector
    worker=ContinuousVision(FHRRHyperdimensionalEngine(dimension=256))
    frame=Image.new('RGB',(320,240),'white')
    ImageDraw.Draw(frame).rectangle((60,60,140,140),outline='black',width=3)
    def forbidden(*a,**k):
        raise AssertionError('busy worker must never dispatch the detector')
    monkeypatch.setattr(visual_object_detector,'detect_configured',forbidden)
    worker.start(rect=(0,0,320,240),capture=lambda r:frame.copy(),valid=lambda:True,
        seconds=None,fps=6,authorized=True,automatic=True,monitor=1,busy=lambda:True)
    try:
        end=time.monotonic()+4
        while time.monotonic()<end and not worker.snapshot().get('scene'):time.sleep(.02)
        snap=worker.snapshot()
        assert snap['scene']['detector_status']=='FOREGROUND_DEFERRED'
        assert any(r['kind']=='square' for r in snap['scene']['candidates'])
        assert snap['target_fps']<=.5 and snap['llm_calls']==0
    finally:assert worker.close()
