"""Visual overlay contracts: synthetic current screenshots and local POST transport."""
import json
import time
from threading import Event
from types import SimpleNamespace
from unittest.mock import Mock
import pytest
from PIL import Image
import desktop_visual_grounding as df
from visual_attention import VisualAttentionManager,observe_screen_scene
from visual_frame_description import describe_deskforge_frame
from adaptive_resource_controller import SharedTaskBudget,ExecutionLimits,current_task_budget

DISPLAY={'number':2,'left':-1600,'top':0,'width':1600,'height':900}
OTHER={'number':1,'left':0,'top':0,'width':1920,'height':1080}
REGION=(-1200,225,-400,675)
MODEL='A:/Modelos/DeskForge/DeskForge-Q4_K_M.gguf'

def budget():
    return SharedTaskBudget('fixture','FAST',time.monotonic()+90,Event(),ExecutionLimits(8,8,3,1600))

def test_monitor_scope_selection_revision_and_expiration():
    clock=[10.]
    manager=VisualAttentionManager(None,clock=lambda:clock[0])
    token=manager.begin_specialist_view(REGION,20,model=MODEL,preview_ref=('secret-key',3))
    assert token is not None
    v=manager.specialist_view(DISPLAY,'secret-key',3)
    assert v['box']==[.25,.25,.75,.75] and v['state']=='INFERENCE_RUNNING'
    assert v['snapshot_only'] and not v['action_authorized']
    assert v['model']=='DeskForge-Q4_K_M.gguf' and 'secret-key' not in json.dumps(v)
    assert manager.specialist_view(OTHER,'secret-key',3) is None
    assert manager.specialist_view(DISPLAY,'secret-key',4) is None
    assert manager.specialist_view(DISPLAY,'another-key',3) is None
    clock[0]=21.
    assert manager.specialist_view(DISPLAY,'secret-key',3) is None

def test_full_monitor_is_exact_region_not_fake_gaze_point():
    m=VisualAttentionManager(None)
    token=m.begin_specialist_view((-1600,0,0,900),time.monotonic()+5)
    assert m.specialist_view(DISPLAY,'some-preview',5)['box']==[0.,0.,1.,1.]
    m.end_specialist_view(token)
    assert m.specialist_view(DISPLAY,'some-preview',5) is None

def test_stale_completion_never_clears_new_view_and_denied_capture_has_no_overlay():
    m=VisualAttentionManager(None)
    a=m.begin_specialist_view(REGION,time.monotonic()+10)
    b=m.begin_specialist_view((-1600,0,0,900),time.monotonic()+10)
    m.end_specialist_view(a)
    assert m.specialist_view(DISPLAY,'p',2)['view_id']==b
    m.allow_capture=False
    assert m.specialist_view(DISPLAY,'p',2) is None
    assert m.begin_specialist_view(REGION,time.monotonic()+10) is None

def test_live_read_metadata_clears_without_new_capture():
    m=VisualAttentionManager(None)
    p=m.preview;p.session='p';p.revision=2;p.until=time.monotonic()+5;p._display=DISPLAY
    p.latest={'status':'FRAME','seq':7,'image':'unchanged'}
    token=m.begin_specialist_view(REGION,time.monotonic()+10)
    assert p.read('p',6)['deskforge_view']['box']==[.25,.25,.75,.75]
    m.end_specialist_view(token)
    assert p.read('p',6)['deskforge_view'] is None
    assert p.latest['seq']==7 # no fictitious evidence or new frames

def test_actual_scene_dispatch_sets_overlay_during_post_and_clears_after():
    m=VisualAttentionManager(None)
    b=budget()
    seen=[]
    def request(image,prompt,timeout,*,on_dispatch,**kwargs):
        assert m.specialist_view(DISPLAY,'p',2) is None # no preflight gaze
        on_dispatch(MODEL)
        seen.append(m.specialist_view(DISPLAY,'p',2))
        assert m.specialist_view(OTHER,'p',2) is None
        return json.dumps({'description':'Uma janela de conversa.'}),{}
    result=describe_deskforge_frame(Image.new('RGB',(200,100)),b,valid=lambda:True,
        request=request,attention=m,region=REGION,preview_ref=('p',2))
    assert result['status']=='VISUAL_HYPOTHESIS'
    assert seen[0]['box']==[.25,.25,.75,.75]
    assert m.specialist_view(DISPLAY,'p',2) is None

def test_no_overlay_on_failed_preflight_or_post_failure():
    m=VisualAttentionManager(None)
    def refused(*args,**kwargs):raise ValueError('DESKFORGE_SLOT_BUSY')
    result=describe_deskforge_frame(Image.new('RGB',(50,50)),budget(),valid=lambda:True,
        request=refused,attention=m,region=REGION)
    assert result['status']=='VISUAL_BUSY' and m.specialist_view(DISPLAY,'p',1) is None
    def post_failure(*args,on_dispatch,**kwargs):
        on_dispatch(MODEL)
        assert m.specialist_view(DISPLAY,'p',1)
        raise TimeoutError()
    result=describe_deskforge_frame(Image.new('RGB',(50,50)),budget(),valid=lambda:True,
        request=post_failure,attention=m,region=REGION)
    assert result['status']=='VISUAL_UNAVAILABLE' and m.specialist_view(DISPLAY,'p',1) is None

