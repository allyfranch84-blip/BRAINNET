"""Bounded GUI-chat benchmark: compare sizes, fail without hidden inference."""
import json
from unittest.mock import Mock,patch
import pytest
from moac_benchmark import (parse_compact,fit_plan,fit_text,receipt,token_cap,
                            CompactPreview,limit_command,PlanError)
from moac_vehicle import realize,verify_realization
from inference_backend import InferenceResult
from test_moac_chat_vehicle import setup_bridge

def wire():
    return {"r":[
        {"s":"O Nexor","n":"s","p":"is","o":"um aparelho experimental"},
        {"s":"O Nexor","n":"s","p":"part","o":"um rotor"},
        {"s":"O rotor","n":"s","p":"fn","o":"transmitir movimento"},
        {"s":"O rotor","n":"s","p":"needs","o":"uma fonte de energia"}]}

def test_compact_no_heading_and_prefix():
    raw=json.dumps(wire(),ensure_ascii=False)
    preview=CompactPreview(800)
    deltas=[preview.feed(c) for c in raw]
    plan=parse_compact(raw)
    body,spans=realize(plan,body_only=True)
    assert "".join(deltas)==body
    assert len([d for d in deltas if d])>=2
    assert "#" not in body and "O rotor depende de" in body
    assert verify_realization(plan,body,spans,body_only=True)

def test_limit_and_size_eligibility():
    p=parse_compact(json.dumps(wire()))
    body,_=realize(p,body_only=True)
    fitted,cut=fit_plan(p,len(body)-10)
    short,_=realize(fitted,body_only=True)
    assert cut and len(short)<=len(body)-10 and body.startswith(short)
    assert fit_text("Primeira frase. Segunda frase longa.",20)==("Primeira frase.",True)
    assert receipt(800,"x"*640)["size_eligible"]
    assert not receipt(800,"x"*639)["size_eligible"]
    assert not receipt(800,"x"*800,truncated=True)["size_eligible"]
    assert limit_command("/veículo teste limite auto")==800
    assert token_cap(800)==464

def test_benchmark_single_inference_and_auto_unchanged(monkeypatch):
    b=setup_bridge(monkeypatch)
    b._budgeted_conversation=Mock(return_value=InferenceResult("x","local",json.dumps(wire()),"ollama",101,50,"stop"))
    b.send_command("/veiculo teste limite 800")
    b.send_command("/veiculo modo hibrido")
    r=b.send_command("Explique a fotossíntese")
    assert r["chat_vehicle"]["path"]=="VEHICLE_BENCHMARK_COMPACT"
    assert r["chat_vehicle"]["benchmark"]["chars"]==len(realize(parse_compact(json.dumps(wire())),body_only=True)[0])
    assert b._budgeted_conversation.call_count==1
    assert b._budgeted_conversation.call_args.kwargs["benchmark_limit"]==800
    b._budgeted_conversation.reset_mock()
    b._budgeted_conversation.return_value=InferenceResult("x","local","{","ollama",3,50,"stop")
    r=b.send_command("Explique a fotossíntese")
    assert r["chat_vehicle"]["path"]=="BENCHMARK_PLAN_FAILED"
    assert b._budgeted_conversation.call_count==1
    b.send_command("/veiculo teste limite off")
    assert b._vehicle_benchmark_limit is None

def test_direct_character_cap_and_same_request_budget(monkeypatch):
    b=setup_bridge(monkeypatch)
    b.get_conversation_status=Mock(return_value={"model":"local","profile":"PADRAO","automatic":False})
    b._push_event=Mock()
    requests=[]
    def stream(request):
        requests.append(request)
        yield {"channel":"CONTENT","text":"Uma frase simples. "*80}
        yield {"channel":"OPERATIONAL","finish_reason":"stop","output_tokens":222}
    backend=Mock()
    backend.stream_events.side_effect=stream
    b.send_command("/veiculo teste limite 800")
    b.send_command("/veiculo modo llm")
    with patch("inference_backend.HTTPInferenceBackend",return_value=backend):
        r=b.send_command("Explique a fotossíntese")
    assert requests[0].max_tokens==token_cap(800)
    assert r["chat_vehicle"]["benchmark"]["chars"]<=800
    assert r["chat_vehicle"]["benchmark"]["truncated"]
    content=[x.args[1]["text"] for x in b._push_event.call_args_list
             if x.args[0]=="aios:stream" and x.args[1]["channel"]=="CONTENT"]
    assert len("".join(content))<=800
