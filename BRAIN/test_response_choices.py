from response_choices import choice_answer,choice_valid,make_link_choice,public_choice

def test_one_choice_is_bound_to_context_and_chat():
    ctx={'tab_id':'web-test','url':'https://example.org/','generation':2}
    obs={'link_rejection':'sponsored','reference_identity':'hash','visible_ordinal':1,
         '_confirmation_target':{'sponsored':True,'label':'Example'}}
    p=make_link_choice(ctx,'chat',obs,False,clock=lambda:10)
    assert choice_answer('pode clicar',p)==(p['id'],'sim')
    assert choice_answer('não',p)==(p['id'],'nao')
    assert choice_answer('pode clicar?',p) is None
    assert choice_answer('pode clicar e enviar dados',p) is None
    assert choice_valid(p,p['id'],ctx,'chat',clock=lambda:11)
    assert not choice_valid(p,p['id'],{**ctx,'generation':3},'chat',clock=lambda:11)
    assert not choice_valid(p,p['id'],ctx,'other',clock=lambda:11)
    assert not choice_valid(p,p['id'],ctx,'chat',clock=lambda:130)
    assert 'target' not in public_choice(p)
    assert choice_answer('sim',None) is None
    assert make_link_choice(ctx,'chat',{**obs,'link_rejection':'invalid_url'},False) is None
