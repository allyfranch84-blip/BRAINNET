"""Deterministic capabilities and observed-link binding, not learning."""
from conversation_router import local_conversation
from situated_web_intent import explicit_click_reference
from browser_link_grounding import resolve_named_link
from unittest.mock import Mock

def test_numbers():
    for text,expected in [("escolha um numero entre 0 e 100",0),("escolha um numero entre 1 a 1.000",1000)]:
        r=local_conversation(text,randint=lambda a,b:expected)
        assert "Escolhi "+str(expected)+" (" in r["reply"]
    assert local_conversation("escolha um numero entre 1,5 e 3") is None

def test_named_link():
    assert explicit_click_reference("cluique em Exemplo")=="Exemplo"
    c={"kind":"NATIVE_TAB","status":"LOADED"}
    item={"label":"Exemplo","url":"https://example.org/","box":[1,2,20,30],"point":[10,15],"same_tab":True}
    probe={"ok":True,"status":"OBSERVED","links":[item],"scroll":[0,0]}
    op=Mock(return_value=probe)
    assert resolve_named_link(object(),c,"exemplo",operation=op)["status"]=="OBSERVED"
    assert op.call_count==2
    op=Mock(return_value={**probe,"links":[item,item]})
    assert resolve_named_link(object(),c,"Exemplo",operation=op)["status"]=="AMBIGUOUS"
