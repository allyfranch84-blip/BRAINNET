import time
import unittest
from PIL import Image
from visual_continuity import ContinuousVision


class TestContinuity(unittest.TestCase):
    def start(self, observer, **extra):
        args = dict(rect=(0, 0, 64, 64), capture=lambda r: Image.new('RGB', (64, 64)),
                    valid=lambda: True, seconds=1, fps=30, authorized=True)
        return observer.start(**{**args, **extra})

    def test_authorization(self):
        with self.assertRaises(PermissionError):
            self.start(ContinuousVision(), authorized=False)

    def test_bounds(self):
        with self.assertRaises(ValueError):
            self.start(ContinuousVision(), fps=121)

    def test_continuity_and_change(self):
        observer = ContinuousVision()
        counter = iter(range(1000))
        self.start(observer, capture=lambda r: Image.new('RGB', (64, 64), (next(counter)%256, 0, 0)))
        observer._thread.join(2)
        result = observer.snapshot()
        self.assertEqual(result['status'], 'COMPLETED')
        self.assertGreater(result['frames'], 2)
        self.assertEqual(result['changed_samples'], result['frames']-1)
        self.assertFalse(result['semantic_verified'])

    def test_revocation(self):
        observer = ContinuousVision()
        self.start(observer)
        observer.stop()
        observer._thread.join(2)
        self.assertEqual(observer.snapshot()['status'], 'STOPPED')
        self.assertFalse(observer._thread.is_alive())

    def test_scope_change(self):
        observer = ContinuousVision()
        checks = iter((True, False))
        self.start(observer, valid=lambda: next(checks))
        observer._thread.join(2)
        self.assertEqual(observer.snapshot()['status'], 'TARGET_CHANGED')
        self.assertEqual(observer.snapshot()['frames'], 0)

    def test_no_parallel_session(self):
        observer = ContinuousVision()
        self.start(observer)
        self.assertEqual(self.start(observer)['status'], 'BUSY')
        observer.stop()
        observer._thread.join(2)

    def test_automatic_is_bounded_rate_and_stoppable(self):
        observer=ContinuousVision()
        self.start(observer,seconds=None,fps=2,automatic=True,busy=lambda:True)
        deadline=time.monotonic()+2
        while observer.snapshot()['status']=='STARTING' and time.monotonic()<deadline:
            time.sleep(.01)
        state=observer.snapshot()
        self.assertEqual(state['status'],'SAMPLING')
        self.assertTrue(state['automatic'])
        self.assertLessEqual(state['target_fps'],.5)
        self.assertEqual(state['llm_calls'],0)
        self.assertTrue(observer.close())
        self.assertEqual(observer.snapshot()['status'],'STOPPED')

    def test_unbounded_manual_and_fast_automatic_refused(self):
        for args in ({'seconds':None},{'seconds':None,'fps':60,'automatic':True}):
            with self.assertRaises(ValueError):self.start(ContinuousVision(),**args)



def test_existing_continuous_worker_publishes_metadata_to_shared_waves():
    from types import SimpleNamespace
    from temporal_evidence import TemporalEvidence
    temporal=TemporalEvidence()
    engine=SimpleNamespace(wave_monitor=SimpleNamespace(temporal=temporal))
    observer=ContinuousVision(engine)
    args=dict(rect=(0,0,64,64),capture=lambda r:Image.new('RGB',(64,64)),
              valid=lambda:True,seconds=2,fps=30,authorized=True)
    start=time.monotonic()
    observer.start(**args)
    try:
        end=start+1.5
        while time.monotonic()<end and temporal.snapshot()['channels']['visual_peripheral']['accepted']<2:
            time.sleep(.01)
        s=temporal.snapshot()
        assert s['channels']['visual_peripheral']['accepted']>=2
        assert s['channels']['visual_peripheral']['status']=='STABLE'
        assert s['channels']['visual_roi']['accepted']==0
        assert s['channels']['visual_peripheral']['metrics']=={}
        assert s['concurrency']['groups']['perception']['intervals']>=2
    finally:
        observer.close()
    assert temporal.snapshot()['channels']['visual_peripheral']['status']=='CANCELLED'


