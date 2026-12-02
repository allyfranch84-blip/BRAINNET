from unittest.mock import Mock
import pytest
from own_cursor import own_cursor_intent,desktop_path,screen_to_browser,browser_to_screen
from test_v97r22_production import make_bridge

@pytest.mark.parametrize('text',[
    'mova o cursor 100 pixeis para baixo','mova o mouse para baixo 100 pixels',
    'mova seu cursor 100 px para baixo','mova seu próprio mouse 100 pixels para baixo'])
def test_relative_language_routes_to_owned_cursor(text):
    assert own_cursor_intent(text)=={'gesture':'baixo','distance':100,'scope':'auto'}

def test_scope_and_negation():
    assert own_cursor_intent('Mova seu próprio mouse para a direita no Windows')['scope']=='desktop'
    assert own_cursor_intent('Faça um círculo com seu próprio mouse no navegador interno')['scope']=='browser'
    assert own_cursor_intent('não mova o cursor 100 pixels para baixo') is None
    assert own_cursor_intent('como mover o mouse?') is None
    assert own_cursor_intent('mova o mouse físico') is None

def test_global_position_independent_and_cross_monitor():
    rects=[(-800,0,0,600),(0,0,800,600)]
    points=desktop_path(rects,(-30,200),'direita',100)
    assert points[0]==(-30,200) and points[-1]==(70,200)
    assert desktop_path(rects,None,'baixo',100)[0]==(400,300)
    with pytest.raises(ValueError):desktop_path([(-800,0,-20,600),(0,0,800,600)],(-30,200),'direita',100)

@pytest.mark.parametrize('shape',['circulo','quadrado','triangulo'])
def test_global_shape_geometry(shape):
    points=desktop_path([(-800,0,0,600)],(-400,300),shape)
    assert len(set(points))>20
    assert points[0]==(-400,300)
    assert points[-1] in points[1:-1]
    assert all(-800<=x<0 and 0<=y<600 for x,y in points)

def test_projection_between_browser_and_desktop():
    rect=(-600,100,600,1000)
    p=screen_to_browser((0,550),rect,800,600)
    assert p=={'x':400,'y':300,'width':800,'height':600}
    assert browser_to_screen((p['x'],p['y']),rect,800,600)==(0,550)
    assert screen_to_browser((800,550),rect,800,600) is None

def test_regression_100_pixels_never_enters_physical_motor():
    b=make_bridge()
    b._move_desktop_cursor=Mock(return_value={'status':'EFFECT_VERIFIED','reply':'own'})
    b._execute_semantic_motor=Mock(side_effect=AssertionError('physical fallback'))
    b._move_browser_cursor=Mock(side_effect=AssertionError('generic pixel unit is desktop'))
    b._embedded_browser=Mock(active='web-test')
    result=b._send_command_impl('mova o cursor 100 pixeis para baixo')
    assert result['status']=='EFFECT_VERIFIED'
    b._move_desktop_cursor.assert_called_once_with('baixo',100)
    b._execute_semantic_motor.assert_not_called()

def test_no_native_host_no_physical_fallback():
    b=make_bridge()
    b._execute_semantic_motor=Mock(side_effect=AssertionError('physical fallback'))
    r=b._send_command_impl('Mova seu próprio mouse para a direita')
    assert r['status']=='TARGET_REQUIRED' and not r['dispatched']
    b._execute_semantic_motor.assert_not_called()

def test_desktop_event_without_adapter_fails_closed():
    b=make_bridge()
    result=b._send_command_impl('clique direito com seu mouse próprio no Windows')
    assert result['status']=='TARGET_REQUIRED' and not result['dispatched']
