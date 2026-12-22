import asyncio
from threading import Event,RLock
from types import SimpleNamespace
from unittest.mock import Mock
from genesis_startup import start_automatic
from visual_continuity_command import command

def kernel(allowed=True):
    snapshot={'channels':{'spatial':{'status':'OBSERVED','value':{'monitors':[{'device':'DISPLAY1','rect':(0,0,64,64)}]}}}}
    worker=Mock()
    worker.start.return_value={'status':'STARTING'}
    manager=SimpleNamespace(allow_capture=allowed,continuous_vision=lambda:worker,_continuous_vision=None)
    k=SimpleNamespace(is_running=True,_genesis_cancel=Event(),perceptual_present=SimpleNamespace(snapshot=lambda:snapshot),
        get_foveal_attention=lambda:manager,vision=SimpleNamespace(capture_screen_region=Mock()),
        _runtime_task_lock=RLock(),_runtime_tasks={},visual_attention=manager)
    return k,worker

def test_startup_automatic_monitor_one_without_user_command(monkeypatch):
    monkeypatch.delenv('BRAINNET_GENESIS_AUTOSTART',raising=False)
    k,w=kernel()
    asyncio.run(start_automatic(k))
    args=w.start.call_args.kwargs
    assert args['rect']==(0,0,64,64) and args['seconds'] is None and args['fps']==6
    assert args['authorized'] and args['automatic'] and args['valid']()
    k._runtime_tasks['active']=object()
    assert args['busy']()
    k._genesis_cancel.set()
    assert not args['valid']()

def test_startup_opt_out_and_capture_denied(monkeypatch):
    for enabled,allowed,status in [('0',True,'DISABLED'),('1',False,'AUTHORIZATION_REQUIRED')]:
        monkeypatch.setenv('BRAINNET_GENESIS_AUTOSTART',enabled)
        k,w=kernel(allowed)
        asyncio.run(start_automatic(k))
        w.start.assert_not_called()
        assert k._genesis_startup_status==status

def test_missing_monitor_and_cancel_before_start(monkeypatch):
    monkeypatch.setenv('BRAINNET_GENESIS_AUTOSTART','1')
    k,w=kernel()
    k.perceptual_present=None
    asyncio.run(start_automatic(k,wait_seconds=.01,poll_seconds=.001))
    assert k._genesis_startup_status=='MONITOR_UNAVAILABLE'
    w.start.assert_not_called()
    k,w=kernel()
    command(SimpleNamespace(_kernel=k),'/visao continua parar',None)
    asyncio.run(start_automatic(k))
    assert k._genesis_startup_status=='STOPPED'
    w.start.assert_not_called()


def test_resume_reuses_automatic_mode_after_explicit_stop(monkeypatch):
    from genesis_startup import resume_automatic
    k,w=kernel()
    k._genesis_cancel.set()
    w.snapshot.return_value={'status':'STOPPED'}
    assert resume_automatic(k)['status']=='STARTING'
    assert not k._genesis_cancel.is_set()
    assert w.start.call_args.kwargs['automatic'] and w.start.call_args.kwargs['monitor']==1
    w.snapshot.return_value={'status':'SAMPLING'}
    assert resume_automatic(k)['status']=='BUSY'
    assert w.start.call_count==1
