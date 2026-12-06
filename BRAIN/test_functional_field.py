"""Held-out structural scenes; none are real websites or private data."""
from control_affordance import field_function,functional_field_candidates
from situated_web_intent import functional_field_request

def test_field_functions():
    base={'kind':'editable','role':'textbox','multiline':True,'label':'','placeholder':''}
    send={'role':'button','label':'Enviar mensagem'}
    a={**base,'placeholder':'Escreva uma mensagem','nearby_controls':[send]}
    b={**base,'placeholder':'Ask anything','nearby_controls':[{'role':'button','label':'Attach file'}]}
    c={**base,'structure':{'conversation_log':True},'nearby_controls':[send]}
    search={**a,'kind':'search'}
    contact={**a,'structure':{'form_role':'form','editable_count':3}}
    editor={**a,'nearby_controls':[send,{'role':'button','label':'Negrito'}]}
    assert all(field_function(row)['concept']=='message_composer' for row in (a,b,c))
    assert field_function(search)['concept']=='search_query'
    assert field_function(contact)['concept']=='form_field'
    assert field_function(editor)['concept']=='document_editor'
    assert field_function({**base,'nearby_controls':[send]})['concept']=='text_entry'
    assert functional_field_candidates([search,a,contact],'message_composer')==[a]
    assert len(functional_field_candidates([a,b],'message_composer'))==2

def test_reference_separates_function_and_label():
    for request in ('clique na barra de chat','clique na caixa de mensagens','clique no campo onde escrevo mensagens'):
        assert functional_field_request(request)=={'concept':'message_composer','label':None}
    assert functional_field_request('clique na barra de chat onde está escrito Peça ao Gemini')=={'concept':'message_composer','label':'Peça ao Gemini'}
    assert functional_field_request('clique na barra de pesquisa')['concept']=='search_query'
    assert functional_field_request('não clique na barra de chat') is None
    assert functional_field_request('clique na barra de chat e envie dados') is None

def test_empty_conversation_interface():
    from browser_context_read import describe_interface,interface_read_intent
    from control_affordance import functional_field_candidates
    field={'id':1,'kind':'editable','role':'textbox','multiline':True,'label':'','placeholder':'Digite @ para ver mais',
           'nearby_controls':[{'role':'button','label':'Microfone'}]}
    probe={'ok':True,'status':'OBSERVED','fields':[field],'title':'Synthetic assistant','headings':['Welcome'],
           'mode_controls':[{'label':'Chat','role':'button','selected':False},{'label':'Tasks','role':'button','selected':False}]}
    scene,answer=describe_interface(probe,[{'text':'Uma IA pode cometer erros.'}])
    assert scene['kind']=='conversation_interface' and scene['ai_context_hypothesis']
    assert scene['action_authorized'] is False and scene['function_verified'] is False
    assert functional_field_candidates([field],'message_composer',probe)==[field]
    assert functional_field_candidates([field],'message_composer',{**probe,'mode_controls':[]})==[]
    search={**field,'kind':'search'}
    assert describe_interface({**probe,'fields':[search]})[0]['kind']=='interface_unclassified'
    assert interface_read_intent('o que está na tela?') and interface_read_intent('o que está no navegador interno?')
    assert not interface_read_intent('o que está escrito na tela?')
