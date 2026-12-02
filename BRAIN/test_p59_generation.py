from unittest.mock import Mock
from conversation_policy import conversation_generation, continuation_prompt, CONTINUE_COMMAND, PARTIAL_MARKERS
import workspace_chat_archive as archive


def test_extended_generation_reserves_output_and_context():
    for effort, expected in [('FAST',1024),('BALANCED',4096),('DEEP',8192)]:
        cfg=conversation_generation(effort)
        assert cfg['num_predict']==expected
        assert cfg['num_ctx']>=2*expected
        assert cfg['timeout']>0


def test_continuation_only_for_latest_incomplete_conversation():
    rows=[{'role':'user','text':'Explique memória'},
          {'role':'ai','text':'Parágrafo anterior.\n\n'+PARTIAL_MARKERS[0],'resultStatus':'INCOMPLETE'}]
    prompt=continuation_prompt(rows)
    assert 'Explique memória' in prompt and 'Parágrafo anterior.' in prompt
    assert PARTIAL_MARKERS[0] not in prompt and 'não execute ações' in prompt
    assert continuation_prompt(rows+[{'role':'ai','text':'OK','resultStatus':'CONVERSATION'}]) is None
    assert continuation_prompt([rows[0],{**rows[1],'resultStatus':'CONVERSATION'}]) is None


def test_continuation_archive_preserves_end_of_partial():
    rows=[{'role':'user','text':'Explique'},
          {'role':'ai','text':'x'*9000+' final anterior.\n\n'+PARTIAL_MARKERS[1],'resultStatus':'INCOMPLETE'}]
    restored=archive.history(rows)
    assert len(restored[-1]['text'])==6000
    assert 'final anterior.' in continuation_prompt(restored)


def test_continue_route_is_read_only_and_precedes_minimal_guard():
    from test_v97r22_production import make_bridge
    b=make_bridge()
    b._kernel.minimal_mode=True
    b._chat_history=[{'role':'user','text':'Explique'},
                    {'role':'ai','text':'Parcial.\n\n'+PARTIAL_MARKERS[0],'resultStatus':'INCOMPLETE'}]
    b._budgeted_conversation=Mock(return_value='Continuação.')
    result=b._send_command_impl(CONTINUE_COMMAND)
    assert result['reply']=='Continuação.' and result['dispatched'] is False
    assert b._budgeted_conversation.call_count==1
