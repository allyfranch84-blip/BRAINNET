"""COG-02c: actual temporary archive roundtrip, no user database."""
import hashlib
import workspace_chat_archive as archive
from cognitive_context import CognitiveContext


def lesson():
    quote="não alterar os arquivos originais"
    text="Informação intermediária. "*150+quote
    row={"role":"user","id":"gui-source","text":text}
    pending={"source_id":"kernel-source","source_sha256":hashlib.sha256(text.encode()).hexdigest(),
             "anchors":[{"start":len(text)-len(quote),"end":len(text),"kind":"constraint"}]}
    return row,pending,quote


def test_durable_recall_after_interference_and_restart(tmp_path,monkeypatch):
    monkeypatch.setenv("LOCALAPPDATA",str(tmp_path))
    row,pending,quote=lesson()
    assert archive.save("chat-a",[row],working_pending=[pending])["working_bound"]==["kernel-source"]
    messages=[row]+[{"role":"user","id":"u"+str(i),"text":"Outra conversa rotineira"}
                    for i in range(150)]
    archive.save("chat-a",messages)
    assert len(archive.working_sources("chat-a"))==1
    restored=CognitiveContext(None)
    recalled=restored.working_context("chat-a",archive.history(messages),"qual restrição anterior?",
                                      archived=archive.working_sources("chat-a"))
    assert recalled["evidence"][0]["quote"]==quote
    assert not recalled["facts_verified"] and not recalled["action_authorized"]
    assert not archive.working_sources("chat-b")
    child=archive.fork("chat-a",0)["id"]
    assert not archive.working_sources(child)
    messages[0]={**row,"text":row["text"]+" edição"}
    archive.save("chat-a",messages)
    assert not archive.working_sources("chat-a")


def test_archive_never_accepts_gui_metadata(tmp_path,monkeypatch):
    monkeypatch.setenv("LOCALAPPDATA",str(tmp_path))
    row,pending,_=lesson()
    archive.save("chat-a",[{**row,"workingAnchor":pending}])
    assert not archive.working_sources("chat-a")
    archive.save("chat-a",[row],working_pending=[pending])
    assert archive.working_sources("chat-a")
    archive.save("chat-a",[{"role":"user","id":"another","text":"novo assunto"}])
    assert not archive.working_sources("chat-a")
    archive.delete("chat-a")
    import pytest
    with pytest.raises(ValueError):
        archive.working_sources("chat-a")
