"""Fixed-port lifecycle and real route wiring, simulated local endpoints only."""
import time
from threading import Event
from types import SimpleNamespace
from unittest.mock import Mock,patch
import pytest
from PIL import Image
import desktop_visual_grounding as df
import visual_attention as va
from inference_supervisor import InferenceSupervisor
from adaptive_resource_controller import SharedTaskBudget,ExecutionLimits,current_task_budget,BudgetExhausted
from visual_frame_description import describe_deskforge_frame

ACTUAL='A:/Modelos/DeskForge/DeskForge-Q4_K_M.gguf'
CATALOG={'data':[{'id':ACTUAL}]}
WRONG={'data':[{'id':'qwen'}]}
WINDOW={'hwnd':100,'pid':200,'started':100.0,'app':'Test.exe','rect':(0,0,100,100)}
DISPLAY={'number':1,'left':0,'top':0,'width':100,'height':100}
BINDING={'number':1,'rect':(0,0,100,100),'hwnd':100,'pid':200}
PLAN={'action':'locate_control','target_role':'button','target':'menu'}
GiB=1024**3

def budget():
    return SharedTaskBudget('fixture','FAST',time.monotonic()+100,Event(),ExecutionLimits(8,8,3,1600))

@pytest.fixture
def supervisor(tmp_path,monkeypatch):
    monkeypatch.setenv('BRAINNET_INFERENCE_BACKEND','ollama')
    monkeypatch.setenv('BRAINNET_DESKFORGE','auto')
    monkeypatch.setenv('BRAINNET_DESKFORGE_AUTOSTART','1')
    for key,name in (('EXE','llama-server.exe'),('GGUF','deskforge.gguf'),('MMPROJ','mmproj.gguf')):
        path=tmp_path/name;path.write_bytes(b'GGUFfixture')
        monkeypatch.setenv('BRAINNET_DESKFORGE_'+key,str(path))
    monkeypatch.setattr('inference_supervisor.psutil.virtual_memory',lambda:SimpleNamespace(available=7*GiB))
    s=InferenceSupervisor()
    monkeypatch.setattr(s,'_deskforge_free_vram',lambda _:6000)
    return s


def test_conflict_uses_alt_for_launch_health_query_and_idle(supervisor,monkeypatch):
    s=supervisor;occupied=Mock(side_effect=lambda port:port==8080)
    monkeypatch.setattr(s,'_deskforge_port_open',occupied)
    calls=[];started=False
    def fake(method,path,payload,timeout,*,port=8080):
        calls.append((port,method,path))
        if port==8080:
            assert method=='GET' and path=='/v1/models'
            return WRONG
        assert port==18080
        if not started:raise ConnectionRefusedError
        if path=='/health':return {'status':'ok'}
        if path=='/v1/models':return CATALOG
        if path=='/slots':return [{'is_processing':False}]
        assert method=='POST' and path=='/v1/chat/completions'
        return {'choices':[{'finish_reason':'stop','message':{'content':'pyautogui.click(0.5000, 0.5000)'}}]}
    monkeypatch.setattr(df,'_deskforge_http',fake)
    manager=Mock()
    manager.status.return_value={'state':'starting'}
    def launch():
        nonlocal started
        started=True;return 'started'
    manager.start.side_effect=launch
    with patch('inference_backend.LlamaProcessManager',return_value=manager) as factory:
        def capture(rect):return Image.new('RGB',(rect[2]-rect[0],rect[3]-rect[1]))
        r=df.locate_deskforge(WINDOW,{'m':{'rect':WINDOW['rect']}},PLAN,budget(),capture=capture,
            owner=lambda *_:True,valid=lambda _:True,memory_check=lambda:7*GiB,supervisor=s)
        assert r['status']=='VISUAL_CANDIDATE'
        assert factory.call_args.kwargs['endpoint']=='http://127.0.0.1:18080'
        assert s.deskforge_endpoint=='http://127.0.0.1:18080'
        assert s.endpoint=='http://127.0.0.1:11435'
        assert s.ensure_deskforge(budget())=='READY'
        factory.assert_called_once()
        assert s.deskforge_idle(force=True)
        manager.stop.assert_called_once_with(timeout=2)
    assert [p for p,m,path in calls if m=='POST' or path in ('/health','/slots')]==[18080]*4
    assert {c.args[0] for c in occupied.call_args_list}<=set(df.DESKFORGE_PORTS)


