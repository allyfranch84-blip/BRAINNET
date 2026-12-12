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
