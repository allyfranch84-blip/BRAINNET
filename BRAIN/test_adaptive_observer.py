import asyncio
import os
import threading
import time
import unittest
from unittest.mock import AsyncMock, Mock, patch
from types import SimpleNamespace
from adaptive_observer import AdaptiveObserver, configured_interval
from BRAINNET import BrainnetKernel

class Sensor:
 def __init__(self): self.calls=0
 def observe(self):self.calls+=1;return {'uia_available':False,'degraded':['uia_unavailable'],'window_changed':False}

class ObserverTests(unittest.TestCase):
 def test_interval_bounds(self):
  self.assertEqual(configured_interval('0'),5);self.assertEqual(configured_interval('1000'),300);self.assertEqual(configured_interval('nan'),30)
 def test_degraded_no_models_or_motor(self):
  sensor=Sensor();kernel=SimpleNamespace(vision=Mock(),bridge=Mock());o=AdaptiveObserver(kernel,sensor=sensor)
  with patch('adaptive_observer.user_idle_seconds',return_value=None):record=o.tick()
  self.assertIn('gpu',record['unknown_metrics']);self.assertIn('uia_unavailable',record['degraded']);self.assertFalse(record['capture_performed'])
  kernel.vision.assert_not_called();kernel.bridge.assert_not_called();self.assertNotIn('title',str(record))
 def test_privacy_retention_and_sensor_failure(self):
  sensor=Mock();sensor.observe.side_effect=RuntimeError('private content')
  o=AdaptiveObserver(None,sensor=sensor)
  with patch('adaptive_observer.user_idle_seconds',return_value=None):
   for _ in range(110):r=o.tick()
  self.assertEqual(len(o.records),100);self.assertIn('passive_observation_unavailable',r['degraded']);self.assertNotIn('private content',str(r))
 def test_resource_receipt_is_cached_and_minimal(self):
  sensor=Sensor();o=AdaptiveObserver(None,sensor=sensor,clock=lambda:123.0)
  self.assertIsNone(o.latest_resource_receipt())
  with patch('adaptive_observer.user_idle_seconds',return_value=None):record=o.tick()
  receipt=o.latest_resource_receipt()
  self.assertEqual(receipt,{'timestamp':123.0,'state':record['state']})
  receipt['state']='MUTATED'
  self.assertEqual(o.latest_resource_receipt()['state'],record['state'])
  self.assertEqual(sensor.calls,1)
 def test_activity_is_coalesced_and_rate_limited(self):
  o=AdaptiveObserver(None,sensor=Sensor(),clock=lambda:102.0)
  for _ in range(100):o.notify_activity()
  self.assertTrue(o._wake.is_set())
  with patch.object(o._stop,'wait',return_value=False) as wait:
   self.assertTrue(o._wait_for_observation(100.0));wait.assert_called_once_with(3.0)
  self.assertFalse(o._wake.is_set());self.assertEqual(o.sensor.calls,0)
 def test_periodic_fallback_and_stop(self):
  o=AdaptiveObserver(None,sensor=Sensor(),interval=30,clock=lambda:130.0)
  with patch.object(o._wake,'wait',return_value=False) as wait:
   self.assertTrue(o._wait_for_observation(100.0));wait.assert_called_once_with(30.0)
  self.assertTrue(o.stop());self.assertFalse(o._wait_for_observation(130.0))
 def test_task_signal_without_gui_and_no_payload(self):
  from BRAINNET import BrainnetBridge
  observer=Mock();bridge=SimpleNamespace(_kernel=SimpleNamespace(_adaptive_observer=observer),_window=None)
  BrainnetBridge._push_event(bridge,'aios:task',{'private':'never forwarded'})
  observer.notify_activity.assert_called_once_with()
  BrainnetBridge._push_event(bridge,'aios:stream',{'private':'never forwarded'})
  observer.notify_activity.assert_called_once_with()
 def test_worker_idempotent_and_restart(self):
  o=AdaptiveObserver(None,sensor=Sensor(),interval=5)
  self.assertTrue(o.start());self.assertFalse(o.start());self.assertTrue(o.stop());self.assertTrue(o.start());self.assertTrue(o.stop())
 def test_blocked_sensor_no_duplicate(self):
  entered=threading.Event();unblock=threading.Event()
  class Slow:
   def observe(self):entered.set();unblock.wait(2);return {}
  o=AdaptiveObserver(None,sensor=Slow());o.start();self.assertTrue(entered.wait(2));self.assertFalse(o.stop(timeout=.01));self.assertFalse(o.start());unblock.set();self.assertTrue(o.stop(timeout=3))

