import numpy as np
from visual_attention import PreviewStreamGate
from native_thinking import ContentBatcher
from conversation_policy import inference_residency_policy

def test_preview_static_frames_drop_redundant_work_and_keep_heartbeat():
    gate=PreviewStreamGate()
    frame=np.zeros((60,80,4),dtype=np.uint8)
    signature=gate.signature(frame)
    admitted=[gate.admit(signature,('initial',),i*.04) for i in range(100)]
    assert admitted[0] and 12<=sum(admitted)<=18
    assert gate.summary()['duplicate_skipped']==100-sum(admitted)
    assert gate.interval()==.1
    # Even one changed pixel triggers processing; guidance changes too.
    frame[1,1,0]=1
    assert gate.admit(gate.signature(frame),('initial',),4.0)
    assert gate.changed and gate.interval()==.04
    assert gate.admit(gate.signature(frame),('revised',),4.04)
    assert gate.interval(focal=True)==.04

def test_preview_dynamic_never_drops_changes_and_focal_has_full_rate():
    gate=PreviewStreamGate()
    for i in range(100):
        assert gate.admit(i,('region',),i*.04)
    assert gate.summary()['duplicate_skipped']==0
    for i in range(100,150):
        assert gate.admit(99,('region',),i*.04,force=True)
        assert gate.interval(focal=True)==.04
    assert gate.interval(economy=True,focal=True)==.2

def test_preview_unknown_signature_never_suppresses():
    gate=PreviewStreamGate()
    assert gate.admit(None, None, 0)
    assert gate.admit(None, None, .01)

def test_visible_text_batcher_first_token_immediate_and_terminal_flush_exact():
    now=[0.]
    batcher=ContentBatcher(clock=lambda:now[0])
    fragments=['O ','cursor ','chegou ','ao ','alvo.']
    result=[]
    for i,f in enumerate(fragments):
        now[0]=i*.04
        result.append(batcher.feed(f))
    result.append(batcher.feed(force=True))
    assert result[0]=='O '
    assert ''.join(result)==''.join(fragments)
    assert sum(bool(x) for x in result)<len(fragments)
    assert batcher.feed(force=True)==''

def test_low_ram_keepalive_only_automatic_minimal_and_fresh():
    opts={'automatic':True,'minimal':True,'clock':lambda:10.}
    low={'state':'NORMAL','timestamp':10.,'metrics':{'ram_available_mb':2048}}
    assert inference_residency_policy(low,**opts)['keep_alive']==0
    assert inference_residency_policy(low,**opts)['reason']=='LOW_RAM_HEADROOM'
    assert inference_residency_policy(low,**{**opts,'automatic':False})['keep_alive']==120
    assert inference_residency_policy(low,**{**opts,'minimal':False})['keep_alive']==120
    assert inference_residency_policy(low,**{**opts,'clock':lambda:30.})['keep_alive']==120
    assert inference_residency_policy({'state':'NORMAL','timestamp':10.,'metrics':{'ram_available_mb':4096}},**opts)['keep_alive']==120

def test_live_preview_producer_skips_idle_encoding_but_publishes_new_capture(monkeypatch):
    import io, sys, time, threading
    from types import SimpleNamespace as NS
    from unittest.mock import Mock
    from PIL import Image
    import visual_attention as va
    display=dict(number=1,left=0,top=0,width=80,height=60)
    class Camera:
        calls=0
        def __enter__(self):return self
        def __exit__(self,*args):pass
        def grab(self,rect):
            self.calls+=1
            raw=np.zeros((60,80,4),dtype=np.uint8)
            if self.calls>=9:raw[1,1,0]=100
            return raw
    camera=Camera()
    p=va.LivePreview(NS(allow_capture=True,_last_foveal_sample=None,
                        _continuous_vision=NS(mode='economy'),clock=time.monotonic))
    p.session='stream';p.until=time.monotonic()+3;p.show_edges=False
    # Economy mode isolates real preview encode path from object detection.
    # Mock the screenshot source and native CV conversion only.
    p.manager._continuous_vision.mode='normal'
    def encode(ext,array,options):
        buf=io.BytesIO();Image.fromarray(array).save(buf,'JPEG')
        return True,buf.getvalue()
    enc=Mock(side_effect=encode)
    cv=NS(COLOR_BGRA2BGR=1,COLOR_BGRA2RGB=2,IMWRITE_JPEG_QUALITY=3,
          cvtColor=lambda a,k:a[:,:,:3],resize=lambda a,*args,**kw:a,imencode=enc)
    monkeypatch.setitem(sys.modules,'cv2',cv)
    monkeypatch.setitem(sys.modules,'mss',NS(mss=lambda:camera))
    monkeypatch.setitem(sys.modules,'visual_object_detector',NS(
        detect_configured=lambda *args,**kw:{'status':'EMPTY','candidates':[]}))
    monkeypatch.setattr(va,'_capture_backend',lambda:'mss')
    monkeypatch.setattr(va,'preview_displays',lambda:[display])
    monkeypatch.setattr(va,'_preview_analysis',lambda *args:(np.zeros((18,32),dtype=np.uint8),None,[],None))
    worker=threading.Thread(target=p._run,args=('stream',display,60))
    worker.start()
    try:
        with p.condition:
            assert p.condition.wait_for(lambda:p.latest and p.latest.get('status')=='FRAME'
                and p.latest['stream']['captured']>=9,2.5)
            row=p.latest
            assert row['stream']['duplicate_skipped']>0 and row['stream']['changed']
            assert enc.call_count<camera.calls
            assert p.describe('stream',row['seq'],row['revision']) is not None
            assert row['action_authorized'] is False
    finally:p.stop();worker.join(3)
    assert not worker.is_alive()
