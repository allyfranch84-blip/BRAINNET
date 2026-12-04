from unittest.mock import Mock,patch
from abstract_understanding import Relation
from moac_constructions import AlignedExample,learn_frames,choose_frame,realize_relation
from moac_vehicle import expand_memory_plan,realize,verify_realization
from test_moac_v33_expansion import corpus


def e(s,o,lang,ss,os,bridge,ref,predicate="has_part"):
    return AlignedExample(Relation(s,predicate,o,"scope"),lang,"singular",ss,os,
                          ss+" "+bridge+" "+os+".",ref)


def test_construction_and_lexicon_transfer_without_inference():
    # Same concept IDs; different surface forms, independently induced.
    examples=[]
    for lang,bridge,pairs in [
        ("pt","contém",[("roda","eixo","A roda","um eixo"),
                        ("motor","rotor","O motor","um rotor"),
                        ("caixa","mola","A caixa","uma mola"),
                        ("porta","dobradica","A porta","uma dobradiça")]),
        ("en","contains",[("roda","eixo","The wheel","an axle"),
                          ("motor","rotor","The motor","a rotor"),
                          ("caixa","mola","The box","a spring"),
                          ("porta","dobradica","The door","a hinge")])]:
        examples.extend(e(s,o,lang,ss,os,bridge,lang+str(i))
                        for i,(s,o,ss,os) in enumerate(pairs))
    target=Relation("caixa","has_part","dobradica","scope")
    # Target combination not in any example. Its semantic validity is
    # deliberately not claimed: this tests surface realization only.
    pt=realize_relation(target,"pt","singular",examples)
    en=realize_relation(target,"en","singular",examples)
    assert pt["text"]=="A caixa contém uma dobradiça."
    assert en["text"]=="The box contains a hinge."
    assert pt["frame"]["support"]==en["frame"]["support"]==2
    assert not pt["facts_verified"] and not en["grammar_verified"]
    assert realize_relation(Relation("caixa","has_part","dobradica","other"),
                            "pt","singular",examples) is None
    assert realize_relation(target,"fr","singular",examples) is None


def test_no_pattern_from_duplicate_or_negative():
    a=e("a","b","en","A wheel","an axle","contains","one")
    assert not learn_frames([a,a,a])
    b=e("c","d","en","A box","a spring","does not contain","two")
    assert not learn_frames([a,b])


def test_memory_realizes_chunks_before_return():
    data=corpus()
    plan,refs,urls,meta=expand_memory_plan("nexor",data["nexor"],lambda n:data.get(n,()))
    chunks=[]
    text,spans=realize(plan,on_chunk=chunks.append)
    assert len(chunks)>1 and "Virel é um sensor" not in chunks[0]
    assert "".join(chunks)==text and verify_realization(plan,text,spans)


def test_live_memory_and_final_prefix(monkeypatch):
    from test_moac_chat_vehicle import setup_bridge
    b=setup_bridge(monkeypatch)
    data=corpus()
    b._get_moac_focus().recall_candidates=Mock(side_effect=lambda n,scope,**kw:data.get(n,()))
    b._readonly_research=Mock(side_effect=AssertionError("network"))
    b._budgeted_conversation=Mock(side_effect=AssertionError("LLM"))
    b._push_event=Mock()
    r=b.send_command("O que é um Nexor?")
    chunks=[x.args[1] for x in b._push_event.call_args_list if x.args[0]=="aios:stream"]
    content=[x for x in chunks if x["channel"]=="CONTENT"]
    assert len(content)>1 and chunks[-1]["state"]=="COMPLETED"
    assert [x["sequence"] for x in chunks]==list(range(len(chunks)))
    assert r["reply"].startswith("".join(x["text"] for x in content))
    assert r["chat_vehicle"]["memory_stream_chunks"]==len(content)
    assert r["task_budget"]["inference_calls_used"]==0


def test_direct_stream_replaces_old_preview_and_hides_visual_json(monkeypatch):
    from test_moac_chat_vehicle import setup_bridge
    b=setup_bridge(monkeypatch)
    b.get_conversation_status=Mock(return_value={"model":"local","profile":"PADRAO","automatic":False})
    b._push_event=Mock()
    def stream(request):
        yield {"channel":"CONTENT","text":"Primeira frase. "}
        assert any(x.args[0]=="aios:stream" and x.args[1]["text"]=="Primeira frase. "
                   for x in b._push_event.call_args_list)
        yield {"channel":"CONTENT","text":"Segunda frase.\n\n"+chr(96)*3+"brain"}
        yield {"channel":"CONTENT","text":"net-viz\n{\"private_wire\":123}\n"+chr(96)*3}
        yield {"channel":"OPERATIONAL","finish_reason":"stop","output_tokens":12}
    backend=Mock()
    backend.stream_events.side_effect=stream
    b.send_command("/veiculo modo llm")
    with patch("inference_backend.HTTPInferenceBackend",return_value=backend):
        r=b.send_command("Explique a fotossíntese")
    assert r["chat_vehicle"]["path"]=="LLM_DIRECT"
    assert "Primeira frase. Segunda frase." in r["reply"]
    live="".join(x.args[1]["text"] for x in b._push_event.call_args_list
                 if x.args[0]=="aios:stream" and x.args[1]["channel"]=="CONTENT")
    assert "private_wire" not in live and "brainnet-viz" not in live
    backend.generate.assert_not_called()


def test_live_chat_reuses_construction_from_unrelated_prior_topics(monkeypatch):
    from test_moac_chat_vehicle import setup_bridge
    b=setup_bridge(monkeypatch)
    focus=b._get_moac_focus()
    def observe(subject,body,revision,scope="v2-chat"):
        focus.observe_task({"status":"SOURCES_FOUND","reply":body,
            "research_origin":"wikipedia_extracts","sources":[{"title":subject,
            "extract":body,"url":"https://pt.wikipedia.org/?oldid="+str(revision)}]},
            {"task_id":"source-"+str(revision),"inflight":0,"inference_calls_used":0},
            chat_scope=scope)
    observe("Rotor","O Rotor contém um eixo.",301)
    observe("Relógio","O Relógio contém uma mola.",302)
    observe("Nexor","O Nexor é um aparelho experimental. O Nexor possui um Tavor.",303)
    observe("Frasco","O Frasco contém água.",304,"other")
    assert len(focus.public_construction_candidates("other"))==1
    b._readonly_research=Mock(side_effect=AssertionError("network"))
    b._budgeted_conversation=Mock(side_effect=AssertionError("LLM"))
    r=b.send_command("O que é um Nexor?")
    assert r["status"]=="VEHICLE_READY"
    assert "O Nexor contém um Tavor." in r["reply"]
    assert "O Rotor" not in r["reply"] and "O Relógio" not in r["reply"]
    assert r["chat_vehicle"]["language_learning"]["reused_claims"]>=1
    used=r["chat_vehicle"]["language_learning"]["used"]
    assert any(x["bridge"]=="contém" and x["support"]==2 for x in used)
    assert r["task_budget"]["inference_calls_used"]==0
    assert all("304" not in ref for x in used for ref in x["evidence"])
