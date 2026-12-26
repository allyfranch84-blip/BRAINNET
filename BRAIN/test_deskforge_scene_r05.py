"""Simulated actual routing/transport; no capture of a user's desktop or live GPU."""
import ast
import json
import time
from functools import partial
from pathlib import Path
from threading import Event
from types import SimpleNamespace
from unittest.mock import Mock
import pytest
from PIL import Image
import visual_attention as va
import desktop_visual_grounding as df
from visual_frame_description import describe_deskforge_frame
from adaptive_resource_controller import SharedTaskBudget,ExecutionLimits,current_task_budget

DISPLAY={'number':2,'left':1920,'top':0,'width':1600,'height':900}
BINDING={'number':2,'rect':(1920,0,3520,900),'hwnd':100,'pid':200}
ACTUAL='A:/Modelos/DeskForge/DeskForge-Q4_K_M.gguf'
def budget():
    return SharedTaskBudget('fixture','FAST',time.monotonic()+100,Event(),ExecutionLimits(8,8,3,1600))

@pytest.mark.parametrize('text,number',[
    ('o que está na tela?',None),('o que tem na tela?',None),
    ('o que está no monitor 2',2),('o que estou vendo no monitor 2?',2),
    ('descreva a tela do monitor 2',2),('Descreva o monitor 2.',2),
    ('O que você está vendo na tela?',None)])
def test_classify_everyday_questions(text,number):
    assert va.screen_scene_request(text)=={'number':number}

@pytest.mark.parametrize('text',[
    '/visao monitor 2','o que está escrito no monitor 2','leia a tela',
    'desenhe o que está na tela','abra o que está na tela','o que está no navegador',
    'qual a cor da tela','o que está escrito na nota'])
def test_diagnostic_other_and_action_are_not_scene(text):
    assert va.screen_scene_request(text) is None

def transport(content,*,busy=False,cache=0):
    responses=[{'data':[{'id':ACTUAL}]},[{'is_processing':busy}],
        {'choices':[{'finish_reason':'stop','message':{'content':content}}],
         'usage':{'prompt_tokens':1050,'completion_tokens':32},'timings':{'cache_n':cache}}]
    return Mock(side_effect=responses)

def test_real_specialist_description_transport_and_dispatch_receipt():
    b=budget()
    t=transport(json.dumps({'description':'Uma interface de chat com menu lateral e campo de mensagem.'}))
    r=Mock()
    out=describe_deskforge_frame(Image.new('RGB',(1600,900),'white'),b,valid=lambda:True,
        report=r,request=partial(df.deskforge_request,transport=t))
    assert out['status']=='VISUAL_HYPOTHESIS'
    assert out['model']==ACTUAL and out['input_tokens']==1050 and out['output_tokens']==32
    assert out['cache_prompt_requested'] is False and out['cached_tokens_reported']==0
    assert b.inference_calls_used==1
    assert [c.args[0] for c in r.call_args_list]==['PROCESSING','INFERENCE_RUNNING','INFERENCE_FINISHED']
    assert r.call_args_list[1].kwargs['model']==ACTUAL
    assert r.call_args_list[-1].kwargs['duration_ms']>=0
    payload=t.call_args_list[-1].args[2]
    assert payload['cache_prompt'] is False and payload['max_tokens']==96 and len(payload['messages'])==2
    assert payload['response_format']=={'type':'json_object'}
    assert 'data:image/png;base64,' in payload['messages'][1]['content'][0]['image_url']['url']

def test_action_output_and_busy_preflight_never_claim_description():
    for raw in ('pyautogui.click(0.5000, 0.5000)',json.dumps({'description':'pyautogui.click(0.5000, 0.5000)'})):
        b=budget();out=describe_deskforge_frame(Image.new('RGB',(20,20)),b,valid=lambda:True,
            request=partial(df.deskforge_request,transport=transport(raw)))
        assert out['status']=='INVALID_VISUAL_DESCRIPTION' and 'description' not in out
        assert b.inference_calls_used==1
    b=budget();r=Mock();t=transport('',busy=True)
    out=describe_deskforge_frame(Image.new('RGB',(20,20)),b,valid=lambda:True,report=r,
        request=partial(df.deskforge_request,transport=t))
    assert out['status']=='VISUAL_BUSY' and b.inference_calls_used==0
    assert not any(c.args[0]=='INFERENCE_RUNNING' for c in r.call_args_list)
    assert t.call_count==2

