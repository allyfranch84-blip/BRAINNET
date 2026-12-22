import time
import unittest
from PIL import Image
from visual_continuity import ContinuousVision


class TestContinuity(unittest.TestCase):
    def start(self, observer, **extra):
        args = dict(rect=(0, 0, 64, 64), capture=lambda r: Image.new('RGB', (64, 64)),
                    valid=lambda: True, seconds=1, fps=30, authorized=True)
        return observer.start(**{**args, **extra})

    def test_authorization(self):
        with self.assertRaises(PermissionError):
            self.start(ContinuousVision(), authorized=False)

    def test_bounds(self):
        with self.assertRaises(ValueError):
            self.start(ContinuousVision(), fps=121)

    def test_continuity_and_change(self):
        observer = ContinuousVision()
        counter = iter(range(1000))
        self.start(observer, capture=lambda r: Image.new('RGB', (64, 64), (next(counter)%256, 0, 0)))
        observer._thread.join(2)
        result = observer.snapshot()
        self.assertEqual(result['status'], 'COMPLETED')
        self.assertGreater(result['frames'], 2)
        self.assertEqual(result['changed_samples'], result['frames']-1)
        self.assertFalse(result['semantic_verified'])

    def test_revocation(self):
        observer = ContinuousVision()
        self.start(observer)
        observer.stop()
        observer._thread.join(2)
        self.assertEqual(observer.snapshot()['status'], 'STOPPED')
        self.assertFalse(observer._thread.is_alive())

    def test_scope_change(self):
        observer = ContinuousVision()
        checks = iter((True, False))
        self.start(observer, valid=lambda: next(checks))
        observer._thread.join(2)
        self.assertEqual(observer.snapshot()['status'], 'TARGET_CHANGED')
        self.assertEqual(observer.snapshot()['frames'], 0)

    def test_no_parallel_session(self):
        observer = ContinuousVision()
        self.start(observer)
        self.assertEqual(self.start(observer)['status'], 'BUSY')
        observer.stop()
        observer._thread.join(2)

    def test_automatic_is_bounded_rate_and_stoppable(self):
        observer=ContinuousVision()
        self.start(observer,seconds=None,fps=2,automatic=True,busy=lambda:True)
        deadline=time.monotonic()+2
        while observer.snapshot()['status']=='STARTING' and time.monotonic()<deadline:
            time.sleep(.01)
        state=observer.snapshot()
        self.assertEqual(state['status'],'SAMPLING')
        self.assertTrue(state['automatic'])
        self.assertLessEqual(state['target_fps'],.5)
        self.assertEqual(state['llm_calls'],0)
        self.assertTrue(observer.close())
        self.assertEqual(observer.snapshot()['status'],'STOPPED')

    def test_unbounded_manual_and_fast_automatic_refused(self):
        for args in ({'seconds':None},{'seconds':None,'fps':60,'automatic':True}):
            with self.assertRaises(ValueError):self.start(ContinuousVision(),**args)



def test_existing_continuous_worker_publishes_metadata_to_shared_waves():
    from types import SimpleNamespace
    from temporal_evidence import TemporalEvidence
    temporal=TemporalEvidence()
    engine=SimpleNamespace(wave_monitor=SimpleNamespace(temporal=temporal))
    observer=ContinuousVision(engine)
    args=dict(rect=(0,0,64,64),capture=lambda r:Image.new('RGB',(64,64)),
              valid=lambda:True,seconds=2,fps=30,authorized=True)
    start=time.monotonic()
    observer.start(**args)
    try:
        end=start+1.5
        while time.monotonic()<end and temporal.snapshot()['channels']['visual_peripheral']['accepted']<2:
            time.sleep(.01)
        s=temporal.snapshot()
        assert s['channels']['visual_peripheral']['accepted']>=2
        assert s['channels']['visual_peripheral']['status']=='STABLE'
        assert s['channels']['visual_roi']['accepted']==0
        assert s['channels']['visual_peripheral']['metrics']=={}
        assert s['concurrency']['groups']['perception']['intervals']>=2
    finally:
        observer.close()
    assert temporal.snapshot()['channels']['visual_peripheral']['status']=='CANCELLED'


def test_rejected_capture_does_not_publish_good_peripheral_evidence():
    from types import SimpleNamespace
    from temporal_evidence import TemporalEvidence
    temporal=TemporalEvidence()
    observer=ContinuousVision(SimpleNamespace(wave_monitor=SimpleNamespace(temporal=temporal)))
    checks=iter((True,False))
    observer.start(rect=(0,0,64,64),capture=lambda r:Image.new('RGB',(64,64)),
                   valid=lambda:next(checks),seconds=1,fps=30,authorized=True)
    observer._thread.join(2)
    s=temporal.snapshot()
    assert s['channels']['visual_peripheral']['status']=='CONTEXT_CHANGED'
    assert all(e['status']=='CONTEXT_CHANGED' for e in s['history']['visual_peripheral'])
    assert observer.snapshot()['frames']==0