def test_rejected_capture_does_not_publish_good_peripheral_evidence():
    from types import SimpleNamespace
    from temporal_evidence import TemporalEvidence
    temporal=TemporalEvidence()
    observer=ContinuousVision(SimpleNamespace(wave_monitor=SimpleNamespace(temporal=temporal)))
    checks=iter((True,False))
    observer.start(rect=(0,0,64,64),capture=lambda r:Image.new('RGB',(64,64)),
                   valid=lambda:next(checks),seconds=1,fps=30,authorized=True)
    observer._thread.join(2)
    s=temporal.snapshot()
    assert s['channels']['visual_peripheral']['status']=='CONTEXT_CHANGED'
    assert all(e['status']=='CONTEXT_CHANGED' for e in s['history']['visual_peripheral'])
    assert observer.snapshot()['frames']==0


def test_preview_focus_tracks_pixels_and_scopes_recent_search():
    import cv2
    import numpy as np
    from visual_attention import _preview_analysis
    screen=dict(left=-800,top=0,width=800,height=480)
    image=np.zeros((480,800,4),dtype=np.uint8)
    old,focus,shapes,_=_preview_analysis(image,None,screen,None)
    assert focus is None and not shapes
    cv2.rectangle(image,(550,100),(710,260),(0,200,255,255),-1)
    current,focus,shapes,edges=_preview_analysis(image,old,screen,(30,40,100,130))
    assert focus['reason']=='change' and focus['x']>.65 and edges.any()
    assert any(s['kind']=='square' and len(s['outline'])==4 for s in shapes)
    _,focus,_,_=_preview_analysis(image,current,screen,(-700,100,-500,140))
    assert (focus['reason'],focus['x'],focus['y'])==('search',.25,.25)


def test_preview_explicit_single_session_and_no_cross_monitor_frames(monkeypatch):
    import sys
    import numpy as np
    import visual_attention as va
    from types import SimpleNamespace
    from unittest.mock import MagicMock
    from base64 import b64decode
    from io import BytesIO
    screen=dict(number=1,left=0,top=0,width=1280,height=720)
    devices=[screen]
    monkeypatch.setattr(va,'preview_displays',lambda:list(devices))
    monkeypatch.delenv('BRAINNET_VISUAL_YOLOX_ONNX',raising=False)
    camera=MagicMock()
    camera.__enter__.return_value.grab.return_value=np.zeros((720,1280,4),dtype=np.uint8)
    monkeypatch.setitem(sys.modules,'mss',SimpleNamespace(mss=lambda:camera))
    preview=va.VisualAttentionManager(None).preview
    assert preview.start(screen,480)['status']=='DENIED'
    assert preview.start(screen,1080,authorized=True)['status']=='INVALID_SIZE'
    assert preview.start(screen,360,authorized=True)['status']=='INVALID_SIZE'
    key=preview.start(screen,480,authorized=True)['key']
    try:
        assert preview.start(screen,480,authorized=True)['status']=='BUSY'
        assert preview.read('different',0)['status']=='STOPPED'
        frame=preview.read(key,0)
        assert frame['status']=='FRAME' and not frame['action_authorized']
        assert Image.open(BytesIO(b64decode(frame['image']))).size==(853,480)
        devices.clear()
        for _ in range(4):
            frame=preview.read(key,frame['seq'])
            if frame['status']=='TARGET_CHANGED':break
        assert frame['status']=='TARGET_CHANGED' and 'image' not in frame
    finally:
        preview.stop(key)
    assert preview.latest is None and preview.read(key,0)['status']=='STOPPED'


def test_preview_bridge_binds_shell_and_monitor(monkeypatch):
    import ast
    from pathlib import Path
    from types import SimpleNamespace
    from unittest.mock import Mock
    import visual_attention
    tree=ast.parse(Path(__file__).with_name('BRAINNET.py').read_text(encoding='utf-8-sig'))
    cls=next(n for n in tree.body if isinstance(n,ast.ClassDef) and n.name=='BrainnetBridge')
    fn=next(n for n in cls.body if isinstance(n,ast.FunctionDef) and n.name=='vision_preview')
    ns={}
    exec(compile(ast.Module(body=[fn],type_ignores=[]),'preview_bridge','exec'),ns)
    screen=dict(number=2,left=-1600,top=0,width=1600,height=900)
    monkeypatch.setattr(visual_attention,'preview_displays',lambda:[screen])
    manager=Mock()
    manager.preview.start.return_value={'status':'STARTING'}
    bridge=SimpleNamespace(_kernel=SimpleNamespace(get_foveal_attention=lambda:manager),
                           _window=Mock(),_preview_origin='http://127.0.0.1:5198')
    call=ns['vision_preview']
    bridge._window.get_current_url.return_value='https://example.org/'
    assert call(bridge,'start',None,screen,720,0,True)['status']=='DENIED'
    bridge._window.get_current_url.return_value=bridge._preview_origin+'/'
    assert call(bridge,'list')['monitors']==[screen]
    assert call(bridge,'start',None,screen,720,0,False)['status']=='DENIED'
    assert call(bridge,'start',None,dict(screen,left=0),720,0,True)['status']=='TARGET_CHANGED'
    manager.preview.start.assert_not_called()
    assert call(bridge,'start',None,screen,720,0,True)['status']=='STARTING'
    manager.preview.start.assert_called_once_with(screen,720,authorized=True)


