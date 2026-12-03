import pytest
from browser_pointer_gesture import gesture_intent,path_for,validate_path,event_plan

@pytest.mark.parametrize('shape',['circulo','quadrado','triangulo'])
def test_closed_shape_trajectory(shape):
    points=path_for(800,600,{'x':400,'y':300,'width':800,'height':600},shape)
    assert validate_path(points,800,600)
    assert len(points)>30
    assert points[0]==[400,300]
    assert points[-1] in points[1:-1]

def test_motion_is_bounded_and_dense():
    points=path_for(800,600,None,'direita')
    assert validate_path(points,800,600)
    assert points[-1]==[480,300]
    assert len(points)>10

@pytest.mark.parametrize('text,expected',[
    ('faça um círculo com seu próprio mouse','circulo'),
    ('desenhe um quadrado com o cursor virtual','quadrado'),
    ('mova seu mouse próprio em forma de triângulo','triangulo'),
    ('clique com o botão direito','click_direito'),
    ('dê um clique esquerdo','click_esquerdo'),
    ('role a página para baixo','scroll_baixo')])
def test_gesture_intent(text,expected):
    assert gesture_intent(text)==expected

def test_no_execution_for_questions_negation_or_compound():
    for text in ['como fazer um círculo com seu próprio mouse?','não clique direito','clique esquerdo e envie dados']:
        assert gesture_intent(text) is None

def test_click_releases_and_scroll_direction():
    for action in ('click_direito','click_esquerdo'):
        events=event_plan(action,30,40)
        assert events[0]['type']=='mousePressed'
        assert events[1]['type']=='mouseReleased' and events[1]['buttons']==0
    assert event_plan('scroll_cima',30,40)[0]['deltaY']<0
    assert event_plan('scroll_baixo',30,40)[0]['deltaY']>0


def test_generic_target_path_finishes_at_observed_point():
    from browser_pointer_gesture import path_to_point
    point={'x':21,'y':410,'width':800,'height':600}
    points=path_to_point(point,{'x':700,'y':10,'width':800,'height':600})
    assert points[0]==[700,10] and points[-1]==[21,410]
    assert validate_path(points,800,600)

def test_link_guard_script_uses_current_hit_and_literal_href():
    from browser_local_motor import script_for
    script=script_for('link_hit','https://example.org/',{'x':10,'y':20,'href':'https://vendor.org/'})
    assert 'elementFromPoint(args.x,args.y)' in script
    assert 'a.href===args.href' in script
    assert '__ARGS__' not in script and '__VIEWPORT__' not in script
