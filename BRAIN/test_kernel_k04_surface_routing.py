"""K04a: observed scope selection; real router methods isolated from Windows."""
import ast
from pathlib import Path
from contextvars import ContextVar
from types import SimpleNamespace as NS
from unittest.mock import Mock
import pytest
from browser_context_read import read_surface_request,observed_monitor_number
from browser_task_plan import grounded_fast_path

def snapshot(*,foreground=7,rect=(10,10,400,400),second=True,spatial='OBSERVED'):
    monitors=[{'device':'DISPLAY1','rect':(0,0,800,600),'primary':True}]
    if second:monitors.append({'device':'DISPLAY2','rect':(800,0,1600,600),'primary':False})
    return {'focus_state':'OBSERVED','foreground':foreground,'windows':[{'hwnd':7,'pid':8,'app':'fixture.exe','rect':rect,'minimized':False}],
            'channels':{'windows':{'status':'OBSERVED'},'spatial':{'status':spatial,'value':{'monitor_status':'OBSERVED','monitors':monitors}}}}

@pytest.mark.parametrize('text', ['O que está na tela?','O que você vê aqui?','Leia a tela'])
def test_read_scope_routes_before_llm(text):
    assert read_surface_request(text)=='VISIBLE_SURFACE'
    assert grounded_fast_path(text)

@pytest.mark.parametrize('text',['O que está no navegador interno?','Descreva a página','Leia a página'])
def test_explicit_page_scope(text):
    assert read_surface_request(text)=='BROWSER'
    assert grounded_fast_path(text)

def test_action_is_not_read_scope():
    assert read_surface_request('Clique no campo onde escrevo mensagens.') is None

def test_monitor_resolution():
    assert observed_monitor_number(snapshot())==1
    assert observed_monitor_number(snapshot(rect=(900,20,1200,500)))==2
    assert observed_monitor_number(snapshot(second=False,foreground=0))==1
    assert observed_monitor_number(snapshot(rect=(700,10,900,500))) is None
    assert observed_monitor_number(snapshot(foreground=0)) is None
    assert observed_monitor_number(snapshot(spatial='STALE')) is None

def bridge_methods():
    source=ast.parse(Path(__file__).with_name('BRAINNET.py').read_text(encoding='utf-8-sig'))
    cls=next(n for n in source.body if isinstance(n,ast.ClassDef) and n.name=='BrainnetBridge')
    names={'_read_situated_interface','_describe_unbound_field_surface'}
    methods=[n for n in cls.body if isinstance(n,ast.FunctionDef) and n.name in names]
    shell=ContextVar('test_shell',default=None)
    ns={'_shell_browser_for_command':shell}
    exec(compile(ast.Module(body=methods,type_ignores=[]),'BRAINNET.py:surface_methods','exec'),ns)
    return ns,shell

def make_bridge(snap=None):
    return NS(_kernel=NS(perceptual_present=NS(snapshot=lambda:snap or {})),
              _embedded_browser=None,_read_contextual_browser=Mock(return_value=None),
              _read_visible_content=Mock(return_value={'status':'OBSERVED_SAMPLE','reply':'synthetic OCR','dispatched':False}))

def test_no_browser_uses_observed_monitor(monkeypatch):
    monkeypatch.setattr('perceptual_present.read_foreground_display',lambda:None)
    ns,shell=bridge_methods();b=make_bridge(snapshot(rect=(900,20,1200,500)))
    out=ns['_read_situated_interface'](b,'O que está na tela?')
    assert out['observation_surface']=='WINDOWS_MONITOR' and out['observed_monitor']==2
    b._read_visible_content.assert_called_once_with(number=2,describe_pixels=True)
    b._read_contextual_browser.assert_not_called()
    assert not out['dispatched']

def test_no_browser_no_explicit_page_fallback():
    ns,shell=bridge_methods();b=make_bridge(snapshot())
    out=ns['_read_situated_interface'](b,'O que está no navegador interno?')
    assert out['status']=='TARGET_REQUIRED'
    b._read_visible_content.assert_not_called()

def test_no_known_monitor_does_not_capture(monkeypatch):
    monkeypatch.setattr('perceptual_present.read_foreground_display',lambda:None)
    ns,shell=bridge_methods();b=make_bridge(snapshot(rect=(700,10,900,500)))
    out=ns['_read_situated_interface'](b,'O que está na tela?')
    assert out['status']=='PERCEPTION_INCOMPLETE'
    b._read_visible_content.assert_not_called()

def test_quick_screen_read_keeps_native_binding_and_skips_models(monkeypatch):
    binding={'number':1,'rect':(0,0,800,600)}
    monkeypatch.setattr('perceptual_present.read_foreground_display',lambda:binding)
    ns,_=bridge_methods();b=make_bridge(snapshot(rect=(900,20,1200,500)))
    out=ns['_read_situated_interface'](b,'O que está na tela?',quick=True)
    b._read_visible_content.assert_called_once_with(number=1,foreground_binding=binding,describe_pixels=False)
    assert out['observed_monitor']==1 and 'screen_interpretation' not in out

