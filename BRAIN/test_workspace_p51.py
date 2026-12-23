
import pytest
import workspace_chat_archive as archive

@pytest.fixture(autouse=True)
def isolated_db(monkeypatch,tmp_path):
    monkeypatch.setenv("LOCALAPPDATA",str(tmp_path))

def test_roundtrip_and_isolation():
    a=[{"id":"a","role":"user","text":"Olá","timestamp":1},{"id":"b","role":"ai","text":"Olá 1","durationMs":123}]
    assert archive.save("chat_a",a)["ok"]
    assert archive.save("chat_b",[{"role":"user","text":"Outro"}])["ok"]
    assert archive.load("chat_a")==a
    assert archive.load("chat_b")[0]["text"]=="Outro"
    assert len(archive.listing())==2
    assert archive.load("new_chat")==[]

def test_update_without_duplicate_chat():
    archive.save("chat",[{"role":"user","text":"primeiro"}])
    archive.save("chat",[{"role":"user","text":"primeiro"},{"role":"ai","text":"segundo"}])
    assert len(archive.listing())==1
    assert len(archive.load("chat"))==2

def test_validation_preserves_saved_chat():
    archive.save("valid",[{"role":"user","text":"original"}])
    with pytest.raises(ValueError):
        archive.save("valid",[{"role":"system","text":"invalid"}])
    assert archive.load("valid")[0]["text"]=="original"
    with pytest.raises(ValueError):
        archive.load("../invalid")

def test_recall_from_distinct_conversations():
    archive.save("a",[{"role":"user","text":"memória episódica"}])
    archive.save("b",[{"role":"ai","text":"memória semântica"}])
    hits=archive.recall("MEMÓRIA")
    assert {x["id"] for x in hits}=={"a","b"}

def test_context_is_bounded():
    rows=[{"role":"user","text":"x"*4000} for _ in range(130)]
    assert len(archive.history(rows))==120
    assert len(archive.history(rows)[0]["text"])==3000


def test_linked_chat_archive_isolated_and_persistent():
    pair=archive.linked_open()
    a,b=[c["id"] for c in pair["chats"]]
    p=pair["pair_id"]
    a_id,history,shared=archive.linked_begin_turn(p,a,"segredo individual alfa")
    assert history==[] and shared==[]
    archive.linked_finish_turn(p,a,a_id,"resposta alfa","CONVERSATION")
    b_id,history,shared=archive.linked_begin_turn(p,b,"pergunta beta")
    assert history==[] and shared==[]
    archive.linked_finish_turn(p,b,b_id,"resposta beta","CONVERSATION")
    assert archive.listing()==[] and archive.recall("segredo")==[]
    with pytest.raises(ValueError):archive.save(a,[])
    with pytest.raises(ValueError):archive.load(a)
    assert not archive.concept_scope_available(a)
    archive.linked_share(p,a,a_id)
    new,history,shared=archive.linked_begin_turn(p,b,"qual o segredo?")
    assert [r["text"] for r in history]==["pergunta beta","resposta beta"]
    assert [r["text"] for r in shared]==["segredo individual alfa"]
    archive.linked_finish_turn(p,b,new,"alfa","CONVERSATION")
    restored=archive.linked_open(p)
    assert restored["chats"][0]["messages"][0]["text"]=="segredo individual alfa"
    assert restored["shared"][0]["lane"]==1
    archive.linked_share(p,a,a_id,False)
    assert archive.linked_open(p)["shared"]==[]
    other=archive.linked_open(create=True)
    with pytest.raises(ValueError):archive.linked_share(other["pair_id"],a,a_id)
    assert other["shared"]==[] and archive.linked_open(p)["pair_id"]==p


def _linked_bridge():
    # Execute the exact production bridge methods without a Windows GUI,
    # sensor initialization, model server, or unrelated kernel subsystems.
    import ast
    import json
    import logging
    import re
    import sqlite3
    import threading
    import time
    import uuid
    from pathlib import Path
    from types import SimpleNamespace
    from typing import Dict,Any
    path=Path(__file__).with_name("BRAINNET.py")
    tree=ast.parse(path.read_text(encoding="utf-8-sig"))
    cls=next(n for n in tree.body if isinstance(n,ast.ClassDef) and n.name=="BrainnetBridge")
    names={"workspace_linked_chat","workspace_linked_turn","workspace_linked_cancel","send_command"}
    funcs=[n for n in cls.body if isinstance(n,ast.FunctionDef) and n.name in names]
    from execution_authority import command_authority
    ns=dict(command_authority=command_authority,json=json,logger=logging.getLogger("test"),re=re,sqlite3=sqlite3,threading=threading,time=time,uuid=uuid,
            Dict=Dict,Any=Any,OLLAMA_GENERATE_URL="http://127.0.0.1:11435/api/generate")
    exec(compile(ast.Module(body=funcs,type_ignores=[]),str(path),"exec"),ns)
    bridge=type("TestBridge",(),{name:ns[name] for name in names})()
    bridge._kernel=SimpleNamespace(_runtime_tasks={},_runtime_task_lock=threading.Lock())
    bridge.get_conversation_status=lambda:{"model":"qwen2.5:0.5b","automatic":False}
    bridge._send_command_observed=lambda *args:{"status":"NORMAL"}
    return bridge


