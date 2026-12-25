"""Lifecycle admission tests: simulated HTTP, GPU report and child process; no desktop actions."""
import time
from types import SimpleNamespace
from unittest.mock import Mock, patch
import pytest
from PIL import Image

import desktop_visual_grounding as visual
from inference_supervisor import InferenceSupervisor
from inference_backend import LlamaProcessManager
from adaptive_resource_controller import BudgetExhausted

GiB=1024**3

@pytest.fixture
def setup(tmp_path,monkeypatch):
    monkeypatch.setenv('BRAINNET_INFERENCE_BACKEND','ollama')
    monkeypatch.setenv('BRAINNET_DESKFORGE','auto')
    monkeypatch.setenv('BRAINNET_DESKFORGE_AUTOSTART','1')
    for key,name in (('EXE','llama-server.exe'),('GGUF','deskforge.gguf'),('MMPROJ','mmproj.gguf')):
        path=tmp_path/name
        path.write_bytes(b'GGUFfixture')
        monkeypatch.setenv('BRAINNET_DESKFORGE_'+key,str(path))
    monkeypatch.setattr('inference_supervisor.psutil.virtual_memory',lambda:SimpleNamespace(available=7*GiB))
    s=InferenceSupervisor()
    monkeypatch.setattr(s,'_deskforge_port_open',lambda _port:False)
    monkeypatch.setattr(s,'_deskforge_free_vram',lambda _:6000)
    b=Mock(deadline_monotonic=time.monotonic()+90)
    return s,b

def test_cold_start_and_reuse_owned_only_after_health(setup,monkeypatch):
    s,b=setup
    http=Mock(side_effect=[ConnectionRefusedError(),{'status':'ok'},{'data':[{'id':'DeskForge'}]},
        {'data':[{'id':'DeskForge'}]}])
    monkeypatch.setattr(visual,'_deskforge_http',http)
    manager=Mock()
    manager.start.return_value='started'
    manager.status.return_value={'state':'starting'}
    with patch('inference_backend.LlamaProcessManager',return_value=manager) as factory:
        assert s.ensure_deskforge(b)=='READY'
        assert s.ensure_deskforge(b)=='READY'
        assert factory.call_count==1
        assert factory.call_args.kwargs['context_size']==2048
        assert factory.call_args.kwargs['gpu_layers']==99
        assert factory.call_args.kwargs['concurrency']==1
        assert factory.call_args.kwargs['projector'].endswith('mmproj.gguf')
        manager.start.assert_called_once()
        assert [c.args[1] for c in http.call_args_list]==['/v1/models','/health','/v1/models','/v1/models']
    s.stop()
    manager.stop.assert_called_once_with(timeout=2)

def test_existing_external_never_spawned_or_stopped(setup,monkeypatch):
    s,b=setup
    monkeypatch.setattr(visual,'_deskforge_http',Mock(return_value={'data':[{'id':'DeskForge'}]}))
    with patch('inference_backend.LlamaProcessManager') as factory:
        assert s.ensure_deskforge(b)=='READY'
        assert s.deskforge_manager is None
        s.stop()
        factory.assert_not_called()

@pytest.mark.parametrize('vram',[None,3500])
def test_unknown_or_low_vram_never_spawns(setup,monkeypatch,vram):
    s,b=setup
    monkeypatch.setattr(visual,'_deskforge_http',Mock(side_effect=ConnectionRefusedError()))
    monkeypatch.setattr(s,'_deskforge_free_vram',lambda _:vram)
    with patch('inference_backend.LlamaProcessManager') as factory:
        assert s.ensure_deskforge(b)=='VISUAL_RESOURCE_PRESSURE'
        assert s.deskforge_reason=='VRAM_UNKNOWN_OR_LOW'
        factory.assert_not_called()

def test_ram_before_launch_and_occupied_port_guard(setup,monkeypatch):
    s,b=setup
    monkeypatch.setattr(visual,'_deskforge_http',Mock(side_effect=ConnectionRefusedError()))
    monkeypatch.setattr('inference_supervisor.psutil.virtual_memory',lambda:SimpleNamespace(available=4*GiB))
    with patch('inference_backend.LlamaProcessManager') as factory:
        assert s.ensure_deskforge(b)=='VISUAL_RESOURCE_PRESSURE'
        monkeypatch.setattr(s,'_deskforge_port_open',lambda _port:True)
        assert s.ensure_deskforge(b)=='VISUAL_UNAVAILABLE'
        assert s.deskforge_reason=='PORT_OCCUPIED'
        factory.assert_not_called()

