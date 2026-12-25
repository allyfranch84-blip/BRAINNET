"""Simulated startup and coexistence: no GPU, server, screenshot, or device control."""
import threading
import time
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock
import ast
import pytest

import desktop_visual_grounding as visual
from inference_supervisor import InferenceSupervisor
from adaptive_resource_controller import SharedTaskBudget,ExecutionLimits

GiB=1024**3

@pytest.fixture
def supervisor(monkeypatch):
    monkeypatch.setenv('BRAINNET_DESKFORGE','auto')
    monkeypatch.setenv('BRAINNET_INFERENCE_BACKEND','ollama')
    monkeypatch.setenv('BRAINNET_DESKFORGE_PRELOAD','1')
    monkeypatch.setenv('BRAINNET_DESKFORGE_RESIDENT','1')
    monkeypatch.setattr('inference_supervisor.psutil.virtual_memory',lambda:SimpleNamespace(available=8*GiB))
    s=InferenceSupervisor()
    s.deskforge_configured=Mock(return_value=True)
    return s

def budget():
    return SharedTaskBudget('fixture','FAST',time.monotonic()+90,threading.Event(),ExecutionLimits(1,1,1,256))

def test_preload_runs_once_without_generating_or_capturing(supervisor):
    s=supervisor
    s.ensure_deskforge=Mock(return_value='READY')
    assert s.deskforge_preload(idle=lambda:False)=='DEFERRED'
    s.ensure_deskforge.assert_not_called()
    assert s.deskforge_preload()=='READY'
    assert s.deskforge_preload()=='READY'
    assert s.ensure_deskforge.call_count==1
    assert s.deskforge_snapshot()['preload']=='READY'
    assert s.deskforge_snapshot()['preload_ms']>=0
    assert not visual._DESKFORGE_FLIGHT.locked()

def test_preload_opt_out_and_unconfirmed_configuration(supervisor,monkeypatch):
    s=supervisor;s.ensure_deskforge=Mock()
    monkeypatch.setenv('BRAINNET_DESKFORGE_PRELOAD','0')
    assert s.deskforge_preload()=='DISABLED_OR_UNCONFIGURED'
    s.ensure_deskforge.assert_not_called()

def test_healthy_owned_stays_resident_and_ram_pressure_releases(supervisor,monkeypatch):
    s=supervisor;s.deskforge_manager=Mock();manager=s.deskforge_manager
    manager.status.return_value={'state':'ready'}
    s.deskforge_state='READY';s.deskforge_last_use=time.monotonic()-120
    s.deskforge_transport=Mock(return_value=[{'is_processing':False}])
    assert not s.deskforge_idle()
    manager.stop.assert_not_called()
    monkeypatch.setattr('inference_supervisor.psutil.virtual_memory',lambda:SimpleNamespace(available=2*GiB))
    assert s.deskforge_idle()
    manager.stop.assert_called_once_with(timeout=2)
    assert s.deskforge_reason=='RAM_PRESSURE'

def test_resident_text_keeps_visual_model(supervisor):
    s=supervisor;s.deskforge_manager=Mock()
    s._json=Mock(return_value={'models':[{'name':'small:latest','size_vram':GiB,'context_length':16384}]})
    assert s.deskforge_prepare_text('small',8192,budget())=='TEXT_ALREADY_RESIDENT'
    s.deskforge_manager.stop.assert_not_called()

@pytest.mark.parametrize('free,expected',[(3500,'TINY_TEXT_ADMITTED'),(1800,'RELEASED_FOR_TEXT'),(None,'RELEASED_FOR_TEXT')])
def test_cold_tiny_requires_measured_vram(supervisor,free,expected):
    s=supervisor;s.deskforge_manager=Mock()
    s._json=Mock(side_effect=[{'models':[]},{'models':[{'name':'qwen:0.8b','size':GiB,'details':{'parameter_size':'752M'}}]}])
    s._deskforge_free_vram=Mock(return_value=free)
    s.deskforge_idle=Mock(return_value=True)
    assert s.deskforge_prepare_text('qwen:0.8b',8192,budget())==expected
    if expected=='TINY_TEXT_ADMITTED':s.deskforge_idle.assert_not_called()
    else:s.deskforge_idle.assert_called_once_with(force=True,reason='TEXT_MODEL_COLD_OR_UNCONFIRMED')

def test_large_or_unknown_cold_never_stacks_on_busy_specialist(supervisor):
    s=supervisor;s.deskforge_manager=Mock()
    s._json=Mock(return_value={'models':[]})
    s.deskforge_idle=Mock()
    assert visual._DESKFORGE_FLIGHT.acquire(blocking=False)
    try:assert s.deskforge_prepare_text('large:7b',32768,budget())=='VISUAL_BUSY'
    finally:visual._DESKFORGE_FLIGHT.release()
    s.deskforge_idle.assert_not_called()