@pytest.fixture
def scene(monkeypatch):
    monkeypatch.setenv('BRAINNET_DESKFORGE','1')
    b=budget();token=current_task_budget.set(b)
    sup=Mock();sup.ensure_deskforge.return_value='READY';sup.deskforge_idle.return_value=True
    cap=Mock(return_value=Image.new('RGB',(1600,900)))
    k=SimpleNamespace(deskforge_supervisor=sup,visual_attention=SimpleNamespace(allow_capture=True))
    kw=dict(capture=cap,displays=lambda:[DISPLAY],foreground=lambda:BINDING,
            memory_check=lambda:7*1024**3,native_summary=lambda *_:'O Windows confirmou uma janela de conversa.')
    try:yield k,b,sup,cap,kw
    finally:current_task_budget.reset(token)

def test_main_scene_is_deskforge_first_on_explicit_physical_monitor(scene):
    k,b,sup,cap,kw=scene
    desc=Mock(return_value={'status':'VISUAL_HYPOTHESIS','description':'Uma janela de chat com campo de texto.','model':ACTUAL})
    fallback=Mock(side_effect=AssertionError('no redundant VLM'))
    r=va.observe_screen_scene(k,{'number':None},deskforge_describe=desc,local_describe=fallback,**kw)
    assert r['status']=='VISUAL_HYPOTHESIS' and r['observed_monitor']==2 and not r['dispatched']
    assert 'janela de chat' in r['reply'] and 'OCR:' not in r['reply']
    cap.assert_called_once_with((1920,0,3520,900));desc.assert_called_once()
    sup.ensure_deskforge.assert_called_once();fallback.assert_not_called()
    assert 'description' not in r['visual_routes'][0]

def test_invalid_description_yields_owned_idle_process_before_one_fallback(scene):
    k,b,sup,cap,kw=scene
    desc=Mock(return_value={'status':'INVALID_VISUAL_DESCRIPTION','model':ACTUAL})
    def fallback(frame,budget,**kwargs):
        sup.deskforge_idle.assert_called_once_with(force=True)
        return {'status':'VISUAL_HYPOTHESIS','model':'qwen3.5:4b','description':'Uma imagem de teste branca.'}
    r=va.observe_screen_scene(k,{'number':2},deskforge_describe=desc,local_describe=fallback,**kw)
    assert r['status']=='VISUAL_HYPOTHESIS' and 'qwen3.5:4b' in r['reply']
    cap.assert_called_once()
    assert [x['status'] for x in r['visual_routes']]==['INVALID_VISUAL_DESCRIPTION','VISUAL_HYPOTHESIS']

def test_pressure_or_external_busy_never_launches_second_model(scene):
    k,b,sup,cap,kw=scene
    fallback=Mock()
    sup.ensure_deskforge.return_value='VISUAL_RESOURCE_PRESSURE'
    sup.deskforge_reason='VRAM_UNKNOWN_OR_LOW'
    r=va.observe_screen_scene(k,{'number':2},local_describe=fallback,**kw)
    assert r['status']=='PERCEPTION_INCOMPLETE' and 'VRAM_UNKNOWN_OR_LOW' in r['reply']
    fallback.assert_not_called();cap.assert_not_called()
    sup.ensure_deskforge.return_value='READY';sup.deskforge_idle.return_value=False
    r=va.observe_screen_scene(k,{'number':2},
        deskforge_describe=Mock(return_value={'status':'VISUAL_BUSY','model':ACTUAL}),local_describe=fallback,**kw)
    assert r['status']=='PERCEPTION_INCOMPLETE'
    fallback.assert_not_called()

