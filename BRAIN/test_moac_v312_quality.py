import io,json
from unittest.mock import Mock,patch
from research_sources import wikipedia_extracts,select_article
from moac_semantic import source_candidates
from moac_vehicle import memory_plan,realize
from moac_focus import CognitiveFocus
from moac_conceptual_memory import ConceptualIndex

def test_redirect_identity_and_durable_alias(tmp_path):
    source={"pageid":12,"title":"Ribossoma","extract":"Os ribossomas ou ribossomos são estruturas celulares. Uma cauda (incompleta","revisions":[{"revid":123}]}
    pages={"query":{"pages":[{"pageid":3,"title":"Célula","extract":"Texto."}]}}
    redirected={"query":{"redirects":[{"from":"Ribossomo","to":"Ribossoma"}],"pages":[source]}}
    opener=Mock(side_effect=[io.BytesIO(json.dumps(pages).encode()),io.BytesIO(json.dumps(redirected).encode())])
    rows=wikipedia_extracts("ribossomo",opener=opener)
    article=select_article("ribossomo",rows)
    assert article["title"]=="Ribossoma" and article["resolved_from"]=="ribossomo"
    candidates,_=source_candidates([article],"candidate:test")
    assert candidates and candidates[0].relation.subject=="ribossoma"
    assert candidates[0].source_alias=="ribossomo"
    idx=ConceptualIndex(tmp_path/"hmem_memory.db")
    idx.ingest_public("chat",article,candidates)
    recalled=idx.recall_public("chat","ribossomo","candidate:reopened")
    assert len(recalled)==1 and recalled[0].source_alias=="ribossomo"
    plan,_,_=memory_plan("ribossomo",recalled)
    assert "estruturas celulares" in realize(plan)[0]
    assert idx.recall_public("chat","ribossoma","candidate:reopened")
    assert not idx.recall_public("other","ribossomo","candidate:reopened")

def test_unconnected_redirect_rejected():
    from research_sources import _redirect_article
    payload={"query":{"redirects":[{"from":"Outro","to":"Ribossoma"}],
        "pages":[{"title":"Ribossoma","pageid":1,"extract":"Trecho."}]}}
    assert _redirect_article("ribossomo",timeout=1,opener=lambda *a,**k:io.BytesIO(json.dumps(payload).encode())) is None

def test_ligre_parenthetical_and_truncated_tail():
    article={"title":"Ligre","url":"https://pt.wikipedia.org/?oldid=67679451",
        "extract":"O ligre (em inglês: Liger) é um animal híbrido resultado do cruzamento entre um leão e uma tigresa. Um trecho incompleto (sem fechamento"}
    rows,_=source_candidates([article],"candidate:test")
    assert len(rows)==1 and rows[0].source_span.startswith("O ligre (em inglês: Liger)")
    plan,_,_=memory_plan("ligre",rows)
    assert "O ligre é um animal híbrido" in realize(plan)[0]

def test_natural_memory_question_never_reaches_motor():
    from test_v97r22_production import make_bridge
    b=make_bridge();b._active_workspace_chat="chat"
    b._situated_web_request=Mock(side_effect=AssertionError("motor"))
    b._budgeted_conversation=Mock(side_effect=AssertionError("LLM"))
    r=b.send_command("O que você aprendeu dos ligre?")
    assert r["status"]=="MOAC_RECALL"
    assert r["task_budget"]["inference_calls_used"]==0

def test_no_placeholder_diagram_or_prompt_example():
    from conversation_router import conversation_prompt
    from visual_scene import extract_optional_visual
    p=conversation_prompt("Como preparar macarrão?",[])
    assert '"label":"Entrada"' not in p
    payload={"explanation":"Fluxo conceitual","visual":{"version":1,"type":"diagram","title":"Processo",
        "nodes":[{"id":"a","label":"Entrada"},{"id":"b","label":"Saída"}],"edges":[{"from":"a","to":"b"}]}}
    reply="Texto útil.\n\n"+chr(96)*3+"brainnet-viz\n"+json.dumps(payload,ensure_ascii=False)+"\n"+chr(96)*3
    text,spec=extract_optional_visual(reply)
    assert spec is None and text=="Texto útil."

def test_unverified_procedure_not_learned():
    focus=CognitiveFocus()
    focus.observe_task({"status":"CONVERSATION","reply":"A massa possui ingredientes.","semantic_learning_blocked":True},
        {"task_id":"a","inflight":0,"inference_calls_used":1,"backend":"ollama"},chat_scope="chat")
    assert focus.snapshot()["candidate_relations"]==0
    assert focus.snapshot()["semantic_diagnostic"]["last"]=="UNVERIFIED_PROCEDURE_SKIPPED"
