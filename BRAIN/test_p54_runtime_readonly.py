from types import SimpleNamespace
from unittest.mock import Mock, patch

from conversation_router import conversation_prompt, conversation_messages
from perceptual_present import describe_focus


def test_conversation_prompt_contains_question_and_history():
    prompt = conversation_prompt('Quem foi Dom Pedro I?', [{'role':'user','text':'Olá'}])
    assert isinstance(prompt,str) and 'Quem foi Dom Pedro I?' in prompt and 'Olá' in prompt
    assert conversation_messages('Oi', [])[-1]['content'] == 'Oi'


def test_focus_is_read_only_and_does_not_use_last_external():
    snapshot = {'focus_state':'OBSERVED','foreground':10,
        'channels':{'spatial':{'status':'OBSERVED'},'windows':{'status':'OBSERVED'}},
        'windows':[{'hwnd':10,'pid':20,'app':'ChatGPT.exe'}],
        'last_external':{'hwnd':99,'app':'old.exe'}}
    result = describe_focus(snapshot)
    assert result['status']=='OBSERVED' and 'ChatGPT.exe' in result['reply']
    assert 'old.exe' not in result['reply'] and not result['dispatched']
    snapshot['channels']['spatial']['status']='STALE'
    assert describe_focus(snapshot)['status']=='UNAVAILABLE'


def test_minimal_focus_route_bypasses_inference():
    from test_v97r22_production import make_bridge
    bridge = make_bridge()
    bridge._kernel.minimal_mode = True
    bridge._kernel.perceptual_present = SimpleNamespace(snapshot=lambda: {
        'focus_state':'OBSERVED','foreground':10,
        'channels':{'spatial':{'status':'OBSERVED'},'windows':{'status':'OBSERVED'}},
        'windows':[{'hwnd':10,'pid':20,'app':'notepad.exe'}]})
    bridge._budgeted_conversation = Mock(side_effect=AssertionError('no inference'))
    assert 'notepad.exe' in bridge._send_command_impl('oque está em foco?')['reply']
    bridge._budgeted_conversation.assert_not_called()


def test_explicit_foveal_route_available_in_minimal_profile():
    from test_v97r22_production import make_bridge
    bridge = make_bridge()
    bridge._kernel.minimal_mode = True
    bridge._foveal_readonly_command = Mock(return_value={'status':'TEXT_CANDIDATE','reply':'ok'})
    assert bridge._send_command_impl('/fovea texto 10 20 Salvar')['status']=='TEXT_CANDIDATE'
    bridge._foveal_readonly_command.assert_called_once_with('/fovea texto 10 20 Salvar')


def test_lazy_foveal_component_does_not_start_scanner():
    from BRAINNET import BrainnetKernel
    import threading
    kernel = BrainnetKernel.__new__(BrainnetKernel)
    kernel._foveal_init_lock = threading.Lock()
    kernel.visual_attention = None
    kernel.spatial_concept_memory = None
    with patch('BRAINNET.RealVisionEngine') as factory:
        first = kernel.get_foveal_attention()
        assert kernel.get_foveal_attention() is first
        factory.assert_called_once()
        assert not first._running
        factory.return_value.capture_screen_region.assert_not_called()
