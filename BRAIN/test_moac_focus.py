from moac_focus import CognitiveFocus
from unittest.mock import Mock

def budget(task="a", calls=1, inflight=0):
    return {"task_id":task,"inference_calls_used":calls,"inflight":inflight}

def response(text="Uma resposta"):
    return {"status":"CONVERSATION","reply":text}

def test_real_receipt_dedup_and_no_raw_content():
    f=CognitiveFocus()
    assert f.observe_task(response("texto reservado"),budget())==["CATALOGED"]
    assert f.observe_task(response("texto reservado"),budget("b"))==["DUPLICATE"]
    snap=f.snapshot()
    assert snap["queued"]==1 and snap["counts"]["duplicate"]==1
    assert "texto reservado" not in str(snap) and "texto reservado" not in repr(f._queue)
    assert snap["inference_calls_added"]==0 and snap["facts_promoted"]==0

def test_pressure_and_stale_sample():
    f=CognitiveFocus(clock=lambda:100)
    assert f.observe_task(response(),budget(),resources={"state":"HIGH_LOAD","timestamp":99})==["RESOURCE_SKIPPED"]
    assert f.observe_task(response("outra"),budget("b"),resources={"state":"HIGH_LOAD","timestamp":20})==["CATALOGED"]
    assert f.observe_task({"status":"FAILED_FACTUAL"},budget("c"),resources={"state":"CRITICAL","timestamp":100})==["CATALOGED"]
    assert f.snapshot()["by_kind"]=={"TEXT":1,"FAILURE":1}

def test_priority_bounded_and_no_goal_confirmation():
    f=CognitiveFocus(capacity=2)
    f.observe_task(response(),budget())
    f.observe_task({"status":"VISUAL_READY","reply":"desenho","visual":{"type":"assembly"}},budget("b"))
    f.observe_task({"status":"FAILED_FACTUAL"},budget("c"))
    assert f.snapshot()["by_kind"]=={"VISUAL":1,"FAILURE":1}
    assert f.observe_task(response("outro"),budget("d"))==["CAPACITY_SKIPPED"]
    assert f.snapshot()["facts_promoted"]==0

def test_pending_and_diagnostic_not_learned():
    f=CognitiveFocus()
    assert f.observe_task(response(),budget(inflight=1))==[]
    assert f.observe_task({"status":"PENDING_APPROVAL","reply":"pending"},budget())==[]
    assert f.observe_task({"moac_diagnostic":True,"status":"CONVERSATION","reply":"status"},budget())==[]
    assert f.snapshot()["queued"]==0

def test_distinct_declarations_and_long_text_not_collapsed():
    f=CognitiveFocus()
    r={"status":"LAB_DECLARED_IN_SCOPE","cognition_lab":True,"learning_acquired":True,"reply":"Registrei."}
    assert f.observe_task(r,budget("a"))==["CATALOGED"]
    assert f.observe_task(r,budget("b"))==["CATALOGED"]
    assert f.observe_task(response("x"*5000),budget("c"))==["CATALOGED"]
    assert f.observe_task(response("x"*5000),budget("d"))==["CATALOGED"]

def test_bridge_diagnostic_and_chat_path():
    from test_v97r22_production import make_bridge
    b=make_bridge()
    b._budgeted_conversation=Mock(side_effect=AssertionError("LLM proibido"))
    r=b.send_command("Aprenda como premissa fictícia que o Nexor possui um Tavor.")
    assert r["status"]=="LAB_ASSUMED_IN_SCOPE"
    assert r["moac"]["by_kind"]["DECLARATION"]==1
    report=b.send_command("Mostre o estado do MOAC.")
    assert report["status"]=="MOAC_STATUS"
    assert report["moac"]["queued"]==1
    assert report["task_budget"]["inference_calls_used"]==0
    b._budgeted_conversation.assert_not_called()