def test_preview_focus_tracks_pixels_and_scopes_recent_search():
    import cv2
    import numpy as np
    from visual_attention import _preview_analysis
    screen=dict(left=-800,top=0,width=800,height=480)
    image=np.zeros((480,800,4),dtype=np.uint8)
    old,focus,shapes,_=_preview_analysis(image,None,screen,None)
    assert focus is None and not shapes
    cv2.rectangle(image,(550,100),(710,260),(0,200,255,255),-1)
    current,focus,shapes,edges=_preview_analysis(image,old,screen,(30,40,100,130))
    assert focus['reason']=='change' and focus['x']>.65 and edges.any()
    assert any(s['kind']=='square' and len(s['outline'])==4 for s in shapes)
    _,focus,_,_=_preview_analysis(image,current,screen,(-700,100,-500,140))
    assert (focus['reason'],focus['x'],focus['y'])==('search',.25,.25)


def test_preview_explicit_single_session_and_no_cross_monitor_frames(monkeypatch):
    import sys
    import numpy as np
    import visual_attention as va
    from types import SimpleNamespace
    from unittest.mock import MagicMock
    from base64 import b64decode
    from io import BytesIO
    screen=dict(number=1,left=0,top=0,width=1280,height=720)
    devices=[screen]
    monkeypatch.setattr(va,'preview_displays',lambda:list(devices))
    monkeypatch.delenv('BRAINNET_VISUAL_YOLOX_ONNX',raising=False)
    camera=MagicMock()
    camera.__enter__.return_value.grab.return_value=np.zeros((720,1280,4),dtype=np.uint8)
    monkeypatch.setitem(sys.modules,'mss',SimpleNamespace(mss=lambda:camera))
    preview=va.VisualAttentionManager(None).preview
    assert preview.start(screen,480)['status']=='DENIED'
    assert preview.start(screen,1080,authorized=True)['status']=='INVALID_SIZE'
    assert preview.start(screen,360,authorized=True)['status']=='INVALID_SIZE'
    key=preview.start(screen,480,authorized=True)['key']
    try:
        assert preview.start(screen,480,authorized=True)['status']=='BUSY'
        assert preview.read('different',0)['status']=='STOPPED'
        frame=preview.read(key,0)
        assert frame['status']=='FRAME' and not frame['action_authorized']
        assert Image.open(BytesIO(b64decode(frame['image']))).size==(853,480)
        devices.clear()
        for _ in range(4):
            frame=preview.read(key,frame['seq'])
            if frame['status']=='TARGET_CHANGED':break
        assert frame['status']=='TARGET_CHANGED' and 'image' not in frame
    finally:
        preview.stop(key)
    assert preview.latest is None and preview.read(key,0)['status']=='STOPPED'


def test_preview_bridge_binds_shell_and_monitor(monkeypatch):
    import ast
    from pathlib import Path
    from types import SimpleNamespace
    from unittest.mock import Mock
    import visual_attention
    tree=ast.parse(Path(__file__).with_name('BRAINNET.py').read_text(encoding='utf-8-sig'))
    cls=next(n for n in tree.body if isinstance(n,ast.ClassDef) and n.name=='BrainnetBridge')
    fn=next(n for n in cls.body if isinstance(n,ast.FunctionDef) and n.name=='vision_preview')
    ns={}
    exec(compile(ast.Module(body=[fn],type_ignores=[]),'preview_bridge','exec'),ns)
    screen=dict(number=2,left=-1600,top=0,width=1600,height=900)
    monkeypatch.setattr(visual_attention,'preview_displays',lambda:[screen])
    manager=Mock()
    manager.preview.start.return_value={'status':'STARTING'}
    bridge=SimpleNamespace(_kernel=SimpleNamespace(get_foveal_attention=lambda:manager),
                           _window=Mock(),_preview_origin='http://127.0.0.1:5198')
    call=ns['vision_preview']
    bridge._window.get_current_url.return_value='https://example.org/'
    assert call(bridge,'start',None,screen,720,0,True)['status']=='DENIED'
    bridge._window.get_current_url.return_value=bridge._preview_origin+'/'
    assert call(bridge,'list')['monitors']==[screen]
    assert call(bridge,'start',None,screen,720,0,False)['status']=='DENIED'
    assert call(bridge,'start',None,dict(screen,left=0),720,0,True)['status']=='TARGET_CHANGED'
    manager.preview.start.assert_not_called()
    assert call(bridge,'start',None,screen,720,0,True)['status']=='STARTING'
    manager.preview.start.assert_called_once_with(screen,720,authorized=True)
