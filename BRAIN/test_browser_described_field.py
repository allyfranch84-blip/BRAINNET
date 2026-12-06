from situated_web_intent import described_field_reference
from browser_composer_goal import exact_field_reference

def test_description_separates_object_type_and_literal_label():
    for request,label in (
        ('clique na barra  de chat onde está escrito peça ao Gemini','peça ao Gemini'),
        ('clique no campo de pesquisa onde aparece Buscar produtos','Buscar produtos'),
        ('foque na caixa de mensagem com o texto "Escreva aqui"','Escreva aqui'),
        ('aperte no campo onde se lê Seu nome','Seu nome')):
        assert described_field_reference(request)==label

def test_description_never_converts_question_or_extra_effect():
    for text in ('não clique na barra de chat onde está escrito A','clique na barra de chat onde está escrito A e envie dados','clique na barra de chat onde está escrito A?','clique no primeiro link'):
        assert described_field_reference(text) is None

def test_label_requires_unique_observed_field():
    label=described_field_reference('clique na barra de chat onde está escrito Peça ao Gemini')
    row={'label':'','placeholder':'Peça ao Gemini'}
    assert exact_field_reference(label,[row])==row
    assert exact_field_reference(label,[row,dict(row)]) is None
    assert exact_field_reference(label,[{'label':'Pesquisa','placeholder':'Pesquisar'}]) is None
