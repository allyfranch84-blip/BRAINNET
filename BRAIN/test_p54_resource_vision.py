import io,json
from unittest.mock import Mock
from PIL import Image
from conversation_policy import public_question,choose_model,conversation_seconds
from foveal_readout import sample_visible_text,monitor_rect,resolve_window
import research_sources as sources

def test_public_question_policy():
    assert public_question('Quem foi Dom Pedro I?')
    assert public_question('O que é fotossíntese?')
    assert not public_question('O que é meu arquivo?')
    assert not public_question('O que está no monitor 1?')

def test_model_selection_is_bounded_to_catalog():
    assert choose_model(['qwen2.5:1.5b','qwen3:4b-instruct'],'DEEP','fallback')=='qwen3:4b-instruct'
    assert choose_model(['nomic-embed-text:latest'],'DEEP','fallback')=='fallback'
    assert conversation_seconds('DEEP')>60

def test_evidence_reuse_does_not_call_source_again(monkeypatch):
    sources._evidence_cache.clear()
    fn=Mock(return_value=[{'title':'X','extract':'texto','url':'https://pt.wikipedia.org/?curid=1'}])
    monkeypatch.setattr(sources,'wikipedia_extracts',fn)
    first,hit=sources.cached_wikipedia_extracts('X')
    assert not hit
    second,hit=sources.cached_wikipedia_extracts('X')
    assert hit and second==first and fn.call_count==1
    sources.cached_wikipedia_extracts('X',fresh=True)
    assert fn.call_count==2
    sources._evidence_cache.clear()

def test_visual_readout_uses_bounded_actual_regions():
    vision=Mock()
    rect=(-640,0,0,360)
    vision.capture_screen_region.side_effect=lambda q:Image.new('RGB',(q[2]-q[0],q[3]-q[1]))
    vision.extrair_texto_e_coordenadas.return_value=[{'texto':'Arquivo','x':1,'y':2,'w':20,'h':12,'confianca':.9}]
    result=sample_visible_text(vision,rect,revalidate=lambda:True,max_regions=1,authorized=True)
    assert result['status']=='OBSERVED_SAMPLE' and result['rows'][0]['text']=='Arquivo'
    assert result['pixels']==640*180 and not result['action_authorized']
    assert vision.capture_screen_region.call_count==1

def test_visual_readout_discards_changed_context():
    vision=Mock()
    vision.capture_screen_region.return_value=Image.new('RGB',(100,100))
    state=iter([True,False])
    result=sample_visible_text(vision,(0,0,100,100),revalidate=lambda:next(state),authorized=True)
    assert result['status']=='TARGET_CHANGED' and not result['rows']
    vision.extrair_texto_e_coordenadas.assert_not_called()

def test_natural_visual_route_bypasses_motor_and_model():
    from test_v97r22_production import make_bridge
    bridge=make_bridge()
    bridge._read_visible_content=Mock(return_value={'status':'OBSERVED_SAMPLE','reply':'ok'})
    assert bridge._send_command_impl('O que está escrito no monitor 1?')['status']=='OBSERVED_SAMPLE'
    bridge._read_visible_content.assert_called_once_with(number=1)


def test_existing_monitor_question_now_requests_visual_scene(monkeypatch):
    from test_v97r22_production import make_bridge
    bridge=make_bridge()
    bridge._read_visible_content=Mock(side_effect=AssertionError('no legacy OCR dump'))
    scene=Mock(return_value={'status':'VISUAL_HYPOTHESIS','reply':'ok'})
    monkeypatch.setattr('visual_attention.observe_screen_scene',scene)
    assert bridge._send_command_impl('o que está no monitor 1?')['status']=='VISUAL_HYPOTHESIS'
    assert scene.call_args.args[1]=={'number':1}
    bridge._read_visible_content.assert_not_called()