def test_linked_bridge_two_requests_overlap_and_stay_scoped(monkeypatch):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Barrier,Event
    from inference_backend import InferenceResult
    import json
    bridge=_linked_bridge()
    pair=bridge.workspace_linked_chat("new")
    p=pair["pair_id"];a,b=[x["id"] for x in pair["chats"]]
    a_id,_,_=archive.linked_begin_turn(p,a,"privado-alfa")
    archive.linked_finish_turn(p,a,a_id,"resposta independente","CONVERSATION")
    b_id,_,_=archive.linked_begin_turn(p,b,"referência coletiva beta")
    archive.linked_finish_turn(p,b,b_id,"privado-beta","CONVERSATION")
    assert bridge.workspace_linked_chat("share",p,b,b_id)["ok"]
    rendezvous=Barrier(3);release=Event();captured={}
    class Backend:
        def chat(self,request):
            current=request.messages[-1]["content"]
            label="A" if "pergunta A" in current else "B"
            captured[label]=json.dumps(request.messages,ensure_ascii=False)
            rendezvous.wait(timeout=5);assert release.wait(5)
            return InferenceResult(request.request_id,request.model,"resposta "+label,"ollama",10,20,"stop")
    monkeypatch.setattr("inference_backend.supervised_conversation_backend",lambda *args:Backend())
    with ThreadPoolExecutor(max_workers=2) as pool:
        f1=pool.submit(bridge.workspace_linked_turn,p,a,"pergunta A")
        f2=pool.submit(bridge.workspace_linked_turn,p,b,"pergunta B")
        try:
            rendezvous.wait(timeout=5)
            assert len(bridge._kernel._runtime_tasks)==2
            assert bridge.workspace_linked_turn(p,a,"duplicada")["ok"] is False
            assert bridge.send_command("não executar")["status"]=="LINKED_CHAT_BUSY"
            assert bridge.workspace_linked_cancel(p,a)["ok"]
            scopes={t.linked_chat_scope:t.cancellation_event.is_set() for t in bridge._kernel._runtime_tasks.values()}
            assert scopes=={(p,a):True,(p,b):False}
        finally:release.set()
        ra,rb=f1.result(timeout=5),f2.result(timeout=5)
    assert ra["status"]=="CANCELLED" and rb["status"]=="CONVERSATION"
    assert "privado-alfa" in captured["A"] and "privado-alfa" not in captured["B"]
    assert "privado-beta" not in captured["A"] and "privado-beta" in captured["B"]
    assert "referência coletiva beta" in captured["A"] and "referência coletiva beta" in captured["B"]
    assert not bridge._kernel._runtime_tasks and bridge.send_command("normal")["status"]=="NORMAL"
    restored=bridge.workspace_linked_chat("open",p)
    assert not restored["running"]
    assert restored["chats"][0]["messages"][-1]["resultStatus"]=="CANCELLED"
    assert restored["chats"][1]["messages"][-1]["text"]=="resposta B"


def test_linked_bridge_rejects_other_kernel_task_and_preserves_failed_turn(monkeypatch):
    from inference_backend import BackendUnavailable
    bridge=_linked_bridge()
    pair=bridge.workspace_linked_chat("new");p=pair["pair_id"];a=pair["chats"][0]["id"]
    bridge._kernel._runtime_tasks["ordinary"]=object()
    assert not bridge.workspace_linked_turn(p,a,"teste")["ok"]
    bridge._kernel._runtime_tasks.clear()
    def unavailable(*args):raise BackendUnavailable("offline")
    monkeypatch.setattr("inference_backend.supervised_conversation_backend",unavailable)
    r=bridge.workspace_linked_turn(p,a,"teste salvo")
    assert r["ok"] and r["status"]=="ERROR" and len(r["messages"])==2
    assert r["messages"][0]["text"]=="teste salvo"
    assert not bridge._kernel._runtime_tasks
    with pytest.raises(ValueError):archive.linked_share(p,a,r["messages"][1]["id"])


def test_linked_bridge_reaches_two_local_http_requests(monkeypatch):
    """Real HTTP transport against a deterministic local Ollama-shaped fixture."""
    from concurrent.futures import ThreadPoolExecutor
    from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
    from threading import Barrier,Thread
    import json
    bridge=_linked_bridge()
    pair=bridge.workspace_linked_chat("new")
    p=pair["pair_id"];a,b=[c["id"] for c in pair["chats"]]
    rendezvous=Barrier(2)
    received=[]
    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            req=json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            received.append((self.path,req))
            rendezvous.wait(timeout=5)
            answer={"model":req["model"],"done":True,"done_reason":"stop",
                    "message":{"role":"assistant","content":"recebi "+req["messages"][-1]["content"]},
                    "eval_count":4,"prompt_eval_count":10}
            blob=json.dumps(answer).encode()
            self.send_response(200);self.send_header("Content-Type","application/json")
            self.send_header("Content-Length",str(len(blob)));self.end_headers();self.wfile.write(blob)
        def log_message(self,*args):pass
    with ThreadingHTTPServer(("127.0.0.1",0),Handler) as server:
        thread=Thread(target=server.serve_forever,daemon=True);thread.start()
        try:
            monkeypatch.setitem(type(bridge).workspace_linked_turn.__globals__,"OLLAMA_GENERATE_URL",
                                f"http://127.0.0.1:{server.server_port}/api/generate")
            with ThreadPoolExecutor(max_workers=2) as pool:
                fa=pool.submit(bridge.workspace_linked_turn,p,a,"alfa")
                fb=pool.submit(bridge.workspace_linked_turn,p,b,"beta")
                ra,rb=fa.result(timeout=10),fb.result(timeout=10)
        finally:
            server.shutdown();thread.join(timeout=3)
    assert ra["messages"][-1]["text"]=="recebi alfa"
    assert rb["messages"][-1]["text"]=="recebi beta"
    assert [path for path,_ in received]==["/api/chat","/api/chat"]
    assert all(r["options"]["num_ctx"]==4096 and r["options"]["num_predict"]==1024 for _,r in received)
    assert all(r["task_budget"]["neural_cost"]["complete"] for r in (ra,rb))
