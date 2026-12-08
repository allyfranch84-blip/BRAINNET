from unittest.mock import Mock, patch
import json
import threading
from moac_vehicle import chat_mode_command,chat_plan_eligible,definition_topic
from inference_backend import InferenceResult
from test_moac_vehicle import compact

import pytest
from pathlib import Path

@pytest.fixture(autouse=True)
def isolated_chat_storage(monkeypatch, tmp_path):
    """Keep chat regression off the operational H-MEM and user archive."""
    import moac_conceptual_memory as memory
    import BRAINNET
    import moac_taught_relations
    index = memory.ConceptualIndex
    operational = Path(BRAINNET.__file__).resolve().with_name('hmem_memory.db')
    isolated = tmp_path / 'hmem_memory.db'
    def factory(path, **kwargs):
        target = isolated if Path(path).resolve() == operational else path
        return index(target, **kwargs)
    monkeypatch.setattr(memory, 'ConceptualIndex', factory)
    monkeypatch.setenv('LOCALAPPDATA', str(tmp_path))
    monkeypatch.setenv('APPDATA', str(tmp_path))
    monkeypatch.delenv('BRAINNET_MOAC_EXPERIMENT', raising=False)
    monkeypatch.delenv('BRAINNET_TEACHER_WRITING_LAB', raising=False)
    monkeypatch.setattr(moac_taught_relations, 'recall_lesson', lambda *a, **k: None)

def setup_bridge(monkeypatch):
    from test_v97r22_production import make_bridge
    b=make_bridge()
    # Mirror the real constructor's in-memory task activity, without starting the host.
    from concept_activity import ConceptActivity
    b._concept_activity=ConceptActivity()
    b._kernel.minimal_mode=True
    b._active_workspace_chat="v2-chat"
    # make_bridge bypasses __init__; mirror the app-choice state required
    # by the actual minimal-profile router, without bypassing that router.
    b._p4_lock=threading.Lock()
    b._pending_app_choice=None
    b._semantic_sequence_lock=threading.Lock()
    b._p4_pending={}
    b._motor_plan_cache={}
    b._workspace_context_ids=[]
    monkeypatch.setenv("BRAINNET_MOTOR_SEMANTIC","1")
    b._browser_capability_context=Mock(return_value={})
    return b

def test_general_intent_gate():
    assert chat_mode_command("/veículo modo híbrido")=="hibrido"
    assert definition_topic("O que é uma sinapse?")=="sinapse"
    assert chat_plan_eligible("Explique a fotossíntese")
    assert chat_plan_eligible("Como funciona um motor elétrico?")
    assert not chat_plan_eligible("Como fazer macarrão?")
    assert not chat_plan_eligible("Explique isso")
    assert not chat_plan_eligible("Explique a fotossíntese em 500 palavras")


def test_minimal_bridge_persists_and_recalls_public_evidence_without_vsa(monkeypatch,tmp_path):
    import moac_conceptual_memory
    import workspace_chat_archive
    bridge=setup_bridge(monkeypatch)
    bridge._kernel.vsa=None
    bridge._kernel._kiwix_hmem=None
    db=tmp_path/'hmem_memory.db'
    index_class=moac_conceptual_memory.ConceptualIndex
    monkeypatch.setattr(moac_conceptual_memory,'ConceptualIndex',lambda path,**kwargs:index_class(db,**kwargs))
    available={'v2-chat','other-chat'}
    monkeypatch.setattr(workspace_chat_archive,'concept_scope_available',lambda scope:scope in available)
    source={'title':'Sinapse','url':'https://pt.wikipedia.org/?oldid=71101754',
            'extract':'Uma sinapse é uma junção entre neurônios.'}
    focus=bridge._get_moac_focus()
    focus.observe_task({'status':'SOURCES_FOUND','reply':source['extract'],
        'sources':[source],'research_origin':'wikipedia_extracts'},
        {'task_id':'audit-test','inflight':0,'inference_calls_used':0},chat_scope='v2-chat')
    assert focus.snapshot()['counts']['durable_units_added'] == 1
    fresh=setup_bridge(monkeypatch)
    fresh._kernel.vsa=None
    fresh._kernel._kiwix_hmem=None
    assert fresh._get_moac_focus().recall_candidates('sinapse','other-chat')
    index=index_class(db)
    index.ingest('v2-chat',kind='document',reference='fixture:personal',label='Fixture',
        text='Dado fictício.',proposals=[dict(kind='relation',roles={'subject':'fixture',
        'predicate':'is_a','object':'dado fictício'},gloss='',start=0,end=14)])
    available.remove('v2-chat')
    index.delete_scope('v2-chat')
    assert not index.query('v2-chat','fixture',role='subject')
    assert not fresh._get_moac_focus().recall_candidates('sinapse','v2-chat')
    assert fresh._get_moac_focus().recall_candidates('sinapse','other-chat')
    from workspace_concept_projection import build_graph
    graph=build_graph(index,None,[],pdag_path=tmp_path/'unused.db',public_only=True)
    assert any(node['label']=='sinapse' for node in graph['nodes'])
    default_graph=build_graph(index,None,[],pdag_path=tmp_path/'unused.db')
    assert any(node['label']=='sinapse' and 'chat_scope' not in node for node in default_graph['nodes'])
    assert fresh._kernel.vsa is None