def test_preview_preserves_exact_reserved_frame_and_monitor(scene):
    k,b,sup,cap,kw=scene
    p=Mock();p.current.return_value=True
    data={'monitor':2,'display':DISPLAY,'regiao':{'box':[0,.1,.5,.9]}}
    ctx={'key':'secret','seq':15,'revision':2}
    p.describe.return_value=data;p.pixels.return_value=Image.new('RGB',(800,720))
    d=Mock(return_value={'status':'VISUAL_HYPOTHESIS','model':ACTUAL,'description':'Uma região selecionada.'})
    r=va.observe_screen_scene(k,{'number':None},preview=p,context=ctx,data=data,deskforge_describe=d,**kw)
    assert r['status']=='VISUAL_HYPOTHESIS' and 'secret' not in r['reply']
    cap.assert_not_called()
    p.pixels.assert_called_once_with('secret',15,2)
    assert d.call_args.args[0].size==(800,720)
    assert va.observe_screen_scene(k,{'number':1},preview=p,context=ctx,data=data,**kw)['status']=='SCOPE_MISMATCH'

def test_foreground_change_after_cold_start_discards_capture(scene):
    k,b,sup,cap,kw=scene
    values=iter([BINDING,BINDING,{**BINDING,'hwnd':999}])
    kw['foreground']=lambda:next(values,{**BINDING,'hwnd':999})
    d=Mock()
    r=va.observe_screen_scene(k,{'number':None},deskforge_describe=d,**kw)
    assert r['status']=='CONTEXT_CHANGED'
    d.assert_not_called();cap.assert_not_called()

def test_vision_chat_does_not_choose_legacy_reader_for_scene(monkeypatch):
    tree=ast.parse(Path(__file__).with_name('BRAINNET.py').read_text(encoding='utf-8'))
    method=next(n for n in ast.walk(tree) if isinstance(n,ast.FunctionDef) and n.name=='_vision_chat')
    ns={};exec(compile(ast.Module(body=[method],type_ignores=[]),'BRAINNET.py','exec'),ns)
    preview=Mock();preview.describe.return_value={'monitor':2,'display':DISPLAY}
    kernel=SimpleNamespace(visual_attention=SimpleNamespace(preview=preview))
    bridge=SimpleNamespace(_kernel=kernel)
    dispatch=Mock(return_value={'status':'VISUAL_HYPOTHESIS','dispatched':False})
    monkeypatch.setattr(va,'observe_screen_scene',dispatch)
    ctx={'key':'test','seq':3,'revision':0}
    r=ns['_vision_chat'](bridge,'o que está na tela?',ctx)
    assert r['status']=='VISUAL_HYPOTHESIS'
    assert dispatch.call_args.args[1]=={'number':None}
    assert dispatch.call_args.kwargs['preview'] is preview

def test_actual_main_bridge_routes_before_legacy_ocr_and_workspace_isolated():
    tree=ast.parse(Path(__file__).with_name('BRAINNET.py').read_text(encoding='utf-8'))
    method=next(n for n in ast.walk(tree) if isinstance(n,ast.FunctionDef) and n.name=='_send_command_observed')
    scene=next(n for n in ast.walk(method) if isinstance(n,ast.If) and ast.unparse(n.test)=='not surface and scene_query is not None')
    assert isinstance(scene.orelse[0],ast.If) and 'observation_request' in ast.unparse(scene.orelse[0].test)
    body=ast.unparse(scene)
    assert 'observe_screen_scene' in body and 'scene_report' in body


def test_manual_description_never_falls_back_or_releases_ready_server(scene):
    k,b,sup,cap,kw=scene
    desc=Mock(return_value={'status':'INVALID_VISUAL_DESCRIPTION','model':ACTUAL})
    fallback=Mock(side_effect=AssertionError('manual route cannot use another model'))
    kw['native_summary']=Mock(side_effect=AssertionError('no native fallback'))
    r=va.observe_screen_scene(k,{'number':2},deskforge_only=True,deskforge_describe=desc,
        local_describe=fallback,**kw)
    assert r['status']=='VISUAL_UNAVAILABLE' and 'exclusivo DeskForge' in r['reply']
    assert desc.call_count==1
    fallback.assert_not_called();kw['native_summary'].assert_not_called();sup.deskforge_idle.assert_not_called()