@pytest.mark.parametrize('port',[8080,18080])
def test_compatible_external_never_spawned_or_stopped(supervisor,monkeypatch,port):
    s=supervisor
    monkeypatch.setenv('BRAINNET_DESKFORGE_AUTOSTART','0')
    def fake(method,path,payload,timeout,*,port=8080):
        return CATALOG if port==selected else WRONG
    selected=port
    monkeypatch.setattr(df,'_deskforge_http',fake)
    monkeypatch.setattr(s,'_deskforge_port_open',lambda p:True)
    assert df.deskforge_enabled(supervisor=s)
    with patch('inference_backend.LlamaProcessManager') as factory:
        assert s.ensure_deskforge(budget())=='READY'
        assert s.deskforge_port==port
        assert s.deskforge_manager is None
        assert not s.deskforge_idle(force=True)
        s.shutdown_specialist()
        factory.assert_not_called()


def test_both_ports_incompatible_refuse_without_launch(supervisor,monkeypatch):
    s=supervisor;http=Mock(return_value=WRONG)
    monkeypatch.setattr(df,'_deskforge_http',http)
    monkeypatch.setattr(s,'_deskforge_port_open',lambda p:True)
    with patch('inference_backend.LlamaProcessManager') as factory:
        assert s.ensure_deskforge(budget())=='VISUAL_UNAVAILABLE'
        assert s.deskforge_reason=='PORT_OCCUPIED'
        factory.assert_not_called()
    assert [call.kwargs.get('port',8080) for call in http.call_args_list]==[8080,18080]
    assert all(call.args[:2]==('GET','/v1/models') for call in http.call_args_list)


def test_alternative_external_reused_even_if_primary_free(supervisor,monkeypatch):
    s=supervisor
    def fake(method,path,payload,timeout,*,port=8080):
        if port==8080:raise ConnectionRefusedError
        return CATALOG
    monkeypatch.setattr(df,'_deskforge_http',fake)
    monkeypatch.setattr(s,'_deskforge_port_open',lambda p:p==18080)
    with patch('inference_backend.LlamaProcessManager') as factory:
        assert s.ensure_deskforge(budget())=='READY'
        assert s.deskforge_port==18080
        factory.assert_not_called()


def test_preview_and_scene_transport_use_alt_without_reprobing_primary(supervisor,monkeypatch):
    s=supervisor;calls=[]
    def fake(method,path,payload,timeout,*,port=8080):
        calls.append((port,method,path))
        if port==8080:
            assert path=='/v1/models'
            return WRONG
        assert port==18080
        if path=='/v1/models':return CATALOG
        if path=='/slots':return [{'is_processing':False}]
        assert method=='POST' and path=='/v1/chat/completions'
        text='{"description":"Uma interface visível de teste."}' if payload.get('response_format') else 'pyautogui.click(0.5000, 0.5000)'
        return {'choices':[{'finish_reason':'stop','message':{'content':text}}]}
    monkeypatch.setattr(df,'_deskforge_http',fake)
    monkeypatch.setattr(s,'_deskforge_port_open',lambda p:True)
    with patch('inference_backend.LlamaProcessManager') as factory:
        k=SimpleNamespace(deskforge_supervisor=s,visual_attention=SimpleNamespace(allow_capture=True))
        p=Mock()
        p.current.return_value=True;p.describe.return_value={'ok':True}
        p.pixels.return_value=Image.new('RGB',(100,100));p.pin_specialist.return_value=True
        ctx={'key':'fixture','seq':5,'revision':1}
        data={'display':DISPLAY,'regiao':None}
        r=df.preview_deskforge(k,p,ctx,data,'menu',budget(),memory_check=lambda:7*GiB)
        assert r['status']=='VISUAL_CANDIDATE'
        b=budget();token=current_task_budget.set(b)
        try:
            r=va.observe_screen_scene(k,{'number':1},capture=lambda *_:Image.new('RGB',(100,100)),
                displays=lambda:[DISPLAY],foreground=lambda:BINDING,memory_check=lambda:7*GiB,
                native_summary=lambda *_:'fallback',local_describe=Mock(side_effect=AssertionError('fallback should not run')))
        finally:current_task_budget.reset(token)
        assert r['status']=='VISUAL_HYPOTHESIS'
        assert 'interface visível de teste' in r['reply']
        factory.assert_not_called()
    assert [port for port,method,path in calls if method=='POST']==[18080,18080]
    assert calls.count((8080,'GET','/v1/models'))==1


