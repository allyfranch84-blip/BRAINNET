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

def test_semantic_effort_and_deep_text_model_routing():
    from conversation_policy import prose_effort, prose_model, choose_model
    models={'brainnet-qwen35:4b-q4':'TEXT_GENERATION','qwen3:4b-thinking':'TEXT_GENERATION'}
    assert prose_effort('Como funciona um motor?', 'FAST')=='BALANCED'
    assert prose_effort('Explique detalhadamente como funciona um painel solar.', 'FAST')=='DEEP'
    assert prose_effort('Compare motores elétricos e térmicos.', 'FAST')=='DEEP'
    assert prose_effort('clique no chat e escreva oi','FAST')=='FAST'
    assert prose_model(models,'DEEP',None)=='qwen3:4b-thinking'
    assert prose_model(models,'BALANCED',None)=='brainnet-qwen35:4b-q4'
    assert prose_model({'brainnet-qwen35:4b-q4':'TEXT_GENERATION'},'DEEP',None)=='brainnet-qwen35:4b-q4'
    assert choose_model(models,'DEEP',None)=='brainnet-qwen35:4b-q4'

def test_explanatory_prompt_produces_markdown_and_bounded_optional_visual():
    from moac_discourse import fallback_prompt
    from visual_scene import extract_optional_visual
    import json
    prompt=fallback_prompt('Como funciona um painel solar?',[],True)
    assert 'Markdown' in prompt and 'brainnet-viz' in prompt and 'Não invente dados' in prompt
    diagram={'explanation':'Conversão de energia','visual':{'type':'diagram','title':'Efeito fotovoltaico','nodes':[{'id':'a','label':'Fótons'},{'id':'b','label':'Célula fotovoltaica'},{'id':'c','label':'Corrente contínua'}],'edges':[{'from':'a','to':'b'},{'from':'b','to':'c'}]}}
    body,spec=extract_optional_visual('## Princípio\nExplicação.\n\n'+chr(96)*3+'brainnet-viz\n'+json.dumps(diagram)+'\n'+chr(96)*3)
    assert body=='## Princípio\nExplicação.'
    assert spec['type']=='diagram' and len(spec['edges'])==2

def test_unfinished_optional_visual_does_not_replace_explanation():
    from visual_scene import extract_optional_visual
    fence=chr(96)*3
    body,spec=extract_optional_visual('## Explicação\nConteúdo útil.\n'+fence+'brainnet-viz\n{"visual":')
    assert spec is None
    assert body.startswith('## Explicação\nConteúdo útil.')
    assert '{"visual":' not in body

def test_automatic_thinking_is_bounded_without_changing_manual_limits():
    from conversation_policy import thinking_prose_limits,prose_recovery_model
    original={'num_predict':8192,'num_ctx':16384,'timeout':600}
    assert thinking_prose_limits(original,'qwen3:4b-thinking','chat_quality',True)=={'num_predict':2048,'num_ctx':4096,'timeout':420}
    assert thinking_prose_limits(original,'qwen3:4b-thinking','chat_quality',False)==original
    assert thinking_prose_limits(original,'brainnet-qwen35:4b-q4','chat_quality',True)==original
    models={'qwen3:4b-thinking':'TEXT_GENERATION','brainnet-qwen35:4b-q4':'TEXT_GENERATION'}
    assert prose_recovery_model(models,'qwen3:4b-thinking')=='brainnet-qwen35:4b-q4'
    assert prose_recovery_model({'qwen3:4b-thinking':'TEXT_GENERATION'},'qwen3:4b-thinking') is None

def test_recovery_includes_installed_compact_reference_without_reordering():
    from conversation_policy import prose_recovery_model
    failed='qwen3:4b-thinking'
    compact='brainnet-qwen3:0.6b-q8'
    preferred='qwen2.5:1.5b'
    assert prose_recovery_model({failed:'TEXT_GENERATION',compact:'TEXT_GENERATION'},failed)==compact
    assert prose_recovery_model({failed:'TEXT_GENERATION',compact:'EMBEDDING_ONLY'},failed) is None
    assert prose_recovery_model({failed:'TEXT_GENERATION',compact:'NO_COMPLETION'},failed) is None
    assert prose_recovery_model({failed:'TEXT_GENERATION'},failed) is None
    assert prose_recovery_model({compact:'TEXT_GENERATION'},compact) is None
    assert prose_recovery_model({failed:'TEXT_GENERATION',compact:'TEXT_GENERATION',preferred:'TEXT_GENERATION'},failed)==preferred
    assert prose_recovery_model({failed:'TEXT_GENERATION',compact:'UNKNOWN'},failed)==compact

