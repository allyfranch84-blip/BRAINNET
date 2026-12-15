from unittest.mock import Mock
import pytest
from internal_browser import contextual_search_intent,search_engine_for_url
from browser_local_motor import (cursor_intent,next_point,scope_matches,
    observed_search_url,script_for,run_local_operation)
from test_v97r22_production import make_bridge


def ctx(url='https://www.youtube.com/'):
    return {'ok':True,'scope':'INTERNAL_BROWSER','status':'LOADED',
            'url':url,'generation':3,'tab_id':'web-'+'a'*32}


@pytest.mark.parametrize('text',['no youtube pesquise o que é neuroplasticidade?',
    'pesquise no youtube o que é neuroplasticidade?',
    'pesquise o que é neuroplasticidade? no youtube'])
def test_action_not_conversation(text):
    assert contextual_search_intent(text)==('youtube','o que é neuroplasticidade?')


def test_explicit_unknown_platform_and_scope():
    assert contextual_search_intent('no example.org pesquise motor')==('example.org','motor')
    assert scope_matches('example.org','https://www.example.org/')
    assert not scope_matches('youtube','https://youtube.com.example.org/')
    assert search_engine_for_url('https://www.youtube.com/')=='youtube'
    assert contextual_search_intent('o que é neuroplasticidade?') is None


def test_fresh_generic_search_route_is_same_origin():
    probe={'method':'GET_ROUTE','field':'keyword','action':'https://example.org/find'}
    assert observed_search_url('https://example.org/',probe,'motor elétrico')=='https://example.org/find?keyword=motor+el%C3%A9trico'
    assert observed_search_url('https://example.org/',{**probe,'action':'https://other.org/find'},'x') is None
    assert observed_search_url('https://example.org/',{**probe,'action':'https://example.org/find?token=x'},'x') is None


def test_youtube_uses_observed_search_affordance():
    b=make_bridge();b._embedded_browser=Mock()
    c=ctx()
    b._embedded_browser.call.side_effect=[c,{'ok':True,'status':'PENDING','request_id':'r'},
        {'ok':True,'status':'OBSERVED','method':'GET_ROUTE','field':'search_query','action':'https://www.youtube.com/results'},
        {'ok':True,'status':'LOADING'}]
    b._budgeted_conversation=Mock(side_effect=AssertionError('search must not become chat'))
    r=b._send_command_impl('no youtube pesquise o que é neuroplasticidade?')
    assert r['status']=='BROWSER_REQUESTED' and r['browser_search']['method']=='OBSERVED_GET_SEARCH'
    assert b._embedded_browser.call.call_args.args[2]['url']=='https://www.youtube.com/results?search_query=o+que+%C3%A9+neuroplasticidade%3F'
    b._budgeted_conversation.assert_not_called()


def test_unfamiliar_site_can_use_observed_route_without_site_catalog():
    b=make_bridge();b._embedded_browser=Mock()
    b._embedded_browser.call.side_effect=[ctx('https://example.org/'),
        {'ok':True,'status':'PENDING','request_id':'r'},
        {'ok':True,'status':'OBSERVED','method':'GET_ROUTE','field':'term','action':'https://example.org/find'},
        {'ok':True,'status':'LOADING'}]
    r=b._send_command_impl('pesquise motores')
    assert r['browser_search']['method']=='OBSERVED_GET_SEARCH'
    assert b._embedded_browser.call.call_args.args[2]['url']=='https://example.org/find?term=motores'


def test_unknown_search_no_chat_or_cross_site_fallback():
    b=make_bridge();b._embedded_browser=Mock()
    b._embedded_browser.call.side_effect=[ctx('https://example.org/'),
        {'ok':True,'status':'PENDING','request_id':'r'},{'ok':True,'status':'AMBIGUOUS_SEARCH'}]
    b._budgeted_conversation=Mock(side_effect=AssertionError('no knowledge answer'))
    r=b._send_command_impl('pesquise motor')
    assert r['status']=='TARGET_REQUIRED'
    assert b._embedded_browser.call.call_count==3


@pytest.mark.parametrize('text',['mova seu próprio mouse em qualquer direção','mova o mouse virtual','movimente o cursor da brainnet','mova seu mouse próprio em qualquer direção','mova o seu cursor virtual'])
def test_own_cursor_route(text):
    assert cursor_intent(text)=='any'
    assert cursor_intent('mova o mouse em qualquer direção') is None
    assert cursor_intent('não mova seu próprio mouse') is None


def test_local_cursor_repeated_move_changes_position():
    p=next_point(800,600,None,'any')
    q=next_point(800,600,p,'any')
    assert p['before']==[400,300] and q['before']==[p['x'],p['y']]
    assert q['x']!=p['x']


def test_cursor_routes_only_browser_local_operations():
    b=make_bridge();b._embedded_browser=Mock();c=ctx()
    pending={}
    modes=[]
    def call(action,key=None,data=None):
        if action=='active_context':return c
        if action=='local_motor_start':
            pending.update(data);modes.append(data['mode'])
            return {'ok':True,'status':'PENDING','request_id':'job'}
        if action=='local_motor_poll':
            return {'ok':True,'status':'OBSERVED','url':c['url'],'width':800,'height':600}
        if action=='pointer_job_start':
            pending.update(data);modes.append(data['mode'])
            return {'ok':True,'status':'PENDING','request_id':'path'}
        return {'ok':True,'status':'PATH_OBSERVED','trajectory':pending['points'],'events_dispatched':len(pending['points'])-1}
    b._embedded_browser.call.side_effect=call
    r=b._send_command_impl('mova seu próprio mouse em qualquer direção')
    assert r['status']=='EFFECT_VERIFIED'
    assert r['browser_cursor']['physical_input_dispatched'] is False
    assert r['browser_cursor']['pixels_verified'] is False
    assert modes==['viewport','pointer_path']
    assert r['browser_cursor']['before']==[400,300]
    assert r['browser_cursor']['after']==[480,300]
    assert len(r['browser_cursor']['trajectory'])>10