class KernelLifecycleTests(unittest.IsolatedAsyncioTestCase):
 def kernel(self, *, minimal=False):
  # Lifecycle-only fixture: __new__ intentionally skips real hardware,
  # database and service initialization. Mirror the current constructor's
  # lifecycle fields instead of weakening the production start/finally path.
  k=BrainnetKernel.__new__(BrainnetKernel)
  k.is_running=False;k.loop=None;k._adaptive_observer=None
  k.minimal_mode=minimal;k.perceptual_present=None
  k._runtime_telemetry=None if minimal else Mock(spec=['start','stop'])
  if k._runtime_telemetry is not None:k._runtime_telemetry.stop.return_value=True
  k.bridge=SimpleNamespace(start=AsyncMock(),stop=AsyncMock())
  async def watchdog():await asyncio.Event().wait()
  k._circadian_rem_watchdog=watchdog
  return k
 async def run_kernel(self,k):
  task=asyncio.create_task(k.start())
  self.addAsyncCleanup(self.stop_kernel_task,task)
  await asyncio.sleep(.05)
  if task.done():await task
  self.assertTrue(k.is_running)
  return task
 async def stop_kernel_task(self,task):
  # Retrieve startup exceptions and cancel a live kernel even when an
  # assertion fails, avoiding orphaned tasks and misleading follow-up errors.
  if not task.done():task.cancel()
  await asyncio.gather(task,return_exceptions=True)
 async def test_disabled_by_default_and_shutdown(self):
  k=self.kernel()
  with patch.dict(os.environ,{},clear=True):
   task=await self.run_kernel(k);self.assertIsNone(k._adaptive_observer);task.cancel()
   with self.assertRaises(asyncio.CancelledError):await task
   self.assertFalse(k.is_running)
   k.bridge.start.assert_awaited_once()
   k._runtime_telemetry.start.assert_called_once()
   k._runtime_telemetry.stop.assert_called_once()
 async def test_minimal_profile_observer_and_shutdown(self):
  k=self.kernel(minimal=True);observer=Mock();observer.stop.return_value=True
  with patch.dict(os.environ,{'BRAINNET_ADAPTIVE_OBSERVE':'1'},clear=True),patch('adaptive_observer.AdaptiveObserver',return_value=observer):
   task=await self.run_kernel(k)
   self.assertIsNone(k._runtime_telemetry)
   self.assertIs(k._adaptive_observer,observer)
   observer.start.assert_called_once()
   task.cancel()
   with self.assertRaises(asyncio.CancelledError):await task
   k.bridge.start.assert_awaited_once()
   k.bridge.stop.assert_awaited_once()
   observer.stop.assert_called_once()
   self.assertFalse(k.is_running)
 async def test_enabled_observe_and_shutdown(self):
  k=self.kernel();observer=Mock();observer.stop.return_value=True
  with patch.dict(os.environ,{'BRAINNET_ADAPTIVE_OBSERVE':'1'},clear=True),patch('adaptive_observer.AdaptiveObserver',return_value=observer):
   task=await self.run_kernel(k);self.assertIs(k._adaptive_observer,observer);observer.start.assert_called_once();task.cancel()
   with self.assertRaises(asyncio.CancelledError):await task
   observer.stop.assert_called_once()
 async def test_failed_observer_does_not_stop_kernel(self):
  k=self.kernel()
  with patch.dict(os.environ,{'BRAINNET_ADAPTIVE_OBSERVE':'1'},clear=True),patch('adaptive_observer.AdaptiveObserver',side_effect=RuntimeError('unavailable')):
   task=await self.run_kernel(k);self.assertTrue(k.is_running);task.cancel()
   with self.assertRaises(asyncio.CancelledError):await task
 async def test_worker_does_not_block_event_loop(self):
  k=self.kernel();entered=threading.Event();unblock=threading.Event()
  class Slow:
   def observe(self):entered.set();unblock.wait(2);return {}
  observer=AdaptiveObserver(k,sensor=Slow())
  with patch.dict(os.environ,{'BRAINNET_ADAPTIVE_OBSERVE':'1'},clear=True),patch('adaptive_observer.AdaptiveObserver',return_value=observer):
   task=await self.run_kernel(k)
   try:
    self.assertTrue(await asyncio.wait_for(asyncio.to_thread(entered.wait,1),2))
    marker=asyncio.Event();asyncio.get_running_loop().call_soon(marker.set);await asyncio.wait_for(marker.wait(),.3)
   finally:
    unblock.set()
    task.cancel()
    with self.assertRaises(asyncio.CancelledError):await task

if __name__=='__main__':unittest.main()