def test_suggestion_yields_to_motion_search_and_timeout():
    import numpy as np
    from visual_attention import _preview_analysis
    display=dict(left=0,top=0)
    raw=np.zeros((480,800,4),dtype=np.uint8)
    hint=(.1,.1,.3,.3)
    previous,focus,_,_=_preview_analysis(raw,None,display,None,hint,1.)
    assert focus['reason']=='hint' and .1<focus['x']<.3
    raw[180:310,600:760]=255
    current,focus,_,_=_preview_analysis(raw,previous,display,None,hint,1.)
    assert focus['reason']=='change' and focus['x']>.65
    _,focus,_,_=_preview_analysis(raw,current,display,(620,200,700,300),hint,1.)
    assert focus['reason']=='search' and focus['x']>.65
    region={}
    _,focus,_,_=_preview_analysis(raw,current,display,None,(.5,.1,.85,.8),0.,region)
    assert focus['reason']=='contrast' and region['caixas_parciais']
    assert not region['formas']


def test_hint_revision_does_not_extend_or_leak_between_frames():
    import visual_attention as va
    preview=va.VisualAttentionManager(None).preview
    preview.session='test'
    preview.until=time.monotonic()+2
    preview.latest=dict(status='FRAME',seq=1)
    for box in ([0,0,1,2],[0,0,0,1],[1,1,0,0],[0,0,1,float('nan')]):
        assert preview.read('test',0,dict(revision=1,box=box))['status']=='INVALID_HINT'
    hint=dict(revision=1,box=[.1,.2,.3,.4],edges=False)
    preview.read('test',0,hint)
    first=preview.hinted_at
    preview.evidence[1]=(first,1,{'quadro':1})
    preview.read('test',0,hint)
    assert preview.hinted_at==first and not preview.show_edges
    assert preview.describe('test',1,1)=={'quadro':1}
    assert not preview.describe('other',1,1) and not preview.describe('test',2,1)
    preview.read('test',0,dict(revision=2,box=None))
    assert not preview.hint and not preview.describe('test',1,1)
    preview.read('test',0,hint)
    assert not preview.hint
    preview.stop()


def test_vision_chat_uses_only_bound_measurements_and_no_stale_fallback():
    import ast
    from pathlib import Path
    from types import SimpleNamespace
    from unittest.mock import Mock
    tree=ast.parse(Path(__file__).with_name('BRAINNET.py').read_text(encoding='utf-8-sig'))
    cls=next(n for n in tree.body if isinstance(n,ast.ClassDef) and n.name=='BrainnetBridge')
    fn=next(n for n in cls.body if isinstance(n,ast.FunctionDef) and n.name=='_vision_chat')
    ns={}
    exec(compile(ast.Module(body=[fn],type_ignores=[]),'vision_chat','exec'),ns)
    preview=Mock()
    bridge=SimpleNamespace(_kernel=SimpleNamespace(visual_attention=SimpleNamespace(preview=preview)),
                           _budgeted_conversation=Mock(return_value='resposta'))
    ctx=dict(key='private-key',seq=39,revision=4,regiao='untrusted-data')
    preview.describe.return_value={'quadro':39,'regiao':{'cor_media':'#499bad'}}
    answer=ns['_vision_chat'](bridge,'Qual a cor?',ctx)
    preview.describe.assert_called_once_with('private-key',39,4)
    assert answer['status']=='OBSERVED' and not answer['dispatched'] and '#499bad' in answer['reply']
    assert 'private-key' not in answer['reply'] and 'untrusted-data' not in answer['reply']
    bridge._budgeted_conversation.assert_not_called()
    preview.describe.return_value=None
    assert ns['_vision_chat'](bridge,'Agora?',ctx)['status']=='STALE_FRAME'
    bridge._budgeted_conversation.assert_not_called()