def test_desktop_grounding_displays_physical_window_not_entire_wrong_monitor():
    m=VisualAttentionManager(None)
    window={'app':'Editor.exe','hwnd':1,'pid':2,'rect':REGION}
    plan={'action':'move_to_control','target':'botão','target_role':'button','monitor':''}
    def cap(q):return Image.new('RGB',(q[2]-q[0],q[3]-q[1]),'white')
    def query(*args):
        assert m.specialist_view(DISPLAY,'p',0)['box']==[.25,.25,.75,.75]
        assert m.specialist_view(OTHER,'p',0) is None
        return 'pyautogui.click(0.5000, 0.5000)',{}
    r=df.locate_deskforge(window,{'m2':{'rect':(-1600,0,0,900)}},plan,budget(),capture=cap,
        owner=lambda *_:True,valid=lambda _:True,query=query,memory_check=lambda:7*1024**3,attention=m)
    assert r['status']=='VISUAL_CANDIDATE' and m.specialist_view(DISPLAY,'p',0) is None
    assert m._last_specialist_hint[1]=='deskforge'

def test_preview_post_overlay_is_bound_to_actual_crop_and_revision(monkeypatch):
    m=VisualAttentionManager(None)
    kernel=SimpleNamespace(visual_attention=m)
    monkeypatch.setenv('BRAINNET_DESKFORGE','1')
    p=Mock();p.current.return_value=True;p.describe.return_value={'ok':True}
    p.pixels.return_value=Image.new('RGB',(800,450))
    ctx={'key':'p','seq':1,'revision':3}
    data={'display':DISPLAY,'regiao':{'box':[.25,.25,.75,.75]}}
    def query(*args):
        assert m.specialist_view(DISPLAY,'p',3)['box']==[.25,.25,.75,.75]
        assert m.specialist_view(DISPLAY,'p',4) is None
        return 'pyautogui.click(0.5000, 0.5000)',{}
    r=df.preview_deskforge(kernel,p,ctx,data,'botão',budget(),query=query,memory_check=lambda:7*1024**3)
    assert r['status']=='VISUAL_CANDIDATE' and m.specialist_view(DISPLAY,'p',3) is None

def test_scene_main_passes_exact_input_geometry_to_specialist(monkeypatch):
    m=VisualAttentionManager(None)
    s=Mock();s.ensure_deskforge.return_value='READY'
    kernel=SimpleNamespace(visual_attention=m,deskforge_supervisor=s)
    monkeypatch.setenv('BRAINNET_DESKFORGE','1')
    b=budget();t=current_task_budget.set(b)
    try:
        def describe(image,budget,**kw):
            assert kw['attention'] is m
            assert kw['region']==(-1600,0,0,900) and kw['preview_ref'] is None
            return {'status':'VISUAL_HYPOTHESIS','description':'Um monitor de teste.','model':MODEL}
        r=observe_screen_scene(kernel,{'number':2},capture=lambda _:Image.new('RGB',(1600,900)),
            displays=lambda:[DISPLAY],memory_check=lambda:7*1024**3,deskforge_describe=describe)
        assert r['status']=='VISUAL_HYPOTHESIS'
    finally:current_task_budget.reset(t)

def test_real_live_preview_producer_admits_static_frame_on_gaze_transition(monkeypatch):
    import numpy as np
    import sys,threading
    import visual_attention as va
    display=dict(number=1,left=0,top=0,width=80,height=60)
    manager=va.VisualAttentionManager(None)
    p=manager.preview
    p.session='p';p.revision=0;p.until=time.monotonic()+3;p.show_edges=False;p._display=display
    class Camera:
        def __enter__(self):return self
        def __exit__(self,*a):pass
        def grab(self,_):return np.zeros((60,80,4),dtype=np.uint8)
    monkeypatch.setitem(sys.modules,'mss',SimpleNamespace(mss=Camera))
    monkeypatch.setattr(va,'_capture_backend',lambda:'mss')
    monkeypatch.setattr(va,'preview_displays',lambda:[display])
    monkeypatch.setattr(va,'_preview_analysis',lambda *a:(np.zeros((18,32),dtype=np.uint8),None,[],None))
    monkeypatch.setitem(sys.modules,'visual_object_detector',SimpleNamespace(detect_configured=lambda *a,**k:{'status':'EMPTY','candidates':[]}))
    worker=threading.Thread(target=p._run,args=('p',display,60))
    worker.start()
    try:
        with p.condition:
            assert p.condition.wait_for(lambda:p.latest and p.latest.get('status')=='FRAME',1)
            seq=p.latest['seq']
        token=manager.begin_specialist_view((20,10,60,50),time.monotonic()+2,preview_ref=('p',0))
        with p.condition:
            assert p.condition.wait_for(lambda:p.latest and p.latest.get('deskforge_view'),1)
            assert p.latest['seq']>seq and p.latest['deskforge_view']['box']==[.25,10/60,.75,50/60]
            seq=p.latest['seq']
        manager.end_specialist_view(token)
        with p.condition:
            assert p.condition.wait_for(lambda:p.latest and p.latest.get('seq',0)>seq and not p.latest.get('deskforge_view'),1)
    finally:
        p.stop();worker.join(2)