def test_loaded_native_tab_uses_existing_reader_only():
    ns,shell=bridge_methods();b=make_bridge(snapshot())
    b._embedded_browser=Mock(active='tab')
    b._embedded_browser.call.return_value={'ok':True,'scope':'INTERNAL_BROWSER','status':'LOADED','tab_id':'tab','generation':1,'url':'https://example.org/'}
    b._read_contextual_browser.return_value={'status':'OBSERVED','reply':'synthetic DOM'}
    out=ns['_read_situated_interface'](b,'O que está na tela?')
    assert out['observation_surface']=='INTERNAL_BROWSER'
    assert b._read_contextual_browser.call_args.kwargs['semantic_context']['tab_id']=='tab'
    b._read_visible_content.assert_not_called()

def test_unbound_field_does_not_act_on_different_window():
    ns,shell=bridge_methods();b=make_bridge(snapshot())
    out=ns['_describe_unbound_field_surface'](b)
    assert out['code']=='FIELD_SURFACE_UNCONFIRMED' and 'fixture.exe' in out['reply']
    assert not out['dispatched'] and not out['surface_observation']['action_authorized']
    b._read_visible_content.assert_not_called()
    b._read_contextual_browser.assert_not_called()


@pytest.mark.parametrize('sample_status,rows,expected',[
    ('PARTIAL',[],'INCONCLUSIVE'),
    ('OBSERVED_SAMPLE',[],'INCONCLUSIVE'),
    ('EMPTY_SAMPLE',[],'EMPTY_SAMPLE'),
    ('PARTIAL',[{'text':'fixture','rect':[0,0,20,20]}],'OBSERVED'),
])
def test_existing_dom_to_ocr_recovery_preserves_sample_quality(sample_status,rows,expected):
    from browser_context_read import read_active_browser
    ctx={'ok':True,'kind':'NATIVE_TAB','scope':'INTERNAL_BROWSER','status':'LOADED',
         'tab_id':'fixture','url':'https://example.org/','generation':1}
    host=Mock()
    host.call.side_effect=[{'ok':True,'request_id':'r'},
        {'ok':True,'status':'EMPTY_SAMPLE'},ctx,{'ok':True},ctx,
        {'ok':True,'fusion':{'status':sample_status,'ocr_rows':rows}}]
    r=read_active_browser(host,ctx)
    assert r['status']==expected
    assert host.call.call_count==6
    if expected=='OBSERVED':
        assert r['sample_status']=='PARTIAL' and r['truncated'] and r['source']=='OCR_SAMPLE'
    else:
        assert r['blocks']==[]


@pytest.mark.parametrize('boundary',['visible_read_start','visible_read_poll','fuse_viewport','status'])
def test_read_recovery_cancellation_never_delivers_late_evidence(boundary):
    import time
    from threading import Event
    from adaptive_resource_controller import SharedTaskBudget,ExecutionLimits,BudgetExhausted
    from browser_context_read import read_active_browser
    ctx={'ok':True,'kind':'NATIVE_TAB','scope':'INTERNAL_BROWSER','status':'LOADED',
         'tab_id':'fixture','url':'https://example.org/','generation':1}
    cancel=Event()
    budget=SharedTaskBudget('read-fixture','BALANCED',time.monotonic()+60,cancel,
                            ExecutionLimits(1,0,0,0))
    host=Mock()
    def call(action,*args):
        if action==boundary:cancel.set()
        return {'visible_read_start':{'ok':True,'request_id':'r'},
                'visible_read_poll':{'ok':True,'status':'EMPTY_SAMPLE'},
                'active_context':ctx,'fuse_viewport':{'ok':True},
                'status':{'ok':True,'fusion':{'status':'OBSERVED_SAMPLE',
                    'ocr_rows':[{'text':'late fixture','rect':[0,0,20,20]}]}}}[action]
    host.call.side_effect=call
    with pytest.raises(BudgetExhausted):
        read_active_browser(host,ctx,budget)
    assert host.call.call_args.args[0]==boundary


def test_structural_drawing_never_realizes_expired_native_observation(monkeypatch):
    import browser_context_read as reader
    now=[10.]
    monkeypatch.setattr(reader.time,'monotonic',lambda:now[0])
    ctx={'ok':True,'kind':'NATIVE_TAB','scope':'INTERNAL_BROWSER','status':'LOADED',
         'tab_id':'fixture','url':'https://example.org/','generation':1}
    host=Mock()
    def call(action,*args):
        if action=='visible_read_start':return {'ok':True,'request_id':'r'}
        assert action=='visible_read_poll'
        now[0]=16.
        return {'ok':True,'status':'OBSERVED','graph':{'parts':[{}]}}
    host.call.side_effect=call
    r=reader.draw_observed_browser(host,ctx)
    assert r['status']=='PERCEPTION_INCOMPLETE' and 'visual' not in r
    assert host.call.call_count==2
