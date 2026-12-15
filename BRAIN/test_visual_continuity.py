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