def test_cancel_during_start_cleans_only_own_process(setup,monkeypatch):
    s,b=setup
    monkeypatch.setattr(visual,'_deskforge_http',Mock(side_effect=ConnectionRefusedError()))
    manager=Mock()
    manager.start.side_effect=lambda:(setattr(b.check_active,'side_effect',BudgetExhausted('cancel')) or 'started')
    with patch('inference_backend.LlamaProcessManager',return_value=manager):
        with pytest.raises(BudgetExhausted):s.ensure_deskforge(b)
    manager.stop.assert_called_once_with(timeout=2)
    assert s.deskforge_manager is None

def test_ram_during_start_cleans_and_backs_off(setup,monkeypatch):
    s,b=setup
    monkeypatch.setattr(visual,'_deskforge_http',Mock(side_effect=ConnectionRefusedError()))
    mem=Mock(side_effect=[SimpleNamespace(available=7*GiB)]*2+[SimpleNamespace(available=2*GiB)])
    monkeypatch.setattr('inference_supervisor.psutil.virtual_memory',mem)
    manager=Mock();manager.start.return_value='started'
    with patch('inference_backend.LlamaProcessManager',return_value=manager) as factory:
        assert s.ensure_deskforge(b)=='VISUAL_RESOURCE_PRESSURE'
        assert s.ensure_deskforge(b)=='VISUAL_UNAVAILABLE'
        assert s.deskforge_reason=='RESTART_BACKOFF'
        factory.assert_called_once()
    manager.stop.assert_called_once_with(timeout=2)

def test_idle_release_respects_local_flight_and_remote_slot(setup,monkeypatch):
    s,b=setup
    manager=Mock()
    manager.status.return_value={'state':'starting'}
    s.deskforge_manager=manager
    s.deskforge_last_use=time.monotonic()-100
    http=Mock(side_effect=[[{'is_processing':True}],[{'is_processing':False}]])
    monkeypatch.setattr(visual,'_deskforge_http',http)
    assert visual._DESKFORGE_FLIGHT.acquire(blocking=False)
    try:assert not visual.deskforge_maintenance(s)
    finally:visual._DESKFORGE_FLIGHT.release()
    http.assert_not_called()
    assert not visual.deskforge_maintenance(s)
    manager.stop.assert_not_called()
    assert visual.deskforge_maintenance(s)
    manager.stop.assert_called_once_with(timeout=2)

def test_vram_parser_checks_selected_adapter_and_fails_closed():
    data='Available devices:\n  Vulkan0: AMD Radeon RX 580 2048SP (8192 MiB, 7402 MiB free)\n'
    with patch('inference_supervisor.subprocess.run',return_value=SimpleNamespace(stdout=data,returncode=0)) as run:
        assert InferenceSupervisor._deskforge_free_vram('llama-server.exe')==7402
        assert run.call_args.args[0]==['llama-server.exe','--list-devices']
    with patch('inference_supervisor.subprocess.run',return_value=SimpleNamespace(stdout='Vulkan0: no memory evidence',returncode=0)):
        assert InferenceSupervisor._deskforge_free_vram('llama-server.exe') is None

def test_auto_route_installed_assets_even_before_server_and_disable(setup,monkeypatch):
    s,b=setup
    http=Mock(side_effect=ConnectionRefusedError())
    assert visual.deskforge_enabled(transport=http,supervisor=s)
    monkeypatch.setenv('BRAINNET_DESKFORGE_AUTOSTART','0')
    assert not visual.deskforge_enabled(transport=http,supervisor=s)
    assert visual.deskforge_enabled(transport=Mock(return_value={'data':[{'id':'DeskForge'}]}),supervisor=s)