def test_manual_description_pressure_does_not_use_tiny_fallback(scene):
    k,b,sup,cap,kw=scene
    sup.ensure_deskforge.return_value='VISUAL_RESOURCE_PRESSURE'
    sup.deskforge_reason='RAM_DURING_START'
    r=va.observe_screen_scene(k,{'number':2},deskforge_only=True,**kw)
    assert r['status']=='VISUAL_UNAVAILABLE' and 'RAM_DURING_START' in r['reply']
    sup.tiny_visual_fallback.assert_not_called();cap.assert_not_called()


def test_resource_pressure_fuses_one_registered_cpu_frame(scene,monkeypatch):
    k,b,sup,cap,kw=scene
    sup.ensure_deskforge.return_value='VISUAL_RESOURCE_PRESSURE'
    sup.deskforge_reason='RAM_START_MARGIN'
    # Simulate an external window without relying on a physical Windows desktop.
    kw.pop('native_summary')
    window=(100,200,1.0,'calculator.exe','Calculadora')
    monkeypatch.setattr(va,'_monitor_window',lambda *a:window)
    monkeypatch.setattr(va,'inspect_chat_region',lambda *a:[])
    def row(name,rid,rect):
        return dict(name=name,control_type='ButtonControl',process_id=200,runtime_id=(rid,),
                    rect=rect,is_password=False,is_offscreen=False,is_enabled=True,
                    keyboard_focusable=True,invoke_supported=True)
    rows=[row('Abrir',1,(2000,70,2120,130))]
    k.eye=SimpleNamespace(scan_uia_properties=Mock(return_value=rows))
    k.vision=SimpleNamespace(extrair_texto_e_coordenadas=Mock(return_value=[
        dict(texto='Abrir',x=64,y=56,w=80,h=30,confianca=.9)]))
    # Keep local model fallback injected: this case must not dispatch it.
    other=Mock()
    r=va.observe_screen_scene(k,{'number':2},local_describe=other,**kw)
    assert r['status']=='GUI_HYPOTHESIS' and not r['dispatched']
    assert r['visual_fusion']['status']=='FUSED_UIA_OCR'
    assert r['visual_fusion']['native_controls']==1 and r['visual_fusion']['ocr_regions']==1
    assert r['semantic_verified'] is False and r['action_authorized'] is False
    assert 'Mapa local' in r['reply'] and 'RAM_START_MARGIN' in r['reply']
    cap.assert_called_once();other.assert_not_called()
    k.vision.extrair_texto_e_coordenadas.assert_called_once()
    assert k.eye.scan_uia_properties.call_count==2


def test_cpu_fusion_discards_changed_controls_and_never_creates_authority(monkeypatch):
    window=(100,200,1.0,'calculator.exe','Calculadora')
    first=dict(name='Abrir',control_type='ButtonControl',process_id=200,runtime_id=(1,),
               rect=(2000,70,2120,130),is_password=False,is_offscreen=False,is_enabled=True,
               keyboard_focusable=True,invoke_supported=True)
    scanner=Mock(side_effect=[[first],[dict(first,rect=(2002,70,2122,130))]])
    k=SimpleNamespace(eye=SimpleNamespace(scan_uia_properties=scanner))
    out=va._cpu_scene_fusion(k,Image.new('RGB',(1600,900)),DISPLAY,window,
        valid=lambda:True,window_now=lambda:window,check=lambda:None,deadline=time.monotonic()+15)
    assert out['status']=='UI_SCENE_CHANGED' and 'map' not in out
    assert not out['action_authorized'] and not out['semantic_verified']


def test_cpu_fusion_does_not_bind_old_or_missing_window_pixels():
    scanner=Mock()
    k=SimpleNamespace(eye=SimpleNamespace(scan_uia_properties=scanner))
    out=va._cpu_scene_fusion(k,Image.new('RGB',(1600,900)),DISPLAY,None,
        valid=lambda:True,window_now=lambda:None,check=lambda:None,deadline=time.monotonic()+15)
    assert out['status']=='PIXEL_FEATURES_ONLY' and not out['map']
    scanner.assert_not_called()
