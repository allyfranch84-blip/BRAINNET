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


def test_real_chat_log_long_definition_and_ambiguous_pronoun():
    from moac_semantic import extraction_report
    sample=("Um sinapse é um pequeno pedaço de tecido nervoso que conecta dois neurônios. "
            "Ele permite que sinais elétricos sejam transmidos de um neurônio para o outro. "
            "Portanto, sinapses são importantes para a comunicação entre células nervosas e para a realização de muitas funções do cérebro e do corpo.")
    rows,report=extraction_report(sample,"candidate:test")
    assert len(rows)==1 and rows[0].relation.subject=="sinapse"
    assert rows[0].source_span==sample.split(".")[0]+"."
    assert rows[0].source=="MODEL_OUTPUT_UNVERIFIED"
    assert report["reason"]=="EXTRACTED" and report["unresolved"]==1 and report["unsupported"]==1
    f=CognitiveFocus()
    assert f.observe_task({"status":"CONVERSATION","reply":sample},task(),chat_scope="a")==["CATALOGED"]
    assert f.recall_candidates("sinapse","a")== (rows[0].source_span,)
    assert f.snapshot()["facts_promoted"]==0

def test_scope_dedup_and_diagnostic_reasons():
    f=CognitiveFocus()
    r={"status":"CONVERSATION","reply":"A sinapse possui receptores."}
    assert f.observe_task(r,task("a"),chat_scope="a")==["CATALOGED"]
    assert f.observe_task(r,task("b"),chat_scope="b")==["CATALOGED"]
    assert f.observe_task(r,task("c"),chat_scope="a")==["DUPLICATE"]
    assert f.recall_candidates("sinapse","a")==f.recall_candidates("sinapse","b")
    f.observe_task(r,task("d"))
    assert f.snapshot()["semantic_diagnostic"]["last"]=="CHAT_SCOPE_MISSING"
    f.observe_task({"status":"CONVERSATION","reply":"Uma frase sem relação."},task("e"),chat_scope="a")
    assert f.snapshot()["semantic_diagnostic"]["last"]=="NO_SUPPORTED_CLAUSE"
    assert f.snapshot()["candidate_relations"]==2

def test_pressure_skip_not_permanent_dedup():
    f=CognitiveFocus(clock=lambda:100)
    r={"status":"CONVERSATION","reply":"A sinapse possui receptores."}
    assert f.observe_task(r,task("a"),chat_scope="a",resources={"state":"HIGH_LOAD","timestamp":100})==["RESOURCE_SKIPPED"]
    assert f.observe_task(r,task("b"),chat_scope="a")==["CATALOGED"]
    assert f.snapshot()["candidate_relations"]==1


def public_result(title,extract,url="https://pt.wikipedia.org/?oldid=71101754"):
    return {"status":"SOURCES_FOUND","reply":"Trechos públicos recuperados.",
            "research_origin":"wikipedia_extracts","sources":[{"title":title,"extract":extract,"url":url}]}

def test_public_source_real_chat_sinapse_without_model():
    f=CognitiveFocus()
    text=("Sinapses são zonas ativas de contato entre uma terminação nervosa e outros neurônios, células musculares ou células glandulares. "
          "Do ponto de vista anatômico e funcional, uma sinapse é composta por três grandes compartimentos: membrana da célula pré-sináptica, fenda sináptica e membrana pós-sináptica.")
    b={"task_id":"a","inference_calls_used":0,"inflight":0}
    assert f.observe_task(public_result("Sinapse",text),b,chat_scope="a")==["CATALOGED"]
    rows=f.recall_candidates("sinapse","a",include_origin=True)
    assert len(rows)==4
    assert {c.relation.object for c in rows if c.relation.predicate=="has_part"}=={"membrana da célula pré-sináptica","fenda sináptica","membrana pós-sináptica"}
    assert all(c.source=="PUBLIC_SOURCE_UNVERIFIED" and c.source_url.endswith("71101754") for c in rows)
    assert f.snapshot()["facts_promoted"]==0
    assert f.snapshot()["candidate_sources"]=={"PUBLIC_SOURCE_UNVERIFIED":4}
    assert not f.recall_candidates("sinapse","b")

def test_public_source_parenthetical_definition_and_reject_false_receipt():
    f=CognitiveFocus()
    text='A mitocôndria (do Grego μίτος ou mitos (fio/linha) + χονδρίοv ou "chondrion" (grânulo).) é uma das organelas celulares mais importantes, também sendo extremamente relevante para a respiração celular.'
    r=public_result("Mitocôndria",text,"https://pt.wikipedia.org/?oldid=72846712")
    f.observe_task(r,{"task_id":"a","inference_calls_used":0,"inflight":0},chat_scope="a")
    rows=f.recall_candidates("mitocôndria","a",include_origin=True)
    assert len(rows)==1 and rows[0].source_span==text
    assert rows[0].relation.predicate=="is_a"
    assert rows[0].source_url.endswith("72846712")
    r=public_result("Sinapse","A sinapse possui receptores.","https://invalid.example/?oldid=1")
    r["reply"]="Outra pesquisa"
    f.observe_task(r,{"task_id":"b","inference_calls_used":0,"inflight":0},chat_scope="a")
    assert not f.recall_candidates("sinapse","a")
    r=public_result("Sinapse","A sinapse possui receptores.")
    r["reply"]="Pesquisa sem recibo"
    r.pop("research_origin")
    f.observe_task(r,{"task_id":"c","inference_calls_used":0,"inflight":0},chat_scope="a")
    assert f.snapshot()["semantic_diagnostic"]["last"]=="SOURCE_RECEIPT_MISSING"

def test_moac_identity_status_is_local_no_inference():
    from test_v97r22_production import make_bridge
    from unittest.mock import Mock
    b=make_bridge()
    b._budgeted_conversation=Mock(side_effect=AssertionError("LLM proibido"))
    for q in ("qual o estado MOAC?","O que significa MOAC?","Como está o MOAC agora?"):
        r=b.send_command(q)
        assert r["status"]=="MOAC_STATUS"
        assert "Modelo Operacional Adaptativo Conceitual" in r["reply"]
        assert "MOAC.2A.2" in r["reply"]
        assert r["task_budget"]["inference_calls_used"]==0
    b._budgeted_conversation.assert_not_called()