def test_app_opening_uses_existing_grounded_route_before_situated_model(monkeypatch):
    bridge=setup_bridge(monkeypatch)
    bridge._execute_semantic_motor=Mock(return_value={'status':'TEST_NO_DISPATCH','dispatched':False})
    bridge._translate_desktop_goal=Mock(side_effect=AssertionError('unexpected situated model'))
    for text in ('Abra o Paint','Inicie o Bloco de Notas','Execute a Calculadora'):
        assert bridge._send_command_impl(text)['status']=='TEST_NO_DISPATCH'
    assert bridge._execute_semantic_motor.call_count==3
    assert not bridge._send_command_impl('Não abra o Paint')['dispatched']
    from intent_grounding import direct_app_request
    assert direct_app_request('Como abrir o Paint?') is None
    assert bridge._execute_semantic_motor.call_count==3

def test_cold_vehicle_first_and_llm_direct_independent(monkeypatch):
    b=setup_bridge(monkeypatch)
    focus=b._get_moac_focus()
    focus.recall_candidates=Mock(side_effect=AssertionError("no retrieval"))
    b._readonly_research=Mock(side_effect=AssertionError("no research"))
    b._chat_history=[{"role":"ai","text":"CONTEXT_SENTINEL_987"}]
    b._budgeted_conversation=Mock(side_effect=[
        InferenceResult("x","local",json.dumps(compact()),"ollama",120,30,"stop"),
        InferenceResult("y","local","Resposta independente.","ollama",12,40,"stop")])
    assert b.send_command("/veiculo modo hibrido")["status"]=="CONFIGURED"
    r=b.send_command("Explique um mundo fictício")
    assert r["status"]=="VEHICLE_READY"
    assert r["chat_vehicle"]["path"]=="VEHICLE_MODEL_PLAN"
    assert r["moac_diagnostic"] and focus.snapshot()["candidate_relations"]==0
    assert b.send_command("/veiculo modo llm")["status"]=="CONFIGURED"
    r=b.send_command("Explique um mundo fictício")
    assert r["chat_vehicle"]["path"]=="LLM_DIRECT"
    assert b._budgeted_conversation.call_count==2
    for call in b._budgeted_conversation.call_args_list:
        assert "CONTEXT_SENTINEL_987" not in call.args[0]
    assert "O Nexor" not in b._budgeted_conversation.call_args.args[0]
    assert focus.snapshot()["candidate_relations"]==0

def test_auto_reuse_in_normal_chat(monkeypatch):
    from moac_semantic import source_candidates
    b=setup_bridge(monkeypatch)
    rows,_=source_candidates([{"title":"Sinapse","url":"https://pt.wikipedia.org/?oldid=71101754",
        "extract":"Sinapses são zonas ativas de contato entre neurônios."}],"candidate:test")
    b._get_moac_focus().recall_candidates=Mock(return_value=rows)
    # Reproduce a real archived-but-unstudied source without writing any DB.
    source={'title':'Sinapse','url':'https://pt.wikipedia.org/?oldid=71101754',
            'extract':'Sinapses são zonas ativas de contato entre neurônios.','claims':[]}
    def durable(action, scope, first, second):
        assert action == 'sources', 'unexpected durable mutation or retrieval'
        return (source,)
    b._moac_durable_public=Mock(side_effect=durable)
    b._readonly_research=Mock(side_effect=AssertionError("no new search"))
    b._budgeted_conversation=Mock(side_effect=AssertionError("no inference"))
    r=b.send_command("O que é uma sinapse?")
    assert r["status"]=="VEHICLE_READY"
    assert r["chat_vehicle"]["path"]=="VEHICLE_MEMORY"
    assert "Sinapses são" in r["reply"]
    assert r["task_budget"]["inference_calls_used"]==0

def test_hybrid_invalid_plan_fallback_visible(monkeypatch):
    b=setup_bridge(monkeypatch)
    b._budgeted_conversation=Mock(side_effect=[
        InferenceResult("x","local","{","ollama",3,30,"stop"),
        InferenceResult("y","local","Resposta de fallback.","ollama",12,40,"stop")])
    b.send_command("/veiculo modo hibrido")
    r=b.send_command("Explique a fotossíntese")
    assert r["status"]=="CONVERSATION"
    assert r["chat_vehicle"]["path"]=="LLM_FALLBACK"
    assert r["chat_vehicle"]["fallback"]=="INVALID_JSON"
    assert b._budgeted_conversation.call_count==2

