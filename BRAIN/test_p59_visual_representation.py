import pytest
from unittest.mock import Mock
from visual_representation import parse_visual, validate_visual, monitor_visual, visual_text
import workspace_chat_archive as archive

def test_bars_use_supplied_values_and_drop_unknown_fields():
    s=parse_visual('/visual grafico A=10; B=20,5')
    assert s['data'][1]['value']==20.5 and '20.5' in visual_text(s)
    assert 'script' not in validate_visual({**s,'script':'alert(1)'})

@pytest.mark.parametrize('value',['NaN','Infinity','-1','1e20'])
def test_invalid_numeric_values(value):
    with pytest.raises(ValueError):parse_visual('/visual grafico A='+value)

def test_diagram_edges_and_no_forged_monitor_json():
    s=parse_visual('/visual diagrama Observar -> Verificar -> Aprender')
    assert s['edges']==[{'from':'0','to':'1'},{'from':'1','to':'2'}]
    with pytest.raises(ValueError):parse_visual('/visual json {"version":1,"type":"monitor_layout"}')

def test_monitor_layout_requires_observed_geometry_and_handles_negative_coordinates():
    snap={'channels':{'spatial':{'status':'OBSERVED','value':{'monitors':[{'device':'DISPLAY1','rect':(-1920,0,0,1080)}]}},
                      'windows':{'status':'OBSERVED'}},
          'foreground':1,'windows':[{'hwnd':1,'app':'test.exe','rect':(-500,0,0,500),'minimized':False}]}
    s=monitor_visual(snap)
    assert s['windows'][0]['focused'] and s['monitors'][0]['rect'][0]==-1920
    snap['channels']['spatial']['status']='STALE'
    with pytest.raises(ValueError):monitor_visual(snap)

def test_archive_visual_roundtrip_and_bad_payload_falls_back(monkeypatch,tmp_path):
    monkeypatch.setenv('LOCALAPPDATA',str(tmp_path))
    spec=parse_visual('/visual grafico A=1')
    rows=[{'role':'user','text':'visual'},{'role':'ai','text':'A: 1','visual':spec}]
    archive.save('valid',rows)
    assert archive.load('valid')==rows
    rows[-1]['visual']={'version':1,'type':'arbitrary'}
    archive.save('invalid',rows)
    assert 'visual' not in archive.load('invalid')[-1]

def test_visual_route_is_readonly_without_llm():
    from test_v97r22_production import make_bridge
    b=make_bridge();b._kernel.minimal_mode=True
    b._budgeted_conversation=Mock(side_effect=AssertionError('no inference'))
    result=b._send_command_impl('/visual grafico A=1; B=2')
    assert result['status']=='VISUAL_READY' and result['dispatched'] is False
    assert result['visual']['data'][1]['value']==2
    b._budgeted_conversation.assert_not_called()


def test_monitor_layout_does_not_equate_unavailable_inventory_with_empty_desktop():
    snap={'channels':{'spatial':{'status':'OBSERVED','value':{'monitors':[{'device':'DISPLAY1','rect':(0,0,1920,1080)}]}},
                      'windows':{'status':'UNAVAILABLE'}},'windows':[]}
    s=monitor_visual(snap)
    assert s['inventory_state']=='UNAVAILABLE'
    assert 'UNAVAILABLE' in visual_text(s)
