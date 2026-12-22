import io,json
from unittest.mock import Mock
import pytest
from visual_data_sources import is_chart_request,query_plan,fetch_series,supplied_chart
from visual_representation import validate_visual

def test_natural_economy_last_decade_is_real_growth():
    q='crie um gráfico sobre os ultimos 10 anos da economia brasileira'
    assert is_chart_request(q)
    p=query_plan(q,year=2026)
    assert (p['first'],p['last'],p['indicator'])==(2016,2025,'NY.GDP.MKTP.KD.ZG')
    assert query_plan('crie um gráfico do IPCA brasileiro',year=2026) is None

def test_unknown_and_comparative_requests_not_guessed():
    assert query_plan('crie um gráfico de vendas da minha empresa') is None
    assert query_plan('crie um gráfico de inflação do Brasil e Argentina') is None
    assert not is_chart_request('explique o que é um gráfico')

def test_supplied_data_signed():
    s=supplied_chart('crie um gráfico: 2020=-2; 2021=4')
    assert s['data'][0]['value']==-2

def test_series_preserves_missing_negative_and_source():
    p=query_plan('crie um gráfico de crescimento do PIB do Brasil de 2020 a 2022',year=2026)
    rows=[{'countryiso3code':'BRA','indicator':{'id':p['indicator']},'date':'2020','value':-3.3},
          {'countryiso3code':'BRA','indicator':{'id':p['indicator']},'date':'2022','value':3.0}]
    opener=Mock(return_value=io.BytesIO(json.dumps([{'lastupdated':'2026-01-01'},rows]).encode()))
    spec,url=fetch_series(p,opener=opener)
    assert [r['value'] for r in spec['data']]==[-3.3,None,3.0]
    assert 'Banco Mundial' in spec['source'] and 'api.worldbank.org' in url

def test_no_data_is_failure_not_generated():
    p=query_plan('crie um gráfico da população do Brasil',year=2026)
    with pytest.raises(ValueError):fetch_series(p,opener=lambda *a,**k:io.BytesIO(b'[{},[]]'))

def test_route_does_not_generate_ascii():
    from test_v97r22_production import make_bridge
    b=make_bridge()
    b._budgeted_conversation=Mock(side_effect=AssertionError('no llm'))
    r=b._send_command_impl('crie um gráfico: A=10; B=20')
    assert r['visual']['type']=='bar_chart' and not r['dispatched']
    b._budgeted_conversation.assert_not_called()


def test_current_year_not_requested_from_annual_provider(monkeypatch):
    import datetime
    import visual_data_sources as source
    class Today(datetime.date):
        @classmethod
        def today(cls):return cls(2026,12,3)
    monkeypatch.setattr(source.datetime,'date',Today)
    p=query_plan('faça um gráfico da inflação do Brasil 2020 a 2026',year=2026)
    rows=[{'countryiso3code':'BRA','indicator':{'id':p['indicator']},'date':'2025','value':5.0}]
    opener=Mock(return_value=io.BytesIO(json.dumps([{},rows]).encode()))
    spec,url=fetch_series(p,opener=opener)
    assert 'date=2020%3A2025' in url
    assert spec['data'][-1]=={'label':'2026','value':None}
    assert spec['data'][-2]['value']==5.0


def test_automatic_choice():
    from cognitive_artifact_intent import artifact_intent
    from visual_data_sources import supplied_flow
    comparison='compare as vendas: Loja A 10,5 kg; Loja B 20 kg'
    assert artifact_intent(comparison).kind=='factual_chart'
    spec=supplied_chart(comparison)
    assert spec['type']=='bar_chart' and spec['data'][0]['value']==10.5 and spec['unit']=='kg'
    assert supplied_chart('mostre a evolução: Jan=1; Fev=4')['type']=='line_chart'
    assert supplied_chart('gráfico de barras: 2020=1; 2021=2')['type']=='bar_chart'
    assert not artifact_intent('compare sem gráfico: A=1; B=2')
    assert not artifact_intent('explique o que é um fluxograma')
    assert not artifact_intent('compare: A=1; B=dois')
    assert artifact_intent('crie um fluxograma da fotossíntese').kind=='conceptual_visual'
    flow=supplied_flow('organize as etapas: Semente → Broto → Flor')
    assert len(flow['edges'])==2 and flow['nodes'][2]['label']=='Flor'
    with pytest.raises(ValueError):supplied_chart('compare: A=2 kg; B=4 ms')


def test_manual_visual_archive(tmp_path,monkeypatch):
    import workspace_chat_archive as archive
    monkeypatch.setenv('LOCALAPPDATA',str(tmp_path))
    from visual_data_sources import supplied_flow
    flow=supplied_flow('fluxograma: Início -> Fim')
    flow['nodes'][0].update(x=-10,y=2,shape='decision')
    chart=supplied_chart('compare: A=1; B=2')
    rows=[dict(id=str(i),role='user',text=v['title'],visual=v) for i,v in enumerate([flow,chart])]
    assert archive.save('manual',rows)['ok']
    assert archive.load('manual')==rows

def test_flow_routes_use_real_edges_and_constrained_generation():
    from test_v97r22_production import make_bridge
    from types import SimpleNamespace
    b=make_bridge()
    b._budgeted_conversation=Mock(side_effect=AssertionError('no llm'))
    r=b._send_command_impl('crie um fluxograma: A -> B -> C')
    assert len(r['visual']['edges'])==2 and not r['dispatched']
    b._budgeted_conversation.assert_not_called()
    payload={'explanation':'A semente germina.', 'visual':{'type':'diagram','title':'Ciclo',
        'nodes':[{'id':'a','label':'Semente'},{'id':'b','label':'Broto'}],'edges':[{'from':'a','to':'b'}]}}
    b._budgeted_conversation=Mock(return_value=SimpleNamespace(text=json.dumps(payload),finish_reason='stop'))
    r=b._send_command_impl('crie um fluxograma de germinação')
    assert r['visual']['type']=='diagram' and b._budgeted_conversation.call_args.kwargs['visual_kind']=='diagram'
    payload['visual']['edges']=[]
    b._budgeted_conversation.return_value.text=json.dumps(payload)
    assert not b._send_command_impl('crie um fluxograma de germinação').get('visual')


def test_visual_hint_respects_prose_and_process():
    from conversation_router import conversation_prompt
    assert "acrescente um único bloco" in conversation_prompt("Como funciona o ciclo da água?",[])
    assert "acrescente um único bloco" not in conversation_prompt("Como funciona o ciclo da água? Apenas texto",[])
    assert "acrescente um único bloco" not in conversation_prompt("Explique a palavra casa",[])
    assert supplied_chart("Compare A=10 e B=20")["type"]=="bar_chart"
