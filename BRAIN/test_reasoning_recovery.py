"""Recovery policy tests without Ollama, GUI, GPU or operational databases."""
import threading
import time

from adaptive_resource_controller import ExecutionLimits, SharedTaskBudget
from conversation_policy import reasoning_recovery_cap, reasoning_recovery_prompt
from conversation_router import conversation_prompt, conversation_messages

def budget(tokens=2048,calls=2,seconds=60):
    return SharedTaskBudget('test','BALANCED',time.monotonic()+seconds,
        threading.Event(),ExecutionLimits(1,calls,1,tokens))

def test_recovery_requires_terminal_and_remaining_budget():
    b=budget()
    op=b.begin_inference(estimated_tokens=1400)
    assert reasoning_recovery_cap(b)==0
    b.finish_inference(op,confirmed=True)
    assert reasoning_recovery_cap(b)==648
    b.begin_inference(estimated_tokens=648)
    assert reasoning_recovery_cap(b)==0

def test_recovery_blocks_cancel_expiry_unconfirmed_or_exhausted():
    for b in (budget(seconds=2),budget(tokens=127),budget(calls=0)):
        assert reasoning_recovery_cap(b)==0
    b=budget()
    b.cancellation_event.set()
    assert reasoning_recovery_cap(b)==0
    b=budget()
    op=b.begin_inference(estimated_tokens=300)
    b.finish_inference(op,confirmed=False)
    assert reasoning_recovery_cap(b)==0

def test_recovery_prompt_preserves_literal_question_without_runtime_dump():
    assert 'como fazer macarrão' in reasoning_recovery_prompt('como fazer macarrão')
    assert 'desktop_cursor' not in reasoning_recovery_prompt('como fazer macarrão')

def test_leaked_reasoning_remains_in_archive_but_not_model_context():
    history=[{'role':'ai','text':'Thinking Process: private diagnostic'},
             {'role':'user','text':'pedido anterior'}]
    assert 'private diagnostic' not in conversation_prompt('oi',history)
    assert all('private diagnostic' not in row['content'] for row in conversation_messages('oi',history))
    assert history[0]['text'].startswith('Thinking Process:')

def test_continue_discourse_partial_with_receipt_and_no_action_authority():
    from conversation_policy import continuation_prompt
    text="Motor transforma energia.\n\n**Lacunas identificadas:** mecanismo\n\n**Resposta parcial:** cobertura estrutural insuficiente para a profundidade solicitada.\n\n---\nMOAC.V2.1 · modo auto"
    rows=[{'role':'user','text':'como funciona um motor'},{'role':'ai','text':text,'resultStatus':'INCOMPLETE'}]
    result=continuation_prompt(rows)
    assert 'como funciona um motor' in result and 'Motor transforma energia' in result
    assert 'MOAC.V2.1' not in result
    assert 'não execute ações' in result
    assert continuation_prompt([{'role':'user','text':'abra o navegador'},rows[1]]) is None

def test_continue_cancelled_text_not_procedural_preview():
    from conversation_policy import continuation_prompt
    user={'role':'user','text':'explique como funciona um motor'}
    row={'role':'ai','resultStatus':'CANCELLED','text':'Motor transforma energia.\n\n*Resposta interrompida pelo usuário; conteúdo parcial.*'}
    assert continuation_prompt([user,row])
    assert continuation_prompt([user,{**row,'text':'rascunho\n\n*Prévia procedural interrompida; conteúdo não verificado.*'}]) is None

def test_continue_truncated_text_with_technical_footer():
    from conversation_policy import continuation_prompt
    assert continuation_prompt([{'role':'user','text':'explique eletricidade'},
        {'role':'ai','resultStatus':'INCOMPLETE','text':'Uma corrente elétrica...\n\n⚠️ Resposta interrompida pelo limite de geração.\n\n---\nMOAC.V2.1 · modo auto'}])

def test_archive_model_receipt_is_correlated_and_drops_raw_neural_text():
    from cognitive_trace import archive_projection
    task='a'*32
    trace={'schema':'OC.1','task_id':task,'events':[{'kind':'model_selected','state':'INFERENCE_RUNNING',
        'model':'qwen3:4b-instruct','summary':'Gerar explicação','timestamp':1,'thinking':'não arquivar','prompt':'não arquivar'}]}
    stored=archive_projection(trace,task)
    assert stored['events'][0]['model']=='qwen3:4b-instruct'
    assert 'thinking' not in stored['events'][0] and 'prompt' not in stored['events'][0]
    assert archive_projection(trace,'b'*32) is None