def test_cursor_missing_native_context_does_not_use_os_mouse():
    b=make_bridge()
    r=b._send_command_impl('mova seu próprio mouse em qualquer direção')
    assert r['status']=='TARGET_REQUIRED' and not r['dispatched']


def test_fixed_scripts_embed_query_as_data_only():
    script=script_for('search_submit','https://example.org/',{'query':'"); alert(1); //','signature':'observed'})
    assert '\\"' in script and 'c.button.click()' in script
    with pytest.raises(ValueError):script_for('eval','https://example.org/',{})


def test_marker_acknowledgement_must_match_measured_coordinates():
    from browser_local_motor import marker_matches,cursor_trajectory
    point=next_point(800,600,None,'direita')
    assert not marker_matches({'ok':True,'status':'MARKER_POSITION_OBSERVED','x':400,'y':300},point)
    assert marker_matches({'ok':True,'status':'MARKER_POSITION_OBSERVED','x':480,'y':300},point)
    frames=cursor_trajectory(point)
    assert [f['x'] for f in frames]==[416,432,448,464,480]


def test_explicit_local_click_routes_to_observed_cursor_without_windows_input():
    b=make_bridge();b._embedded_browser=Mock();c=ctx()
    b._embedded_browser.call.side_effect=[c,
        {'ok':True,'status':'PENDING','request_id':'viewport'},
        {'ok':True,'status':'OBSERVED','url':c['url'],'width':800,'height':600,
         'previous':{'x':420,'y':300,'width':800,'height':600}},
        {'ok':True,'status':'PENDING','request_id':'event'},
        {'ok':True,'status':'EVENT_DISPATCHED','events_dispatched':2}]
    r=b._send_command_impl('clique direito com seu mouse próprio')
    assert r['status']=='BROWSER_REQUESTED'
    assert not r['browser_cursor']['physical_input_dispatched']
    assert not r['browser_cursor']['goal_verified']
    call=b._embedded_browser.call.call_args_list[-2]
    assert call.args[0]=='pointer_job_start'
    assert call.args[2]['gesture']=='click_direito'
    assert call.args[2]['x']==420


def test_cursor_fade_preserves_measurable_geometry():
    script=script_for('marker','https://example.org/',{'x':20,'y':30,'width':800,'height':600})
    assert "'opacity','0.2','important'" in script and '1200' in script
    assert "'opacity','0','important'" in script and '2600' in script
    assert 'pointer-events:none' in script and 'getBoundingClientRect' in script
    assert 'MARKER_POSITION_OBSERVED' in script
    assert 'requestAnimationFrame' not in script



@pytest.mark.parametrize('changed',[False,True])
def test_browser_projection_revalidates_context_and_updates_owned_registry(changed):
    from global_proprioception import GlobalProprioception
    from types import SimpleNamespace
    from temporal_evidence import TemporalEvidence
    b=make_bridge();b._embedded_browser=Mock()
    registry=GlobalProprioception()
    registry.record_agent((100,100),adapter='WINDOWS_VISUAL')
    b._global_proprioception=registry
    b._own_pointer_position=(100,100)
    temporal=TemporalEvidence()
    b._kernel.vsa=SimpleNamespace(wave_monitor=SimpleNamespace(temporal=temporal))
    c={**ctx(),'screen_rect':(0,0,800,600)}
    pending={};reads=[]
    def call(action,key=None,data=None):
        if action=='active_context':
            reads.append(1)
            return {**c,'generation':4} if changed and len(reads)>1 else c
        if action=='local_motor_start':
            return {'ok':True,'status':'PENDING','request_id':'viewport'}
        if action=='local_motor_poll':
            return {'ok':True,'status':'OBSERVED','url':c['url'],'width':800,'height':600}
        if action=='pointer_job_start':
            pending.update(data)
            return {'ok':True,'status':'PENDING','request_id':'path'}
        assert action=='pointer_job_poll'
        return {'ok':True,'status':'PATH_OBSERVED','trajectory':pending['points'],'events_dispatched':len(pending['points'])-1}
    b._embedded_browser.call.side_effect=call
    r=b._move_browser_cursor('direita')
    assert r['status']=='EFFECT_VERIFIED'  # local path, not page effect
    assert r['browser_cursor']['global_projection_verified'] is (not changed)
    agent=registry.snapshot()['cursors'][1]
    assert agent['adapter']=='CHROMIUM_CDP'
    assert b._own_pointer_position==agent['position']
    assert (b._own_pointer_position is None) is changed
    assert agent['coordinate_space']==('BROWSER_CSS_VIEWPORT' if changed else 'WIN32_SCREEN')
    assert not r['browser_cursor']['physical_input_dispatched']
    assert temporal.snapshot()['channels']['host_verification']['status']=='OBSERVED'