def test_preview_keeps_physical_bounds_across_frames_and_region_changes(monkeypatch):
    import sys
    import numpy as np
    import visual_attention as va
    from types import SimpleNamespace
    from unittest.mock import MagicMock
    screen=dict(number=2,left=-800,top=10,width=800,height=480)
    monkeypatch.setattr(va,'preview_displays',lambda:[screen])
    monkeypatch.delenv('BRAINNET_VISUAL_YOLOX_ONNX',raising=False)
    cam=MagicMock()
    def grab(rect):
        assert rect==dict(left=-800,top=10,width=800,height=480)
        return np.zeros((480,800,4),dtype=np.uint8)
    cam.__enter__.return_value.grab.side_effect=grab
    monkeypatch.setitem(sys.modules,'mss',SimpleNamespace(mss=lambda:cam))
    preview=va.VisualAttentionManager(None).preview
    key=preview.start(screen,480,authorized=True)['key']
    seq=0
    try:
        for rev,box in enumerate((None,[.1,.1,.7,.7],None)):
            for _ in range(4):
                row=preview.read(key,seq,dict(revision=rev,box=box))
                assert row['status']=='FRAME',row.get('reason')
                seq=row['seq']
            assert row['revision']==rev
            assert bool(row['region'])==bool(box)
    finally:
        preview.stop(key)


def test_chat_map_roles_shortcuts_and_ambiguous_content():
    from visual_attention import chat_control_map,chat_map_reply
    display=dict(left=-1000,top=0,width=1000,height=800)
    def control(kind,name,rect,**kw):
        return dict(control_type=kind+'Control',name=name,rect=rect,is_offscreen=False,is_enabled=True,**kw)
    rows=[control('Edit','Mensagem',(-700,650,-300,750),is_password=False,keyboard_focusable=True),
          control('Button','Enviar mensagem',(-290,660,-240,710)),
          control('Pane','Barra lateral',(-1000,0,-800,750)),
          control('Group','Você disse:',(-600,100,-300,200)),
          control('Group','ChatGPT disse:',(-750,300,-300,380)),
          control('Edit','Mensagem',(-700,400,-300,500),is_password=True,keyboard_focusable=True),
          control('Text','Enviar mensagem',(-400,300,-100,330))]
    items=chat_control_map(rows,display,[.25,.8,.72,.96])
    assert [i['role'] for i in items]==['campo de escrita','enviar','menu lateral','mensagem sua','resposta do assistente']
    assert items[0]['selected'] and items[0]['x']==.5
    assert 'Enter não confirmado' in chat_map_reply(items)
    rows[1]['name']='Enviar (Ctrl+Enter)'
    assert 'Ctrl+Enter' in chat_map_reply(chat_control_map(rows,display,[0,0,1,1]))


def test_wave_rise_release_and_foreground_priority():
    from visual_continuity import wave_step
    def step(a,change=.3,busy=False,economy=False,attention=False):
        return wave_step(a,change,.5,busy=busy,economy=economy,attention=attention)
    a=step(0)
    assert 0<a<step(a)<1
    assert step(a,0)<a and step(a,busy=True)<a and step(a,economy=True)<a
    assert step(0,.001)==0 and step(0,0,attention=True)>0
    for _ in range(60):a=step(a,0)
    assert a==0


def test_auto_wave_metrics_reach_shared_temporal_channel():
    from types import SimpleNamespace
    from temporal_evidence import TemporalEvidence
    temporal=TemporalEvidence()
    worker=ContinuousVision(SimpleNamespace(wave_monitor=SimpleNamespace(temporal=temporal)))
    worker.start(rect=(0,0,64,64),capture=lambda _:Image.new('RGB',(64,64)),valid=lambda:True,
                 seconds=None,fps=6,authorized=True,automatic=True,monitor=1)
    try:
        until=time.monotonic()+2
        while worker.snapshot()['status']=='STARTING' and time.monotonic()<until:time.sleep(.02)
        metrics=temporal.snapshot()['channels']['visual_peripheral']['metrics']
        assert metrics['activation']==0 and metrics['changed_fraction']==0 and metrics['target_fps']<=1
    finally:worker.close()


