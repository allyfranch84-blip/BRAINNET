from unittest.mock import Mock
import time
import pytest
from PIL import Image
from desktop_visual_grounding import locate,parse_proposal,region_for,revalidate

WINDOW={'app':'Unknown.exe','hwnd':10,'pid':20,'rect':(-1200,0,0,900)}
MONITORS={'m0':{'rect':(-1600,0,0,900)},'m1':{'rect':(0,0,1920,1080)}}
PLAN={'action':'move_to_control','target':'campo de mensagem','target_role':'text_entry','monitor':''}
PROPOSAL={'found':True,'role':'text_entry','box':[200,800,800,950],'description':'campo de composição'}

def mock_vision():
    vision=Mock();vision._consultar_visual_json.return_value=PROPOSAL
    return vision

def budget():
    return Mock(deadline_monotonic=time.monotonic()+60)

def capture(box):
    return Image.new('RGB',(box[2]-box[0],box[3]-box[1]),'white')

def test_normalized_box_maps_negative_monitor_coordinates():
    value=parse_proposal(PROPOSAL,'text_entry',WINDOW['rect'])
    assert value['box']==(-960,720,-240,855)
    assert value['point']==(-601,787)
    assert parse_proposal({**PROPOSAL,'role':'button'},'text_entry',WINDOW['rect']) is None
    assert parse_proposal({**PROPOSAL,'box':[0,0,1000,1000]},'text_entry',WINDOW['rect']) is None
    assert parse_proposal({**PROPOSAL,'box':[0,0,1100,20]},'text_entry',WINDOW['rect']) is None

def test_no_implicit_capture_of_multiple_monitors():
    w={**WINDOW,'rect':(-1200,0,800,900)}
    assert region_for(w,MONITORS,'') is None
    assert region_for(w,MONITORS,'m1')==(0,0,800,900)

def test_local_visual_candidate_is_bounded_and_not_goal_verified():
    vision=mock_vision();b=budget()
    r=locate(WINDOW,MONITORS,PLAN,vision,b,capture=capture,owner=lambda *_:True,valid=lambda _:True)
    assert r['status']=='VISUAL_CANDIDATE' and r['pixel_stability_verified'] and not r['semantic_verified']
    assert r['point']==(-601,787)
    b.reserve.assert_called_once_with('visual')
    b.begin_inference.assert_called_once_with(estimated_tokens=192)
    assert vision._consultar_visual_json.call_count==1
    assert vision._consultar_visual_json.call_args.kwargs['timeout']<=35
    assert revalidate(WINDOW,r,capture=capture,owner=lambda *_:True,valid=lambda _:True)

def test_occluded_window_does_not_capture_or_infer():
    vision=mock_vision();cap=Mock(side_effect=capture)
    r=locate(WINDOW,MONITORS,PLAN,vision,budget(),capture=cap,owner=lambda *_:False,valid=lambda _:True)
    assert r['status']=='VISUAL_WINDOW_OCCLUDED_OR_CHANGED'
    cap.assert_not_called();vision._consultar_visual_json.assert_not_called()

def test_changed_pixels_prevent_movement_candidate():
    vision=mock_vision()
    cap=Mock(side_effect=[capture(WINDOW['rect']),Image.new('RGB',(720,135),'black')])
    r=locate(WINDOW,MONITORS,PLAN,vision,budget(),capture=cap,owner=lambda *_:True,valid=lambda _:True)
    assert r['status']=='VISUAL_TARGET_CHANGED'

def test_expiring_budget_never_starts_model():
    vision=mock_vision()
    r=locate(WINDOW,MONITORS,PLAN,vision,Mock(deadline_monotonic=time.monotonic()+3),
             capture=capture,owner=lambda *_:True,valid=lambda _:True)
    assert r['status']=='VISUAL_BUDGET_INSUFFICIENT'
    vision._consultar_visual_json.assert_not_called()

@pytest.mark.parametrize('action',['move_to_control','interact_control'])
def test_visual_fallback_moves_only_owned_marker_never_claims_click(monkeypatch,action):
    import desktop_visual_grounding as visual
    from test_v97r22_production import make_bridge
    b=make_bridge();b._kernel.vision=Mock()
    b._move_desktop_cursor=Mock(return_value={'status':'EFFECT_VERIFIED',
        'own_cursor':{'window_position_verified':True,'physical_input_dispatched':False,'after':(-601,787)}})
    monkeypatch.setattr(visual,'locate',Mock(return_value={'status':'VISUAL_CANDIDATE',
        'box':(-960,720,-240,855),'point':(-601,787)}))
    monkeypatch.setattr(visual,'revalidate',Mock(return_value=True))
    monkeypatch.setattr(visual,'bind_native_field',Mock(return_value=None))
    r=b._visual_desktop_target(WINDOW,MONITORS,{**PLAN,'action':action},{},budget())
    assert r['status']=='GOAL_UNVERIFIED' and not r['dispatched']
    assert r['situated_goal']['position_verified'] and not r['situated_goal']['goal_verified']
    b._move_desktop_cursor.assert_called_once_with('point',(-601,787))