def test_prose_timeout_extends_without_changing_nonprose_or_tokens():
    from conversation_policy import prose_timeout, conversation_seconds, conversation_generation, thinking_prose_limits
    for mode,expected,old in (('FAST',180,45),('BALANCED',480,120),('DEEP',900,240)):
        original=conversation_generation(mode)
        assert prose_timeout(mode,original['timeout'])==expected
        assert conversation_seconds(mode)==old
        assert prose_timeout(mode,1200)==1200
        extended={**original,'timeout':expected}
        assert thinking_prose_limits(extended,'brainnet-qwen3:0.6b-q8','chat_direct',True)==extended
        assert thinking_prose_limits(extended,'qwen3:4b-thinking','chat_direct',False)==extended
        assert thinking_prose_limits(extended,'qwen3:4b-thinking','chat_direct',True)['timeout']==min(420,expected)

def test_visual_stream_flushes_short_text_and_hides_split_fence():
    from conversation_policy import split_visual_stream
    marker=chr(96)*3+'brainnet-viz'
    assert split_visual_stream('Oi',marker)==('Oi','',False)
    assert split_visual_stream('abc'+marker[:2],marker)==('abc',marker[:2],False)
    assert split_visual_stream(marker[:2]+'x',marker)==(marker[:2]+'x','',False)
    for i in range(1,len(marker)):
        visible,pending,hidden=split_visual_stream('Resposta '+marker[:i],marker)
        assert (visible,pending,hidden)==('Resposta ',marker[:i],False)
        assert split_visual_stream(pending+marker[i:]+'{"private":1}',marker)==('','',True)
    assert split_visual_stream('texto'+marker+'{}',marker)==('texto','',True)

def test_social_greeting_uses_real_inference_contract_and_bounded_context():
    from conversation_router import social_greeting,social_conversation,local_conversation
    from inference_backend import InferenceResult,BackendUnavailable
    from unittest.mock import Mock
    for greeting in ("oi","olá","Olá, tudo bem?","bom dia","oi como vai?"):
        assert social_greeting(greeting)
        assert local_conversation(greeting) is None
    for compound in ("oi e abra o navegador","olá, clique no link","/visao monitor 1","boa noite; feche o app"):
        assert not social_greeting(compound)
    infer=Mock(side_effect=[
        InferenceResult("a","compact","Oi! Tudo bem?", "ollama",8,10,"stop"),
        InferenceResult("b","compact","Olá, podemos continuar.", "ollama",8,10,"stop"),
        BackendUnavailable("offline")])
    history=[{"role":"user","text":"ANTIGO_PRIVADO"}]*4+[
        {"role":"user","text":"CONTEXTO_ATUAL"},
        {"role":"ai","text":"Thinking Process: INTERNAL_DIAGNOSTIC"}]
    first=social_conversation("oi",history,infer)
    second=social_conversation("olá",[],infer)
    error=social_conversation("bom dia",[],infer)
    assert first["reply"]=="Oi! Tudo bem?" and second["reply"]=="Olá, podemos continuar."
    assert first["social_conversation"]["model"]=="compact"
    assert first["semantic_learning_blocked"] and not first["dispatched"]
    assert error["status"]=="UNAVAILABLE" and not error["dispatched"]
    assert error["social_conversation"]["attempted"]
    assert social_conversation("oi e abra o navegador",[],infer) is None
    assert infer.call_count==3
    prompt=infer.call_args_list[0].args[0]
    assert "CONTEXTO_ATUAL" in prompt and "INTERNAL_DIAGNOSTIC" not in prompt
    assert infer.call_args_list[0].kwargs=={"return_result":True,"vehicle_stage":"chat_direct","specialist_question":"oi"}