def test_invalid_port_and_mixed_catalog_never_accepted():
    with patch('desktop_visual_grounding.http.client.HTTPConnection') as create:
        for port in (11435,443,18081,True,'8080'):
            with pytest.raises(ValueError):df._deskforge_http('GET','/v1/models',None,1.,port=port)
        create.assert_not_called()
    with pytest.raises(ValueError):df._deskforge_model_id({'data':[{'id':ACTUAL},{'id':'qwen'}]})


def test_cancel_after_primary_probe_before_alternate(supervisor,monkeypatch):
    s=supervisor;b=budget()
    def fake(*a,**k):
        b.cancellation_event.set();return WRONG
    http=Mock(side_effect=fake)
    monkeypatch.setattr(df,'_deskforge_http',http)
    monkeypatch.setattr(s,'_deskforge_port_open',lambda p:True)
    with pytest.raises(BudgetExhausted):s.ensure_deskforge(b)
    http.assert_called_once()


def test_windows_generic_oserror_10061_proves_bind_availability(caplog):
    import socket
    error=OSError("Windows socket refused")
    error.winerror=10061
    sock=Mock()
    sock.__enter__=Mock(return_value=sock)
    sock.__exit__=Mock(return_value=False)
    from unittest.mock import patch
    with caplog.at_level('INFO'),patch('socket.create_connection',side_effect=error),\
         patch('socket.socket',return_value=sock),patch.object(socket,'SO_EXCLUSIVEADDRUSE',123,create=True):
        assert not InferenceSupervisor._deskforge_port_open(8080)
    sock.setsockopt.assert_called_once_with(socket.SOL_SOCKET,123,1)
    sock.bind.assert_called_once_with(('127.0.0.1',8080))
    sock.listen.assert_not_called()
    sock.__exit__.assert_called_once()
    assert 'tcp=CONNECTION_REFUSED' in caplog.text and 'bind=AVAILABLE' in caplog.text


def test_connect_timeout_is_not_occupied_if_exclusive_bind_succeeds(caplog):
    sock=Mock();sock.__enter__=Mock(return_value=sock);sock.__exit__=Mock(return_value=False)
    with caplog.at_level('INFO'),patch('socket.create_connection',side_effect=TimeoutError('timeout')),\
         patch('socket.socket',return_value=sock):
        assert not InferenceSupervisor._deskforge_port_open(8080)
    sock.bind.assert_called_once_with(('127.0.0.1',8080))
    assert 'tcp=CONNECTION_UNKNOWN' in caplog.text and 'bind=AVAILABLE' in caplog.text


def test_refused_connection_with_bind_denied_is_unavailable(caplog):
    import errno
    sock=Mock();sock.__enter__=Mock(return_value=sock);sock.__exit__=Mock(return_value=False)
    sock.bind.side_effect=OSError(errno.EADDRINUSE,'occupied')
    with caplog.at_level('INFO'),patch('socket.create_connection',side_effect=OSError(errno.ECONNREFUSED,'refused')),\
         patch('socket.socket',return_value=sock):
        assert InferenceSupervisor._deskforge_port_open(8080)
    sock.__exit__.assert_called_once()
    assert 'tcp=CONNECTION_REFUSED' in caplog.text and 'bind=UNAVAILABLE' in caplog.text


def test_listening_primary_does_not_attempt_bind(caplog):
    sock=Mock();sock.__enter__=Mock(return_value=sock);sock.__exit__=Mock(return_value=False)
    with caplog.at_level('INFO'),patch('socket.create_connection',return_value=sock),\
         patch('socket.socket') as factory:
        assert InferenceSupervisor._deskforge_port_open(8080)
    factory.assert_not_called()
    assert 'tcp=CONNECTED' in caplog.text
