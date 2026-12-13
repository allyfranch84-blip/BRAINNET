from conversation_router import conversation_prompt

def test_markdown_and_depth_are_explicit():
    deep = conversation_prompt('Quem foi Dom Pedro I?', [], effort='DEEP')
    fast = conversation_prompt('Quem foi Dom Pedro I?', [], effort='FAST')
    assert 'Markdown' in deep and 'não invente datas' in deep
    assert 'vários parágrafos' in deep and 'Seja conciso' in fast
    assert 'Quem foi Dom Pedro I?' in deep

def test_history_preserves_current_request_and_is_bounded():
    prompt = conversation_prompt('Pergunta nova', [{'role':'user','text':str(i)} for i in range(20)])
    assert 'Pergunta nova' in prompt
    assert '"text": "0"' not in prompt
    assert '"text": "19"' in prompt


def test_auto_independent_questions_do_not_require_situated_deliberation():
    from conversation_policy import automatic_independent_question
    for question in ('como fazer salada?', 'como fazer macarrão', 'como faser salada?'):
        assert automatic_independent_question(question)
    for question in ('abra o Paint', 'não clique no botão Enviar',
                     'o que está no monitor 2?', 'onde fica o botão Nova conversa na BRAINNET?',
                     'como fazer salada? depois abra o Paint',
                     'como fazer salada; abra o Paint'):
        assert not automatic_independent_question(question)


def _hybrid_fixture():
    history=[{'role':'user' if i%2==0 else 'ai','id':str(i),
              'text':('Texto histórico '+str(i)+' ') * 35} for i in range(12)]
    working={'turns':[{'source_id':'0','user_excerpt':'Limite de memória Dell'}],
             'evidence':[{'source_id':'0','kind':'constraint','quote':'Limite de memória Dell: 8 GB'}],
             'facts_verified':False,'action_authorized':False}
    return history,working


def test_hybrid_context_smaller_with_older_relevant_anchor():
    from conversation_router import hybrid_conversation_prompt
    history,working=_hybrid_fixture()
    q='Considere o limite de memória Dell neste plano'
    baseline,_=hybrid_conversation_prompt(q,history,working,compact=False)
    prompt,receipt=hybrid_conversation_prompt(q,history,working,compact=True)
    assert receipt['mode']=='HYBRID_WINDOW'
    assert receipt['projected_prompt_bytes'] < receipt['baseline_prompt_bytes']
    assert len(prompt.encode('utf-8')) < len(baseline.encode('utf-8'))
    assert 'Limite de memória Dell: 8 GB' in prompt
    assert 'Texto histórico 11' in prompt and 'Texto histórico 1 ' not in prompt
    assert prompt.endswith('Resposta:') and q in prompt
    assert not receipt['kv_replaced'] and not receipt['action_authorized']
    assert len(history)==12


def test_hybrid_preserves_full_window_on_ambiguous_or_unanchored_request():
    from conversation_router import hybrid_conversation_prompt
    history,working=_hybrid_fixture()
    for q,memory in [('Continue a resposta anterior',working),
                     ('Considere o limite de memória Dell',{}),
                     ('Quais são as propriedades dos planetas?',working)]:
        prompt,receipt=hybrid_conversation_prompt(q,history,memory,compact=True)
        assert receipt['mode']=='FULL_WINDOW'
        assert 'Texto histórico 1 ' in prompt
        assert prompt.endswith('Resposta:')


def test_hybrid_rejects_recent_only_and_unbound_anchor_for_compaction():
    from conversation_router import hybrid_conversation_prompt
    history,working=_hybrid_fixture()
    for sid in ('8','missing'):
        w={**working,'evidence':[{**working['evidence'][0],'source_id':sid}]}
        if sid=='8':
            w['turns']=[{'source_id':'8'}]
        _,receipt=hybrid_conversation_prompt('Considere o limite de memória Dell',history,w,compact=True)
        assert receipt['mode']=='FULL_WINDOW'



def test_integrated_memory_policy_auto_and_explicit_rollback():
    from conversation_policy import hybrid_memory_policy
    assert hybrid_memory_policy('auto','chat',[],'FAST',settings={})=={
        'compact':True,'turboquant':True,'qfhrr_bits':6}
    assert hybrid_memory_policy('auto','chat',[],'DEEP',settings={})['qfhrr_bits']==8
    for mode,scope,notes in [('llm','chat',[]),('memoria','chat',[]),('auto',None,[]),('auto','chat',['note'])]:
        assert hybrid_memory_policy(mode,scope,notes,'BALANCED',settings={})=={
            'compact':False,'turboquant':False,'qfhrr_bits':None}
    assert hybrid_memory_policy('auto','chat',[],'FAST',settings={'BRAINNET_HYBRID_CONTEXT':'0'})=={
        'compact':False,'turboquant':False,'qfhrr_bits':None}
    assert hybrid_memory_policy('auto','chat',[],'FAST',settings={'BRAINNET_HYBRID_CONTEXT':'0',
        'BRAINNET_TURBOQUANT_CONTEXT':'1','BRAINNET_QFHRR_RECALL':'4'})=={
        'compact':False,'turboquant':True,'qfhrr_bits':4}
    assert hybrid_memory_policy('auto','chat',[],'FAST',settings={'BRAINNET_TURBOQUANT_CONTEXT':'0',
        'BRAINNET_QFHRR_RECALL':'0'})=={'compact':True,'turboquant':False,'qfhrr_bits':None}
