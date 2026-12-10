"""Temporary archive regression: no personal data or live LLM."""
import workspace_chat_archive as archive
from workspace_note_chat import selected_surface

def test_editor_history_persists_and_isolated(tmp_path,monkeypatch):
    monkeypatch.setenv("LOCALAPPDATA",str(tmp_path))
    ws={"surface":"editor","path":"BRAIN/example.py","sha":"a"*64,"first":1,"last":3,"mode":"audit"}
    rows=[{"id":"u1","role":"user","text":"Explique a função","workspace":ws},
          {"id":"a1","role":"ai","text":"Explicação","workspace":ws},
          {"id":"u2","role":"user","text":"E os testes?","workspace":ws}]
    assert archive.save("chat-a",rows)["ok"]
    assert archive.load("chat-a")==rows
    assert [r["text"] for r in archive.editor_history("chat-a",ws["path"],ws["sha"])]==["Explique a função","Explicação"]
    assert archive.editor_history("chat-b",ws["path"],ws["sha"])==[]
    assert archive.editor_history("chat-a",ws["path"],"b"*64)==[]
    assert archive.listing()[0]["id"]=="chat-a"

def test_context_does_not_grant_authority():
    assert selected_surface({"surface":"notes","note_id":"a"*32})
    assert selected_surface({"surface":"editor"})
    assert selected_surface({"surface":"notes","note_id":"../bad"}) is None
    assert selected_surface({"surface":"editor","execute":True}) is None
    assert selected_surface({"tab_id":"web-abc","local_start":False}) is None
