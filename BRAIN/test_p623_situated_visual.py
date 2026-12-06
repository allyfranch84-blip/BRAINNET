"""P62.3 isolated protocol fixtures; no user data or real actions."""
from control_affordance import field_function
from situated_web_intent import scoped_composition
from cognitive_artifact_intent import artifact_intent
from browser_context_read import draw_observed_browser
from moac_visual_codec import observed_layout_graph,render_observed_layout

def test_structural_composer():
    from situated_web_intent import internal_browser_sequence,contextual_composition
    assert contextual_composition('escreva oi.')=='oi.'
    assert contextual_composition('digite Olá, Mundo!')=='Olá, Mundo!'
    assert contextual_composition('não escreva oi') is None
    assert contextual_composition('como escreva oi?') is None
    assert contextual_composition('escreva oi e envie') is None
    from unittest.mock import Mock
    from threading import Event
    from execution_authority import authorization_scope
    from browser_composer_goal import write_text_to_focused_field
    for opening in ('abra o navegador','abra o  navegador','abra o navegador interno','abra o njavegador'):
        plan=internal_browser_sequence(opening+' e pesquise neuroplasticidade')
        assert plan and plan['query']=='neuroplasticidade' and plan['ordinal'] is None
    assert internal_browser_sequence('abra o navegador externo e pesquise exemplo') is None
    assert internal_browser_sequence('não abra o navegador e pesquise exemplo') is None
    assert internal_browser_sequence('abra o navegador e pesquise exemplo e envie dados') is None
    ctx={'kind':'NATIVE_TAB','status':'LOADED'}
    budget=Mock(cancellation_event=Event())
    for state,empty in (('DRAFT_PRESENT',False),('UNCONFIRMED',False),('UNCONFIRMED',True)):
        op=Mock(return_value={'ok':True,'status':'OBSERVED','focused':True,'field':{},'empty':empty,'editor_state':state})
        with authorization_scope(budget.cancellation_event):
            result=write_text_to_focused_field(Mock(),ctx,'oi',budget=budget,operation=op)
        assert result['status']=='TARGET_REQUIRED' and op.call_count==1
        assert result['editor_state']==state
    row={'kind':'editable','role':'textbox','multiline':True,'label':'Pergunta','placeholder':''}
    scene={'ok':True,'status':'OBSERVED','fields':[row],'mode_controls':[{'role':'tab','label':'Chat','selected':True}]}
    assert field_function(row,scene)['concept']=='message_composer'
    assert field_function(row)['concept']=='text_entry'
    assert field_function({**row,'kind':'search'},scene)['concept']=='search_query'
    assert field_function({**row,'structure':{'form_role':'form','editable_count':3}},scene)['concept']=='form_field'
    assert field_function(row,{**scene,'fields':[row,row]})['concept']=='text_entry'
    assert scoped_composition('no compositor de mensagem escreva oi')=={'concept':'message_composer','label':None,'text':'oi'}
    assert scoped_composition('na caixa de mensagens digite: Olá, Mundo!')['text']=='Olá, Mundo!'
    assert scoped_composition('no campo de pesquisa insira exemplo')['concept']=='search_query'
    assert scoped_composition('não no compositor de mensagem escreva oi') is None
    assert scoped_composition('na caixa de mensagens e envie escreva oi') is None

def test_observed_drawing():
    assert artifact_intent('desenhe o que está na tela').kind=='observed_visual'
    assert artifact_intent('desenhe o que está no navegador').kind=='observed_visual'
    assert artifact_intent('desenhe uma porta').kind=='conceptual_visual'
    assert artifact_intent('desenhe um círculo na tela') is None
    layout={'viewport':[800,600],'text':[{'rect':[40,30,140,50],'text':'private'}],
            'controls':[{'rect':[30,450,770,530],'role':'textbox','center_hit':True,'name':'private'}],
            'visual_regions':[{'rect':[300,100,450,200],'kind':'IMG'}],'url':'private'}
    graph=observed_layout_graph(layout)
    assert 'private' not in str(graph) and len(graph['parts'])==3
    visual=render_observed_layout(graph)
    assert len(visual['shapes'])==3
    assert all(0<=p[1]<1000 and 0<=p[2]<700 for p in visual['shapes'])
    ctx={'kind':'NATIVE_TAB','tab_id':'synthetic','url':'https://example.org/','generation':1,'status':'LOADED'}
    class Host:
        def __init__(self,changed=False):self.changed=changed
        def call(self,action,key=None,payload=None):
            if action=='active_context':return {'ok':True,'scope':'INTERNAL_BROWSER',**ctx,'generation':2 if self.changed else 1}
            assert key==ctx['tab_id'] and payload['expected_generation']==1
            if action=='visible_read_start':
                assert payload['structure_only'] is True
                return {'ok':True,'request_id':'fixture'}
            assert action=='visible_read_poll'
            return {'ok':True,'status':'OBSERVED','graph':graph}
    r=draw_observed_browser(Host(),ctx)
    assert r['status']=='VISUAL_READY' and r['visual']==visual and not r['goal_verified']
    assert r['observation_receipt']['model_calls']==0
    assert draw_observed_browser(Host(True),ctx)['status']=='TARGET_CHANGED'
    assert draw_observed_browser(None,None)['status']=='TARGET_REQUIRED'
