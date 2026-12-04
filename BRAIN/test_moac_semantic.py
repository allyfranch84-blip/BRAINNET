from moac_focus import CognitiveFocus
from moac_semantic import extract_candidates
from cognitive_artifact_intent import simple_shape

def test_candidate_not_fact_and_bounded():
    rows=extract_candidates("A sinapse possui receptores. O neurônio tem como função transmitir sinais. Talvez a sinapse cause magia.", "candidate:test")
    assert len(rows)==2 and all(r.source=="MODEL_OUTPUT_UNVERIFIED" for r in rows)
    assert not extract_candidates("A sinapse possui receptores", "candidate:test")
    assert not extract_candidates("x"*4097,"candidate:test")

def task(ident="a"):
    return {"task_id":ident,"inference_calls_used":1,"inflight":0,"backend":"ollama"}

def test_receipt_scoped_recall_and_eviction():
    f=CognitiveFocus(capacity=1)
    r={"status":"CONVERSATION","reply":"A sinapse possui receptores."}
    assert f.observe_task(r,task(),chat_scope="chat-a")==["CATALOGED"]
    assert f.recall_candidates("sinapse","chat-a")==("A sinapse possui receptores.",)
    assert not f.recall_candidates("sinapse","chat-b")
    assert f.snapshot()["candidate_relations"]==1 and f.snapshot()["facts_promoted"]==0
    f.observe_task({"status":"FAILED_FACTUAL"},task("b"),chat_scope="chat-a")
    assert not f.recall_candidates("sinapse","chat-a")

def test_no_model_call_no_candidate_and_failure_not_visual_success():
    f=CognitiveFocus()
    b=task();b["inference_calls_used"]=0
    f.observe_task({"status":"CONVERSATION","reply":"A sinapse possui receptores."},b,chat_scope="a")
    assert f.snapshot()["candidate_relations"]==0
    f.observe_task({"status":"FAILED_FACTUAL","visual":{"type":"scene"}},task("b"),chat_scope="a")
    assert "VISUAL" not in f.snapshot()["by_kind"]

def test_simple_shape_geometry_and_scope():
    s=simple_shape("Crie um círculo vermelho.")
    assert s["shapes"]==[["ellipse",350,200,300,300,"red"]]
    assert simple_shape("Crie um quadrado azul")["shapes"][0][0]=="rect"
    assert simple_shape("Crie um círculo vermelho no Paint") is None
    assert simple_shape("Não crie um círculo vermelho") is None

def test_bridge_circle_and_recall_no_llm():
    from test_v97r22_production import make_bridge
    b=make_bridge();b._active_workspace_chat="chat-a"
    r=b.send_command("Crie um círculo vermelho.")
    assert r["status"]=="VISUAL_READY" and r["visual"]["shapes"][0][-1]=="red"
    assert r["task_budget"]["inference_calls_used"]==0 and not r["goal_verified"]
    assert b.send_command("O que você aprendeu sobre sinapse?")["status"]=="MOAC_RECALL"

def test_reading_premise_not_new_acquisition():
    from cognitive_chat_lab import CognitiveChatLab
    lab=CognitiveChatLab()
    r=lab.handle("Aprenda como premissa fictícia que o Nexor possui um Tavor.","a")
    assert r["learning_acquired"]
    r=lab.handle("O que o Nexor possui?","a")
    assert not r.get("learning_acquired")