def test_external_not_stopped(supervisor):
    s=supervisor;s.deskforge_state='READY';s.deskforge_idle=Mock()
    assert s.deskforge_prepare_text('large',8192,budget())=='NOT_OWNED'
    s.deskforge_idle.assert_not_called()

def test_foreground_waits_only_for_startup(supervisor):
    s=supervisor
    assert visual._DESKFORGE_FLIGHT.acquire(blocking=False)
    try:assert not visual.acquire_deskforge_for_request(budget(),s)
    finally:visual._DESKFORGE_FLIGHT.release()
    s.deskforge_preloading.set()
    assert visual._DESKFORGE_FLIGHT.acquire(blocking=False)
    def ready():
        s.deskforge_preloading.clear()
        visual._DESKFORGE_FLIGHT.release()
    worker=threading.Timer(.05,ready);worker.start()
    try:
        assert visual.acquire_deskforge_for_request(budget(),s)
        visual._DESKFORGE_FLIGHT.release()
    finally:worker.join()

def test_real_kernel_entry_point_and_text_admission_are_wired():
    tree=ast.parse(Path(__file__).with_name('BRAINNET.py').read_text(encoding='utf-8'))
    start=next(n for n in ast.walk(tree) if isinstance(n,ast.AsyncFunctionDef) and n.name=='start' and 'deskforge_preload' in ast.unparse(n))
    assert 'asyncio.create_task(asyncio.to_thread(specialist_owner.deskforge_preload' in ast.unparse(start)
    text=next(n for n in ast.walk(tree) if isinstance(n,ast.FunctionDef) and n.name=='_budgeted_conversation')
    assert "getattr(desktop_specialist, 'deskforge_prepare_text', None)" in ast.unparse(text)


@pytest.mark.parametrize('available,elapsed,expected',[(8*GiB,120,False),(8*GiB,181,True),(4*GiB,91,True),(4*GiB,60,False)])
def test_adaptive_idle_lease(supervisor,monkeypatch,available,elapsed,expected):
    s=supervisor;s.deskforge_manager=Mock();manager=s.deskforge_manager
    manager.status.return_value={'state':'ready'}
    s.deskforge_state='READY';s.deskforge_last_use=time.monotonic()-elapsed
    monkeypatch.setattr('inference_supervisor.psutil.virtual_memory',lambda:SimpleNamespace(available=available))
    s.deskforge_transport=Mock(return_value=[{'is_processing':False}])
    assert s.deskforge_idle() is expected
    assert manager.stop.called is expected
    assert s.deskforge_idle_limit_s==(180 if available>=5*GiB else 90)


def test_cpu_router_preload_is_empty_and_residency_requires_ps(supervisor,monkeypatch):
    s=supervisor
    monkeypatch.setenv('BRAINNET_CPU_INTENT','1')
    monkeypatch.setattr('inference_supervisor.psutil.cpu_count',lambda logical=False:16)
    model='brainnet-qwen3:0.6b-q8'
    row={'name':model,'size':800*1024**2,'details':{'parameter_size':'600M'}}
    s._json=Mock(side_effect=[{'models':[row]},{'done':True,'done_reason':'load'},{'models':[{**row,'size_vram':0,'context_length':4096}]}])
    assert s.cpu_intent_preload()=='CPU_RESIDENT'
    path,payload=s._json.call_args_list[1].args
    assert path=='/api/generate' and 'prompt' not in payload and 'messages' not in payload
    assert payload=={'model':model,'keep_alive':600,'stream':False,'options':{'num_gpu':0,'num_ctx':4096,'num_thread':8}}
    s._json=Mock(return_value={'models':[{'name':model,'size':1000,'size_vram':1000,'context_length':4096}]})
    assert s.cpu_intent_receipt()['state']=='RESIDENCY_UNCONFIRMED'


def test_cpu_intent_residency_coexists_without_vram_check(supervisor):
    s=supervisor;s.deskforge_manager=Mock()
    model='brainnet-qwen3:0.6b-q8'
    s._json=Mock(return_value={'models':[{'name':model,'size':1024,'size_vram':0,'context_length':4096}]})
    s._deskforge_free_vram=Mock()
    assert s.deskforge_prepare_text(model,4096,budget(),cpu_only=True)=='CPU_TEXT_ALREADY_RESIDENT'
    s._deskforge_free_vram.assert_not_called();s.deskforge_manager.stop.assert_not_called()


def test_cpu_intent_preload_defers_under_ram_pressure(supervisor,monkeypatch):
    s=supervisor;s._json=Mock()
    monkeypatch.setattr('inference_supervisor.psutil.virtual_memory',lambda:SimpleNamespace(available=3*GiB))
    assert s.cpu_intent_preload()=='RAM_PRESSURE';s._json.assert_not_called()
