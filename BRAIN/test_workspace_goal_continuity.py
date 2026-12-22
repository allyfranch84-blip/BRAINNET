"""Typed note lifecycle using a temporary real DB; not a GUI benchmark."""
import threading
from types import SimpleNamespace
from unittest.mock import Mock
import pytest
from cognitive_context import CognitiveContext
from execution_authority import authorization_scope
from workspace_notes import Notes
import workspace_note_chat as chat

@pytest.fixture
def env(tmp_path,monkeypatch):
    db=Notes(tmp_path/'notes.db')
    monkeypatch.setattr(chat,'Notes',lambda:db)
    b=SimpleNamespace(_active_workspace_chat='a',_cognitive_context=CognitiveContext(None),
                      _push_event=Mock(),_budgeted_conversation=Mock(side_effect=AssertionError('no model')))
    return db,b

@pytest.mark.parametrize("text,title,body,show",[
    ("crie uma nota chamda Projeto Azul e mande ela aqui","Projeto Azul","",True),
    ("crie uma nota chamada Sementes com nada escrito dentro","Sementes","",False),
    ("faça uma nota com o título Estudos em branco","Estudos","",False),
    ("crie uma nota chamada Medidas com conteúdo 0","Medidas","0",False),
    ("crie uma nota chamada Observações","Observações","",False)])
def test_create_verify_read(env,text,title,body,show):
    db,b=env
    with authorization_scope(threading.Event()):
        r=chat.handle(b,text)
    assert r['status']=='NOTE_SAVED' and r['goal_verified']
    n=db.by_title(title)
    assert n['body']==body and n['revision']==1
    assert r['workspace_goal']['resource']['id']==n['id']
    if show:assert r['note_ref']['title']==title and r['note_ref']['preview']==body[:480]
    out=chat.handle(b,'mande ela aqui')
    assert out['status']=='OBSERVED' and out['note_ref']['title']==title
    assert out['workspace_goal']['resource']['id']==n['id']
    b._budgeted_conversation.assert_not_called()

def test_pending_scope_and_interrupt(env):
    db,b=env
    with authorization_scope(threading.Event()):
        assert chat.handle(b,'crie uma nota')['status']=='CLARIFICATION_REQUIRED'
        assert not db.list()
        b._active_workspace_chat='b'
        assert chat.handle(b,'titulo Segredo') is None
        b._active_workspace_chat='a'
        assert chat.handle(b,'titulo Caderno')['status']=='NOTE_SAVED'
        assert db.by_title('Caderno')['body']==''
    b._active_workspace_chat='b'
    assert chat.handle(b,'mande ela aqui')['status']=='CLARIFICATION_REQUIRED'
    b._active_workspace_chat='a'
    b._cognitive_context.clear_goal_focus('a')
    assert chat.handle(b,'mande ela aqui')['status']=='CLARIFICATION_REQUIRED'

def test_no_unapproved_write_or_overwrite(env):
    db,b=env
    assert chat.handle(b,'crie uma nota chamada Bloqueada')['status']=='CLARIFICATION_REQUIRED'
    assert not db.list()
    with authorization_scope(threading.Event()):
        assert chat.handle(b,'crie uma nota chamada A com conteúdo texto original')['status']=='NOTE_SAVED'
        assert chat.handle(b,'crie uma nota chamada A com conteúdo outro')['status']=='CLARIFICATION_REQUIRED'
    assert db.by_title('A')['body']=='texto original'
    assert chat.compile_literal_goal('não crie uma nota chamada B') is None
    assert chat.compile_literal_goal('crie uma nota chamada B e apague a anterior') is None


def test_duplicate_is_readback_not_overwrite(env):
    db,b=env
    with authorization_scope(threading.Event()):
        assert chat.handle(b,'crie uma nota chamada Rascunho')['status']=='NOTE_SAVED'
        r=chat.handle(b,'crie uma nota chamada Rascunho e mande ela aqui')
    assert r['status']=='OBSERVED' and r['goal_verified']
    assert db.by_title('Rascunho')['revision']==1
    assert chat.handle(b,'mande ela aqui ~')['note_ref']['title']=='Rascunho'


@pytest.mark.parametrize("note_id",[None,"a"*32])
def test_new_poem_from_notes_sidebar(env,note_id):
    db,b=env
    b._budgeted_conversation=Mock(return_value=SimpleNamespace(text="Raízes no chão,\nfolhas ao sol.",finish_reason="stop"))
    with authorization_scope(threading.Event()):
        result=chat.surface_turn(b,"crie uma nova nota com um poema sobre plantas",{"surface":"notes","note_id":note_id})
    assert result["status"]=="NOTE_SAVED" and result["goal_verified"]
    assert db.get(result["note_ref"]["id"])["body"]=="Raízes no chão,\nfolhas ao sol."
    assert "poema sobre plantas" in b._budgeted_conversation.call_args.args[0]
    b._push_event.assert_called_once()


def test_incomplete_generation_does_not_write(env):
    db,b=env
    b._budgeted_conversation=Mock(return_value=SimpleNamespace(text="Raízes",finish_reason="timeout_partial"))
    with authorization_scope(threading.Event()):
        result=chat.handle(b,"faça uma nova nota sobre plantas")
    assert result["status"]=="INCOMPLETE" and db.list()==[]