def test_no_screenshot_before_start_or_when_window_changes(setup):
    s,b=setup
    window={'rect':(0,0,100,100)}
    monitors={'m':{'rect':(0,0,100,100)}}
    plan={'target_role':'button','target':'botão','monitor':'m'}
    cap=Mock(return_value=Image.new('RGB',(100,100)))
    s.ensure_deskforge=Mock(return_value='VISUAL_RESOURCE_PRESSURE')
    r=visual.locate_deskforge(window,monitors,plan,b,capture=cap,owner=lambda *_:True,
        valid=lambda _:True,memory_check=lambda:7*GiB,supervisor=s)
    assert r['status']=='VISUAL_RESOURCE_PRESSURE'
    cap.assert_not_called()
    s.ensure_deskforge.return_value='READY'
    r=visual.locate_deskforge(window,monitors,plan,b,capture=cap,owner=lambda *_:True,
        valid=Mock(side_effect=[True,False]),memory_check=lambda:7*GiB,supervisor=s)
    assert r['status']=='VISUAL_CONTEXT_CHANGED'
    cap.assert_not_called()

def test_manager_command_pins_multimodal_memory_profile(tmp_path):
    import io
    exe,model,projector=[tmp_path/n for n in ('llama-server.exe','deskforge.gguf','mmproj.gguf')]
    for path in (exe,model,projector):path.write_bytes(b'GGUFtest')
    proc=Mock(pid=123,stdout=io.StringIO(''))
    proc.poll.return_value=None
    popen=Mock(return_value=proc)
    m=LlamaProcessManager(str(exe),str(model),device='vulkan',gpu_layers=99,
        concurrency=1,context_size=2048,projector=str(projector),popen=popen,
        probe=lambda:False,port_probe=lambda *_:False)
    assert m.start()=='started'
    args=popen.call_args.args[0]
    for flag,val in [('--mmproj',str(projector)),('--ctx-size','2048'),('--parallel','1'),
        ('--device','Vulkan0'),('--cache-ram','0'),('--ctx-checkpoints','0'),('--image-min-tokens','1024')]:
        assert args[args.index(flag)+1]==val
    assert '--no-mmproj-offload' in args

def test_bootstrap_is_lazy_in_real_desktop_bridge(setup,monkeypatch):
    import ast, logging, os
    from pathlib import Path
    s,b=setup
    tree=ast.parse(Path(__file__).with_name('BRAINNET.py').read_text(encoding='utf-8'))
    method=next(n for n in ast.walk(tree) if isinstance(n,ast.FunctionDef) and n.name=='_visual_desktop_target')
    ns={'os':os,'logger':logging.getLogger('test_deskforge_lifecycle')}
    exec(compile(ast.Module(body=[method],type_ignores=[]),'BRAINNET.py','exec'),ns)
    bridge=SimpleNamespace(_kernel=SimpleNamespace(deskforge_supervisor=s))
    http=Mock(side_effect=ConnectionRefusedError())
    monkeypatch.setattr(visual,'_deskforge_http',http)
    generic=Mock(side_effect=AssertionError('generic fallback must not pile onto cold start'))
    monkeypatch.setattr(visual,'locate',generic)
    locate=Mock(return_value={'status':'VISUAL_RESOURCE_PRESSURE','stage':'START','error':'VRAM_UNKNOWN_OR_LOW'})
    monkeypatch.setattr(visual,'locate_deskforge',locate)
    r=ns['_visual_desktop_target'](bridge,{'app':'Paint'}, {},
        {'target_role':'button','target':'menu'}, {}, b)
    assert r['status']=='TARGET_REQUIRED' and not r['dispatched']
    assert locate.call_args.kwargs['supervisor'] is s
    generic.assert_not_called()

def test_owned_manager_crash_backoff_and_no_replacement(setup,monkeypatch):
    s,b=setup
    monkeypatch.setattr(visual,'_deskforge_http',Mock(side_effect=ConnectionRefusedError()))
    manager=Mock()
    manager.status.return_value={'state':'crashed'}
    s.deskforge_manager=manager
    with patch('inference_backend.LlamaProcessManager') as factory:
        assert s.ensure_deskforge(b)=='VISUAL_UNAVAILABLE'
        assert s.deskforge_reason=='RESTART_BACKOFF'
        factory.assert_not_called()
    manager.stop.assert_called_once_with(timeout=2)
