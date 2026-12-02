import pytest
from unittest.mock import Mock
from visual_simulation import simulation_spec, simulation_result, simulation_request
from visual_representation import validate_visual
from internal_browser import public_initial_url, run_worker

def test_compound_simulation():
    s=simulation_spec('compound',{'principal':1000,'rate':10,'years':2})
    assert simulation_result(s)['final']==pytest.approx(1210)
    assert validate_visual(s)==s

def test_projectile_simulation():
    r=simulation_result(simulation_spec('projectile',{'speed':10,'angle':45,'gravity':10}))
    assert r['range']==pytest.approx(10)

def test_workflow_simulation():
    r=simulation_result(simulation_spec('workflow'))
    assert r['estimated']==pytest.approx(20000)

def test_invalid_simulation():
    with pytest.raises(ValueError):simulation_spec('compound',{'years':100})
    with pytest.raises(ValueError):simulation_spec('compound',{'script':'x'})
    assert simulation_request('Crie uma simulação interativa de juros compostos')=='compound'

@pytest.mark.parametrize('url',['http://example.com','file:///C:/secret','https://localhost/','https://127.0.0.1/','https://user:pass@example.com/','https://example.com:8080/','https://site.local/'])
def test_invalid_initial_url(url):
    with pytest.raises(ValueError):public_initial_url(url)

def test_worker_has_no_application_api_and_private_mode():
    w=Mock()
    run_worker('https://pt.wikipedia.org/',webview_module=w)
    assert w.create_window.call_args.kwargs['js_api'] is None
    assert w.start.call_args.kwargs=={'gui':'edgechromium','debug':False,'private_mode':True}

def test_simulation_route_without_inference():
    from test_v97r22_production import make_bridge
    b=make_bridge();b._budgeted_conversation=Mock(side_effect=AssertionError('no llm'))
    result=b._send_command_impl('/simular workflow')
    assert result['visual']['type']=='simulation' and not result['dispatched']
    b._budgeted_conversation.assert_not_called()