def test_hybrid_procedure_not_misrepresented_as_definition(monkeypatch):
    b=setup_bridge(monkeypatch)
    b._budgeted_conversation=Mock(return_value=InferenceResult("y","local","Resposta procedural.","ollama",12,40,"stop"))
    b.send_command("/veiculo modo hibrido")
    r=b.send_command("Como fazer macarrão?")
    assert r["chat_vehicle"]["path"]=="LLM_FALLBACK"
    assert b._budgeted_conversation.call_count==1


def test_chat_realizes_section_before_teacher_finishes(monkeypatch):
    b=setup_bridge(monkeypatch)
    b.get_conversation_status=Mock(return_value={"model":"local","profile":"PADRAO","automatic":False})
    b._push_event=Mock()
    q=compact()
    prefix='{"t":'+json.dumps(q["t"],ensure_ascii=False)+',"s":['
    first=json.dumps(q["s"][0],ensure_ascii=False)
    tail=','.join(json.dumps(x,ensure_ascii=False) for x in q["s"][1:])+']}'
    def stream(request):
        assert request.json_schema is not None
        yield {"channel":"CONTENT","text":prefix+first+","}
        # Observe the UI event before the teacher supplies the rest.
        content=[c.args[1]["text"] for c in b._push_event.call_args_list
                 if c.args[0]=="aios:stream" and c.args[1]["channel"]=="CONTENT"]
        assert content and "O Nexor possui um Tavor." in content[0]
        assert "A cidade" not in content[0]
        yield {"channel":"CONTENT","text":tail}
        yield {"channel":"OPERATIONAL","finish_reason":"stop","output_tokens":120}
    backend=Mock()
    backend.stream_events.side_effect=stream
    b.send_command("/veiculo modo hibrido")
    with patch("inference_backend.HTTPInferenceBackend",return_value=backend):
        result=b.send_command("Explique um mundo fictício")
    assert result["status"]=="VEHICLE_READY"
    assert result["chat_vehicle"]["preview_sections"]==3
    assert result["chat_vehicle"]["first_expression_s"]>=0
    assert result["task_budget"]["inference_calls_used"]==1
    assert "Prévia procedural em construção" not in result["reply"]
    backend.generate.assert_not_called()

def test_public_recall_never_creates_or_initializes_memory(monkeypatch, tmp_path):
    import sqlite3
    import workspace_chat_archive
    from types import SimpleNamespace
    from moac_conceptual_memory import ConceptualIndex
    bridge=setup_bridge(monkeypatch)
    path=tmp_path/'legacy.db'
    bridge._kernel._kiwix_hmem=SimpleNamespace(conceptual_index=ConceptualIndex(path))
    monkeypatch.setattr(workspace_chat_archive,'concept_scope_available',lambda scope:True)
    assert bridge._moac_durable_public('recall','v2-chat','sinapse','candidate:test') == ()
    assert not path.exists()
    with sqlite3.connect(path) as con:
        con.execute('CREATE TABLE legacy_marker (value TEXT)')
    before=path.read_bytes()
    assert bridge._moac_durable_public('recall','v2-chat','sinapse','candidate:test') == ()
    assert path.read_bytes()==before


def test_function_construction_reaches_daily_chat_without_neural_call(monkeypatch):
    from unittest.mock import Mock
    b=setup_bridge(monkeypatch)
    from moac_focus import CognitiveFocus
    b._moac_focus=CognitiveFocus()
    focus=b._get_moac_focus()
    for subject,body,revision,scope in [
        ('Lâmpada','Lâmpada serve para iluminar ambientes.',61,'v2-chat'),
        ('Bomba','Bomba serve para transportar água.',62,'v2-chat'),
        ('Bateria','Bateria é um dispositivo. Bateria tem como função armazenar energia.',63,'v2-chat'),
        ('Torneira','Torneira serve para controlar água.',64,'other'),
    ]:
        focus.observe_task({'status':'SOURCES_FOUND','reply':body,'research_origin':'wikipedia_extracts',
            'sources':[{'title':subject,'extract':body,'url':f'https://pt.wikipedia.org/?oldid={revision}'}]},
            {'task_id':f'function-frame-{revision}','inflight':0,'inference_calls_used':0},
            chat_scope=scope)
    b._readonly_research=Mock(side_effect=AssertionError('network'))
    b._budgeted_conversation=Mock(side_effect=AssertionError('LLM'))
    result=b.send_command('O que é uma bateria?')
    assert result['status']=='VEHICLE_READY'
    assert 'Bateria serve para armazenar energia.' in result['reply']
    assert result['task_budget']['inference_calls_used']==0
    used=result['chat_vehicle']['language_learning']['used']
    assert any(x['bridge']=='serve para' and x['support']==2 for x in used)
    assert all('64' not in ref for x in used for ref in x['evidence'])
