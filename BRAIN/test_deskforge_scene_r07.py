"""Local simulated preview cadence; no desktop capture or GPU calls."""
import time
import threading
from types import SimpleNamespace
from unittest.mock import Mock
import numpy as np
import psutil
import pytest
from PIL import Image
import visual_attention as va
import visual_frame_description as vf
from adaptive_resource_controller import SharedTaskBudget,ExecutionLimits
from desktop_visual_grounding import _DESKFORGE_FLIGHT

DISPLAY={'number':2,'left':-1600,'top':0,'width':1600,'height':900}

def preview(monkeypatch):
    sup=SimpleNamespace(ensure_deskforge=Mock(return_value='READY'),deskforge_touch=Mock(),deskforge_transport=Mock())
    kernel=SimpleNamespace(_runtime_tasks={},_runtime_task_lock=threading.RLock(),deskforge_supervisor=sup)
    manager=va.VisualAttentionManager(kernel)
    p=manager.preview
    p.session='fixture';p.until=time.monotonic()+60;p._display=DISPLAY;p.number=2
    monkeypatch.setattr(psutil,'virtual_memory',lambda:SimpleNamespace(available=8*1024**3))
    monkeypatch.setattr(psutil,'cpu_percent',lambda **k:10)
    return p,sup,kernel

def sample(p):
    p._maybe_scene('fixture',DISPLAY,p.revision,3,np.zeros((90,160,4),np.uint8),
                   np.zeros((18,32),np.uint8),time.monotonic())

def wait(p):
    deadline=time.monotonic()+2
    while p._scene_job is not None and time.monotonic()<deadline:time.sleep(.01)
    assert p._scene_job is None

def enable(p,mode='adaptive'):
    with p.condition:p._reset_scene(mode);p._scene_due=0

def test_duty_cycle_math():
    assert va.LivePreview.scene_interval('adaptive',28.2)==pytest.approx(141)
    assert va.LivePreview.scene_interval('economy',28.2)==pytest.approx(2820)
    assert va.LivePreview.scene_interval('adaptive',2)==40
    assert va.LivePreview.scene_interval('periodic',28.2)==40

def test_opt_in_foreground_pressure_and_off(monkeypatch):
    p,s,k=preview(monkeypatch)
    sample(p);s.ensure_deskforge.assert_not_called()
    enable(p);k._runtime_tasks['foreground']=object()
    sample(p);assert p._scene_status=='BUSY';s.ensure_deskforge.assert_not_called()
    k._runtime_tasks.clear();p._scene_due=0
    monkeypatch.setattr(psutil,'virtual_memory',lambda:SimpleNamespace(available=1*1024**3))
    sample(p);assert p._scene_status=='PRESSURE';s.ensure_deskforge.assert_not_called()

def test_semantic_preview_uses_one_current_crop_then_skips_unchanged(monkeypatch):
    p,s,k=preview(monkeypatch);enable(p)
    p.hint=(.25,.25,.75,.75)
    m=Mock(return_value={'status':'VISUAL_HYPOTHESIS','description':'Janela de conversa com campo para digitar.',
                          'model':'DeskForge','duration_ms':28200})
    monkeypatch.setattr(vf,'describe_deskforge_frame',m)
    sample(p);wait(p)
    assert not k._runtime_tasks and not _DESKFORGE_FLIGHT.locked()
    info=p._scene_summary()
    assert info['description'].startswith('Janela de conversa') and info['status']=='OBSERVED_SAMPLE'
    assert m.call_count==1 and m.call_args.kwargs['region']==(-1200,225,-400,675)
    assert m.call_args.kwargs['background'] is True
    assert m.call_args.args[0].size==(80,46)
    p._scene_due=0;sample(p)
    assert p._scene_status=='UNCHANGED' and m.call_count==1

def test_discard_on_stop_and_no_parallel_inference(monkeypatch):
    p,s,k=preview(monkeypatch);enable(p,'periodic')
    entered=threading.Event();release=threading.Event()
    def describe(*a,**kw):
        entered.set();release.wait(2)
        return {'status':'VISUAL_HYPOTHESIS','description':'Hipótese de conversa antiga.'}
    monkeypatch.setattr(vf,'describe_deskforge_frame',describe)
    sample(p);assert entered.wait(2)
    assert len(k._runtime_tasks)==1
    p.stop('fixture')
    release.set();wait(p)
    assert p._scene_summary()['mode']=='off' and 'description' not in p._scene_summary()
    assert not k._runtime_tasks and not _DESKFORGE_FLIGHT.locked()

def test_portuguese_prompt_and_language_warning():
    b=SharedTaskBudget('fixture','FAST',time.monotonic()+100,threading.Event(),ExecutionLimits(1,1,1,160))
    def request(frame,prompt,timeout,**kw):
        assert 'português brasileiro' in prompt and 'português brasileiro' in kw['system']
        assert 'campo de digitação' in prompt
        kw['on_dispatch']('DeskForge')
        return '{"description":"A screenshot of the ChatGPT application showing a conversation with the user."}',{}
    r=vf.describe_deskforge_frame(Image.new('RGB',(32,32)),b,valid=lambda:True,request=request)
    assert r['status']=='VISUAL_HYPOTHESIS' and 'inglês' in r['language_warning']

def test_previous_scene_is_bounded_and_never_current(monkeypatch):
    p,s,k=preview(monkeypatch);enable(p)
    with p.condition:
        p._scene_latest=(time.monotonic()-30,{'description':'Uma conversa anterior.'})
    assert p.recent_scene(DISPLAY)['age_s']>=30
    assert p.recent_scene({**DISPLAY,'number':1}) is None
    assert p.recent_scene(DISPLAY,(.1,.1,.5,.5)) is None
    with p.condition:p._scene_latest=(time.monotonic()-181,{'description':'Muito antiga.'})
    assert p.recent_scene(DISPLAY) is None
