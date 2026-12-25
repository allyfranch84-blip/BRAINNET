"""Preventive audit: resumption, per-chat isolation, route precedence, dependency checks."""
import ast
import hashlib
import json
from pathlib import Path
from types import SimpleNamespace

import pytest
from editor_agent import ProjectDraftStore,create_files,normalize_plan,project_resume_request
from editor_generation import generate_project,ProjectRejected,validate_web_file
from test_project_planning_r10 import HTML,CSS,JS,result

def test_draft_isolation_and_same_chat_lease():
    state=ProjectDraftStore(limit=2)
    assert state.begin("a","faz um site de vendas")==("RUN",None)
    assert state.begin("a","outra tarefa")==("BUSY",None)
    assert state.begin("b","faz uma calculadora")==("RUN",None)
    a={"id":"a"*32,"ready":False,"plan":{"objective":"faz um site de vendas"},"files":[]}
    b={"id":"b"*32,"ready":True,"plan":{"objective":"faz uma calculadora"},"files":[]}
    state.save("a",a);state.save("b",b)
    assert state.peek("a")["id"]==a["id"] and state.peek("b")["id"]==b["id"]
    with pytest.raises(ValueError,match="KERNEL_BUSY"):state.discard("a",a["id"])
    state.end("a");state.end("b")
    with pytest.raises(ValueError,match="DRAFT_NOT_FOUND"):state.discard("a",b["id"])
    assert state.begin("c","terceiro")==("FULL",None)
    assert state.begin("a","novo projeto")[0]=="PENDING"
    assert state.begin("b","continue o projeto",resume=True)[0]=="READY"
    assert state.begin("a","continue o projeto",resume=True)[0]=="RUN"
    state.end("a")
    state.peek("a")["id"]="alterado"
    assert state.peek("a")["id"]==a["id"]

def test_checkpoint_resumes_only_missing_file(tmp_path):
    saved=[];calls=[]
    replies=iter([result(HTML),result(CSS),result("invalid"),result("invalid")])
    def infer(prompt,model):
        calls.append(prompt);return next(replies)
    with pytest.raises(ProjectRejected):
        generate_project("faz um site de vendas",infer,lambda:None,kind="WEB_STATIC",
            plan_infer=lambda _:result("invalid json"),checkpoint=saved.append)
    partial=saved[-1]
    assert not partial["ready"] and [x["path"] for x in partial["files"]]==["index.html","styles.css"]
    assert partial["plan"]["stages"][3]["status"]=="FAILED"
    with pytest.raises(ValueError,match="PROJECT_INCOMPLETE"):create_files(partial,partial["id"],tmp_path)
    resumed=[]
    def finish(prompt,model):
        resumed.append((prompt,model));return result(JS)
    d=generate_project("faz um site de vendas",finish,lambda:None,kind="WEB_STATIC",
        plan_infer=lambda _:pytest.fail("Planner must not run again"),resume=partial)
    assert len(resumed)==1 and "Somente app.js" in resumed[0][0]
    assert d["ready"] and d["id"]==partial["id"]
    assert [x["sha"] for x in d["files"][:2]]==[x["sha"] for x in partial["files"]]
    assert d["runtime_verified"] is False and all(x["status"]=="PENDING_RUNTIME" for x in d["acceptance"])

def test_resume_rejects_tampered_checkpoint():
    plan=normalize_plan("faz um site de vendas","WEB_STATIC")
    saved={"id":"c"*32,"ready":False,"kind":"WEB_STATIC","plan":plan,"files":[{"path":"index.html","text":HTML,"sha":"unknown"}]}
    with pytest.raises(ValueError,match="PROJECT_CHECKPOINT_CHANGED"):
        generate_project(plan["objective"],lambda *_:pytest.fail("No inference"),lambda:None,kind="WEB_STATIC",resume=saved)

def test_planner_transport_failure_does_not_start_coder():
    def failed(_):raise ConnectionError("server unavailable")
    with pytest.raises(ConnectionError):
        generate_project("faz um site de vendas",lambda *_:pytest.fail("No code allocation"),lambda:None,kind="WEB_STATIC",plan_infer=failed)

def test_duplicate_plan_keys_fail_closed():
    p=normalize_plan("faz um site de vendas","WEB_STATIC",'{"goal":"A","goal":"B","requirements":["a","b"],"acceptance":["a","b"],"assumptions":[]}')
    assert p["source"]=="CAPABILITY_PROFILE"

def test_static_missing_dom_selector_rejected_before_ready():
    p=normalize_plan("faz um site de vendas","WEB_STATIC")
    with pytest.raises(ProjectRejected,match="JS_STATIC_SELECTOR_NOT_FOUND"):
        validate_web_file(result('const x=document.getElementById("not-present"); x.addEventListener("click",()=>{});'),"app.js",p,HTML)
    source,validation=validate_web_file(result(JS),"app.js",p,HTML)
    assert source.strip()==JS and "SYNTAX" in validation

def test_python_resume_after_module_validated():
    saved=[]
    replies=iter([result("def f(): return 1"),result("bad test"),result("bad test")])
    with pytest.raises(ProjectRejected):
        generate_project("faz uma calculadora",lambda *_:next(replies),lambda:None,kind="PYTHON",checkpoint=saved.append)
    assert len(saved[-1]["files"])==1 and not saved[-1]["ready"]
    d=generate_project("faz uma calculadora",lambda *_:result("from solution import f\ndef test_f(): assert f()==1"),lambda:None,
        kind="PYTHON",resume=saved[-1],plan_infer=lambda _:pytest.fail("No new plan"))
    assert d["ready"] and len(d["files"])==2

def test_resume_intents_are_scoped_not_generic():
    assert project_resume_request("continue o projeto")
    assert not project_resume_request("continue")
    assert not project_resume_request("continue o plano")
    tree=ast.parse(Path(__file__).with_name("BRAINNET.py").read_text(encoding="utf-8"))
    entry=next(n for n in ast.walk(tree) if isinstance(n,ast.FunctionDef) and n.name=="_send_command_observed")
    src=ast.unparse(entry)
    assert "project_requested" in src and "PROJECT_SCOPE_REQUIRED" in src
    assert src.index("result = self._prepare_editor_project(text, task_budget, resume=project_resume, scope=command_chat_scope)")<src.index("result = deliberate(self, text,")
    assert any(isinstance(n,ast.If) and "not project_requested" in ast.unparse(n.test) and "conceptual_visual" in ast.unparse(n.test) for n in ast.walk(entry))
