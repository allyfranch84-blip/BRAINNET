from types import SimpleNamespace as NS
from unittest.mock import Mock
import pytest
from operational_self import operational_state,model_context,capability_query,report
from cognitive_artifact_intent import observed_visual_source,artifact_intent
from browser_task_plan import grounded_fast_path
from screen_visual_projection import render_sample

def bridge():
    return NS(_kernel=NS(minimal_mode=True,perceptual_present=object(),get_foveal_attention=Mock(),eye=object()),
        _window=object(),_embedded_browser=None,_move_desktop_cursor=Mock(),_move_browser_cursor=Mock(),
        _translate_desktop_goal=Mock(),_read_visible_content=Mock(),_generate_explanatory_visual=Mock(),
        _draw_situated_browser=Mock(),_internal_browser_command=Mock(),_read_contextual_browser=Mock())

def test_self_projection_live_preconditions_without_running_tools():
    b=bridge();s=operational_state(b,'qwen2.5:7b')
    assert s['model']=='qwen2.5:7b'
    assert s['capabilities']['desktop_cursor']['status']=='AVAILABLE_TO_REQUEST'
    assert s['capabilities']['browser_cursor']['status']=='REGISTERED_PRECONDITION_MISSING'
    assert s['capabilities']['desktop_cursor_click']['status']=='NO_GENERAL_ADAPTER'
    assert not s['action_authorized'] and not s['effect_verified']
    b._move_desktop_cursor.assert_not_called();b._kernel.get_foveal_attention.assert_not_called()
    b._window=None
    assert operational_state(b)['capabilities']['desktop_cursor']['status']=='REGISTERED_PRECONDITION_MISSING'

def test_actual_selected_model_in_prompt():
    p=model_context(bridge(),'qwen3:4b-instruct')
    assert 'qwen3:4b-instruct' in p and 'agent_0' in p and 'NO_GENERAL_ADAPTER' in p
    assert 'não equivale a clique' in p

@pytest.mark.parametrize('q',['quais capacidade você tem?','Quais são suas capacidades?','O que você consegue fazer?','/capacidades'])
def test_capability_question_read_only(q):
    assert capability_query(q)
    assert grounded_fast_path(q)
    b=bridge();r=report(b,{'model':'qwen2.5:7b','automatic':True})
    assert 'qwen2.5:7b' in r['reply'] and 'seleção automática' in r['reply']
    assert not r['dispatched'];b._move_desktop_cursor.assert_not_called()

@pytest.mark.parametrize('q',['Quais capacidades você tem e clique em YouTube','não mova o mouse','que ferramentas existem para desenhar?'])
def test_not_a_self_report(q):
    assert not capability_query(q)

@pytest.mark.parametrize('q',['faça um diagrama explicando os estágios da água, liquido, gasoso, solido',
    'mova seu cursor para a direita','desenhe o monitor 1','desenhe o que você vê na tela','clique em YouTube'])
def test_existing_typed_capability_precedes_generic_web_intent(q):
    assert grounded_fast_path(q)

def test_monitor_source_not_browser():
    assert observed_visual_source('desenhe o monitor 1')=='monitor:1'
    assert artifact_intent('desenhe o monitor 1').kind=='observed_visual'
    assert observed_visual_source('desenhe o que você vê na tela')=='screen'
    assert observed_visual_source('desenhe o que está no navegador')=='browser'
    assert observed_visual_source('desenhe um círculo no monitor 1') is None

def test_screen_projection_uses_only_observed_rectangles():
    sample={'status':'OBSERVED_SAMPLE','rows':[{'rect':(2000,50,2100,80),'text':'private'},
                                             {'rect':(0,0,80,20),'text':'other monitor'}]}
    visual=render_sample(sample,(1920,0,3520,900),2)
    assert len(visual['shapes'])==2 and visual['title'].startswith('DISPLAY2')
    assert 'private' not in str(visual)
    assert render_sample({**sample,'status':'TARGET_CHANGED'},(1920,0,3520,900),2) is None
    assert render_sample({'status':'OBSERVED_SAMPLE','rows':[]},(1920,0,3520,900),2) is None

def test_conversation_prompt_no_persona_forced_or_capability_denial():
    from conversation_router import conversation_prompt
    p=conversation_prompt('quem é você?',[])
    assert 'modelo de linguagem integrado' in p
    assert 'rota de diagramas' in p and 'Não negue' in p
