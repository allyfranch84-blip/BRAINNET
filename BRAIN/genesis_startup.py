"""Startup of the existing peripheral worker; no model or independent scheduler."""
import asyncio
import logging
import os
from foveal_readout import monitor_rect

logger=logging.getLogger('BRAINNET_Genesis')

def resume_automatic(kernel):
    """Explicit local command restarts the same bounded automatic mode."""
    if not kernel.is_running:return {'status':'UNAVAILABLE'}
    present=kernel.perceptual_present
    rect=monitor_rect(present.snapshot(),1) if present is not None else None
    if rect is None:return {'status':'MONITOR_UNAVAILABLE'}
    manager=kernel.get_foveal_attention()
    if manager.allow_capture is not True:return {'status':'AUTHORIZATION_REQUIRED'}
    capture=getattr(kernel.vision,'capture_screen_region',None)
    if not callable(capture):return {'status':'UNAVAILABLE'}
    worker=manager.continuous_vision()
    if worker.snapshot().get('status') in ('STARTING','SAMPLING'):return {'status':'BUSY'}
    cancel=kernel._genesis_cancel
    cancel.clear()
    def valid():
        return (kernel.is_running and not cancel.is_set() and manager.allow_capture is True
            and kernel.perceptual_present is present and monitor_rect(present.snapshot(),1)==rect)
    def busy():
        with kernel._runtime_task_lock:return bool(kernel._runtime_tasks)
    if not valid():return {'status':'CONTEXT_CHANGED'}
    try:
        result=worker.start(rect=rect,capture=capture,valid=valid,seconds=None,fps=2,
            authorized=True,automatic=True,busy=busy,monitor=1)
    except ValueError:return {'status':'INVALID_CAPTURE_BUDGET'}
    kernel._genesis_startup_status=result['status']
    return result

async def start_automatic(kernel, *, wait_seconds=30, poll_seconds=.25):
    if os.getenv('BRAINNET_GENESIS_AUTOSTART','0')!='1':
        kernel._genesis_startup_status='DISABLED'
        return
    cancel=kernel._genesis_cancel
    kernel._genesis_startup_status='WAITING_FOR_MONITOR'
    deadline=asyncio.get_running_loop().time()+wait_seconds
    try:
        while kernel.is_running and not cancel.is_set() and asyncio.get_running_loop().time()<deadline:
            present=kernel.perceptual_present
            rect=monitor_rect(present.snapshot(),1) if present is not None else None
            if rect is not None:
                manager=kernel.get_foveal_attention()
                capture=getattr(kernel.vision,'capture_screen_region',None)
                if manager.allow_capture is not True or not callable(capture):
                    kernel._genesis_startup_status='AUTHORIZATION_REQUIRED'
                    return
                def valid():
                    return (kernel.is_running and not cancel.is_set() and manager.allow_capture is True
                            and kernel.perceptual_present is present
                            and monitor_rect(present.snapshot(),1)==rect)
                def busy():
                    with kernel._runtime_task_lock:
                        return bool(kernel._runtime_tasks)
                if not valid():break
                result=manager.continuous_vision().start(rect=rect,capture=capture,valid=valid,
                         seconds=None,fps=2,authorized=True,automatic=True,busy=busy,monitor=1)
                kernel._genesis_startup_status=result['status']
                logger.info('[GENESIS] monitor=1 auto=true status=%s max_fps=2',result['status'])
                return
            await asyncio.sleep(poll_seconds)
        kernel._genesis_startup_status='STOPPED' if cancel.is_set() or not kernel.is_running else 'MONITOR_UNAVAILABLE'
    except asyncio.CancelledError:
        raise
    except Exception as exc:
        kernel._genesis_startup_status='UNAVAILABLE'
        logger.warning('[GENESIS] startup failed: %s',type(exc).__name__)
