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
    assert r['visual']['type']=='line_chart' and not r['dispatched']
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