def test_visual_native_regions_must_agree():
    from desktop_visual_grounding import compatible_region
    assert compatible_region((100,200,800,300),(110,210,790,290))
    assert not compatible_region((100,200,800,300),(0,0,1920,1080))
    assert not compatible_region((100,200,800,300),(100,100,800,150))

def test_visual_fallback_can_recover_native_focus_without_physical_input(monkeypatch):
    import desktop_visual_grounding as visual
    import situated_desktop_intent as native
    from test_v97r22_production import make_bridge
    b=make_bridge();b._kernel.vision=Mock()
    b._move_desktop_cursor=Mock(return_value={'status':'EFFECT_VERIFIED',
        'own_cursor':{'window_position_verified':True,'physical_input_dispatched':False,'after':(-601,787)}})
    monkeypatch.setattr(visual,'locate',Mock(return_value={'status':'VISUAL_CANDIDATE',
        'role':'text_entry','box':(-960,720,-240,855),'point':(-601,787)}))
    monkeypatch.setattr(visual,'revalidate',Mock(return_value=True))
    control={'type':'EditControl','target_role':'text_entry'}
    monkeypatch.setattr(visual,'bind_native_field',Mock(return_value=control))
    focus=Mock(side_effect=[{'status':'TARGET_OBSERVED'},
        {'status':'EFFECT_VERIFIED','effect_verified':True,'focus_requested':True}])
    monkeypatch.setattr(native,'native_control',focus)
    baseline={'tick':123,'idle_ms':1000}
    r=b._visual_desktop_target(WINDOW,MONITORS,{**PLAN,'action':'interact_control'},{},budget(),baseline=baseline)
    assert r['status']=='EFFECT_VERIFIED' and r['dispatched']
    assert r['situated_goal']['effect_verified'] and not r['situated_goal']['goal_verified']
    assert focus.call_args.kwargs['baseline']==baseline and focus.call_args.kwargs['focus']


def test_minimal_profile_lazily_initializes_existing_vision_path(monkeypatch):
    import threading
    import BRAINNET
    import desktop_visual_grounding as visual
    from test_v97r22_production import make_bridge
    b=make_bridge()
    # Match the actual minimal profile's initialization state, without
    # constructing its unrelated Windows actuators or starting workers.
    kernel=object.__new__(BRAINNET.BrainnetKernel)
    kernel.minimal_mode=True
    kernel.visual_attention=None
    kernel.spatial_concept_memory=None
    kernel._foveal_init_lock=threading.Lock()
    b._kernel=kernel
    vision=Mock()
    factory=Mock(return_value=vision)
    monkeypatch.setattr(BRAINNET,'RealVisionEngine',factory)
    locate_mock=Mock(return_value={'status':'VISUAL_TARGET_UNCONFIRMED'})
    monkeypatch.setattr(visual,'locate',locate_mock)
    b._move_desktop_cursor=Mock(side_effect=AssertionError('no target'))
    assert getattr(kernel,'vision',None) is None
    for _ in range(2):
        task=budget()
        result=b._visual_desktop_target(WINDOW,MONITORS,PLAN,{},task)
        assert result['situated_goal']['visual_status']=='VISUAL_TARGET_UNCONFIRMED'
        assert locate_mock.call_args.args[3] is vision
    factory.assert_called_once_with()
    assert locate_mock.call_count==2
    assert kernel.visual_attention is not None
    b._move_desktop_cursor.assert_not_called()


def test_lazy_init_failure_distinguished_from_target_failure(monkeypatch):
    import desktop_visual_grounding as visual
    from test_v97r22_production import make_bridge
    b=make_bridge()
    b._kernel.get_foveal_attention=Mock(side_effect=ImportError('sensor dependency'))
    locate_mock=Mock(side_effect=AssertionError('no sensor'))
    monkeypatch.setattr(visual,'locate',locate_mock)
    result=b._visual_desktop_target(WINDOW,MONITORS,PLAN,{},budget())
    assert result['status']=='UNAVAILABLE' and result['situated_stage']=='VISUAL_INIT'
    assert result['situated_goal']['visual_status']=='VISUAL_INIT_FAILED'
    assert 'ImportError' in result['reply'] and not result['dispatched']
    locate_mock.assert_not_called()