def test_conceptual_monitor_prompt_uses_controls_without_selection(monkeypatch):
    import ast
    from pathlib import Path
    from types import SimpleNamespace as NS
    from unittest.mock import Mock
    import visual_attention as va
    tree=ast.parse(Path(__file__).with_name('BRAINNET.py').read_text(encoding='utf-8-sig'))
    fn=next(n for n in ast.walk(tree) if isinstance(n,ast.FunctionDef) and n.name=='_vision_chat')
    ns={}
    exec(compile(ast.Module(body=[fn],type_ignores=[]),'vision_chat','exec'),ns)
    preview=Mock()
    display=dict(number=1,left=0,top=0,width=100,height=100)
    preview.describe.return_value=dict(monitor=1,display=display,regiao=None,formas_na_tela=['rectangle'])
    preview.current.return_value=True
    kernel=NS(visual_attention=NS(preview=preview))
    bridge=NS(_kernel=kernel,_budgeted_conversation=Mock(side_effect=AssertionError))
    controls=[dict(role=role,x=x,y=y,selected=False) for role,x,y in [
        ('menu lateral',.1,.5),('campo de escrita',.5,.91),('enviar',.75,.92)]]
    monkeypatch.setattr(va,'inspect_chat_region',lambda k,d:controls)
    monkeypatch.setattr(va,'preview_displays',lambda:[display])
    monkeypatch.setattr('desktop_visual_grounding.deskforge_enabled',lambda **_:False)
    monkeypatch.setattr('psutil.virtual_memory',lambda:NS(available=2*1024**3))
    from adaptive_resource_controller import current_task_budget,SharedTaskBudget,ExecutionLimits
    import threading
    token=current_task_budget.set(SharedTaskBudget('fixture','FAST',time.monotonic()+60,threading.Event(),ExecutionLimits(3,3,2,512)))
    ctx=dict(key='test',seq=2238,revision=0)
    try:
        response=ns['_vision_chat'](bridge,'o que está no monitor 1?',ctx)
        assert response['status']=='GUI_HYPOTHESIS' and not response['dispatched']
        assert all(s in response['reply'] for s in ('conversa','Menu lateral','Campo para digitar','Botão de envio'))
        assert '1850' not in response['reply']
        assert ns['_vision_chat'](bridge,'monitor 2?',ctx)['status']=='SCOPE_MISMATCH'
    finally:current_task_budget.reset(token)
    assert va.functional_scene(controls[:2]) is None
    assert va.functional_scene(controls,True) is None


def test_bound_pixels_and_local_semantic_fallback(monkeypatch):
    import base64,io,sys
    from types import SimpleNamespace as NS
    from unittest.mock import Mock
    from adaptive_resource_controller import current_task_budget
    import visual_attention as va
    import visual_frame_description as vfd
    preview=va.VisualAttentionManager(None).preview
    preview.session='test'
    preview.until=time.monotonic()+5
    data=dict(monitor=1,regiao=dict(box=[.25,0,.75,1]))
    preview.evidence[5]=(time.monotonic(),0,data)
    buf=io.BytesIO()
    Image.new('RGB',(80,60),'red').save(buf,format='JPEG')
    preview._images[5]=base64.b64encode(buf.getvalue()).decode()
    assert preview.pixels('test',5,0).size==(40,60)
    assert preview.pixels('other',5,0) is None
    monkeypatch.setattr(va,'inspect_chat_region',lambda *_:[])
    monkeypatch.setitem(sys.modules,'vision_eye',NS(observation_model=lambda _: 'local',OLLAMA_CHAT_URL='http://localhost:11435/api/chat'))
    infer=Mock(return_value={'status':'VISUAL_HYPOTHESIS','description':'Possível maçã.'})
    monkeypatch.setattr(vfd,'describe_frame',infer)
    token=current_task_budget.set(object())
    try:
        args=(NS(vision=object()),preview,dict(key='test',seq=5,revision=0),data,'Que objeto é esse?')
        assert 'maçã' in va.describe_preview(*args)[1]
        assert infer.call_args.args[1].size==(40,60)
        infer.return_value={'status':'VISUAL_UNAVAILABLE','reason':'MODEL_ABSENT'}
        assert 'MODEL_ABSENT' in va.describe_preview(*args)[1]
        preview.stop()
        assert not preview._images and va.describe_preview(*args)[0]=='STALE_FRAME'
    finally:current_task_budget.reset(token)
