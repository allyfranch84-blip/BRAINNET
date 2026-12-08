# ==============================================================================
# BRAINNET v7 - SISTEMA OPERACIONAL COGNITIVO
# MODULO: test_pdag_engine.py
# FUNCAO: Testes bloqueantes T1-T8 para a Plasticidade Hebbiana e P-DAG.
# Tag: [BN_TEST_PDAG]
# ==============================================================================

import os
from contextlib import closing
import tempfile
import time
import pytest

from pdag_engine import MyelinatedPDAGEngine

@pytest.fixture
def pdag():
    tmp = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
    tmp.close()
    engine = MyelinatedPDAGEngine(db_path=tmp.name, max_nodes=100, dim=1000)
    try:
        yield engine
    finally:
        engine.close()
        if os.path.exists(tmp.name):
            os.remove(tmp.name)

def test_t1_hebbian_pure(pdag):
    """T1: Reforço estável com latência de 1s."""
    w, s, m = pdag.update_hebbian("ctx1", lambda_obs=1, delta_t=1.0, sigma_lat=0.0)
    assert w == pytest.approx(0.75)
    assert s == 1
    assert not m

def test_t2_reg_dt_zero(pdag):
    """T2: Regularização Δt→0 (amortecedor impede explosão)."""
    w, s, m = pdag.update_hebbian("ctx2", lambda_obs=1, delta_t=0.001, sigma_lat=0.0)
    assert w == pytest.approx(0.75)
    assert s == 1

def test_t3_asymmetric_punish(pdag):
    """T3: Punição assimétrica (λ=0) gera queda drástica."""
    pdag.update_hebbian("ctx3", lambda_obs=1, delta_t=0.001, sigma_lat=0.0)
    pdag.weights[pdag.id_to_index["ctx3"]] = 2.0
    
    w, s, m = pdag.update_hebbian("ctx3", lambda_obs=0, delta_t=1.0, sigma_lat=0.0)
    assert w < 0.80
    assert s == 0
    assert not m

def test_t4_myelination_n4(pdag):
    """T4: Quatro sucessos atingem media >= 0.85 e variancia <= 0.02."""
    for _ in range(4):
        w, s, m = pdag.update_hebbian("ctx4", lambda_obs=1, delta_t=0.001, sigma_lat=0.0)
    
    assert s == 4
    assert m is True
    assert pdag.is_myelinated[pdag.id_to_index["ctx4"]] is True or pdag.is_myelinated[pdag.id_to_index["ctx4"]] == True

def test_t5_demyelination(pdag):
    """T5: Desmielinização imediata na primeira falha."""
    for _ in range(4):
        pdag.update_hebbian("ctx5", lambda_obs=1, delta_t=0.001, sigma_lat=0.0)
    
    assert pdag.is_myelinated[pdag.id_to_index["ctx5"]] == True
    
    pdag.update_hebbian("ctx5", lambda_obs=0, delta_t=1.0, sigma_lat=0.0)
    assert pdag.is_myelinated[pdag.id_to_index["ctx5"]] == False

def test_t6_ebbinghaus(pdag):
    """T6: Poda de Ebbinghaus após 90 dias sem acesso."""
    pdag.update_hebbian("ctx6", lambda_obs=1, delta_t=1.0, sigma_lat=0.0)
    
    idx = pdag.id_to_index["ctx6"]
    pdag.last_active[idx] = time.time() - (95 * 86400)
    pdag.weights[idx] = 0.04
    
    pruned = pdag.apply_ebbinghaus_decay(90.0)
    assert pruned == 1
    assert pdag.weights[idx] == 0.0

def test_t7_async_persist(pdag):
    """T7: Persistência assíncrona no SQLite (Write-Behind)."""
    import sqlite3
    pdag.update_hebbian("ctx7", lambda_obs=1, delta_t=1.0, sigma_lat=0.0)
    pdag.flush_pending_writes(2.0)
    
    with closing(sqlite3.connect(pdag.db_path)) as conn:
        cursor = conn.execute("SELECT weight FROM pdag_nodes WHERE context_key = 'ctx7'")
        row = cursor.fetchone()
        assert row is not None
        assert row[0] == pytest.approx(0.75)

def test_t8_compat_find_path(pdag):
    """T8: Compatibilidade com causal_trajectory.py (chave 'passos')."""
    # Quatro observacoes factuais satisfazem os cortes do posterior Beta.
    pipeline = {"passos": [{"acao": "WAIT"}], "tempo_total_ms": 1.0}
    
    pdag.record_execution(
        context_key="trajectory:ctx8",
        intent="ctx8",
        pipeline=pipeline,
        reinforcement=0.85,
        vsa_engine=None
    )
    for _ in range(3):
        pdag.record_execution("trajectory:ctx8", "ctx8", pipeline, 0.85)
    
    pdag.flush_pending_writes(2.0)
    
    res = pdag.find_myelinated_path("trajectory:ctx8")
    assert res is not None
    assert "passos" in res
    assert res["passos"][0]["acao"] == "WAIT"


def _record_verified_fixture(pdag, key, intent):
    # Synthetic historical evidence, no native action is performed.
    pdag.record_demonstration(key,intent,{"passos":[{"acao":"CLICK",
        "feedback":{"lambda_obs":1,"ncd_real":.5,"observed_hwnd":7}}]})
    assert pdag.flush_pending_writes(5.)


def test_exact_proposal_consumes_persisted_intent_and_remains_read_only(pdag):
    import sqlite3
    _record_verified_fixture(pdag,"trajectory:abrir teste","abrir teste")
    def dump():
        with closing(sqlite3.connect(pdag.db_path)) as conn:
            return list(conn.iterdump())
    before=dump()
    r=pdag.propose_verified_procedure("trajectory:abrir teste",{"hwnd":7,"pid":8},
                                     expected_intent="  ABRIR TESTE ")
    assert r["status"]=="PROPOSED" and r["historically_verified"]
    assert r["context_revalidation_required"] and not r["execution_authorized"]
    assert r["steps"][0]["acao"]=="CLICK"
    assert dump()==before
    r["steps"].clear()
    assert pdag.propose_verified_procedure("trajectory:abrir teste",{"hwnd":7,"pid":8},
                                          expected_intent="abrir teste")["steps"]


def test_proposal_refuses_persisted_goal_mismatch(pdag):
    _record_verified_fixture(pdag,"trajectory:abrir teste","outro objetivo")
    assert pdag.propose_verified_procedure("trajectory:abrir teste",{"hwnd":7,"pid":8},
                                          expected_intent="abrir teste") is None


@pytest.mark.parametrize("suffix",[""," a"," b"])
def test_legacy_prefix_collision_never_used_by_strict_proposal(pdag,suffix):
    prefix="x"*40
    _record_verified_fixture(pdag,"trajectory:"+prefix,prefix+" original")
    assert pdag.propose_verified_procedure("trajectory:"+prefix,{"hwnd":7,"pid":8},
                                          expected_intent=prefix+suffix) is None


def test_exact_proposal_refuses_retracted_or_unverified(pdag):
    key="trajectory:abrir teste"
    pdag.record_human_demonstration(key,"abrir teste",{"passos":[{"acao":"CLICK"}]})
    assert pdag.propose_verified_procedure(key,{"hwnd":7,"pid":8},expected_intent="abrir teste") is None
    _record_verified_fixture(pdag,key,"abrir teste")
    pdag.deactivate_route(key)
    assert pdag.propose_verified_procedure(key,{"hwnd":7,"pid":8},expected_intent="abrir teste") is None


@pytest.mark.parametrize("mode",["ready","scope_changed","budget_changed","long","disabled","no_budget"])
def test_existing_kernel_procedure_proposal_boundary(pdag,monkeypatch,mode):
    import ast
    import os
    import logging
    from pathlib import Path
    from types import SimpleNamespace as NS
    from unittest.mock import Mock
    _record_verified_fixture(pdag,"trajectory:abrir teste","abrir teste")
    tree=ast.parse(Path(__file__).with_name("BRAINNET.py").read_text(encoding="utf-8-sig"))
    method=next(n for n in ast.walk(tree) if isinstance(n,ast.FunctionDef)
                and n.name=="_executar_comando_interno")
    branch=next(n for n in ast.walk(method) if isinstance(n,ast.If)
                and "BRAINNET_PROCEDURAL_PROPOSALS" in ast.unparse(n.test))
    wrapper=ast.parse("def run(self,prompt_raw,ctx_agora):\n    pass\n    return ctx_agora")
    wrapper.body[0].body[0]=branch
    budget=NS(check_active=Mock())
    current=NS(get=lambda:budget if mode!="no_budget" else None)
    host=NS(_active_workspace_chat="chat-a")
    def read(*args,**kwargs):
        result=pdag.propose_verified_procedure(*args,**kwargs)
        if mode=="scope_changed":host._active_workspace_chat="chat-b"
        if mode=="budget_changed":current.get=lambda:None
        return result
    provider=NS(propose_verified_procedure=Mock(side_effect=read))
    host._kernel=NS(pdag=provider)
    env=dict(os=os,current_task_budget=current,logger=logging.getLogger("test"))
    exec(compile(ast.fix_missing_locations(wrapper),"kernel_proposal_branch","exec"),env)
    if mode=="disabled":monkeypatch.delenv("BRAINNET_PROCEDURAL_PROPOSALS",raising=False)
    else:monkeypatch.setenv("BRAINNET_PROCEDURAL_PROPOSALS","1")
    original={"hwnd":7,"pid":8}
    r=env["run"](host,"x"*40+" a" if mode=="long" else "abrir teste",original)
    assert ("procedural_proposal" in r)==(mode=="ready")
    assert "procedural_proposal" not in original
    if mode in ("long","disabled","no_budget"):
        provider.propose_verified_procedure.assert_not_called()
    else:
        provider.propose_verified_procedure.assert_called_once_with(
            "trajectory:abrir teste",original,expected_intent="abrir teste")
        assert budget.check_active.call_count==2
    if mode=="ready":
        receipt=r["procedural_proposal"]
        assert not receipt["execution_authorized"]
        assert receipt["route_version"]==pdag.route_versions("abrir teste")[-1]["version"]
        assert len(receipt["route_spec_sha256"])==64
        assert receipt["source_kind"]=="exact_objective_read"


@pytest.mark.parametrize("kind",["myelinated","teacher","taught"])
def test_objective_reader_preserves_exact_existing_route_types(pdag,kind):
    key="trajectory:rota teste"
    if kind=="teacher":
        _record_verified_fixture(pdag,key,"rota teste")
    elif kind=="taught":
        pdag.record_human_demonstration(key,"rota teste",{"passos":[{"acao":"CLICK"}]})
    else:
        for _ in range(4):
            pdag.record_execution(key,"rota teste",{"passos":[{"acao":"WAIT"}]},.85)
    assert pdag.flush_pending_writes(5.)
    result=pdag.find_objective_path("rota teste")
    assert result and result["__meta__"]["context_key"]==key
    assert result["__meta__"]["teacher_verified"]==(kind=="teacher")
    assert result["__meta__"]["is_myelinated"]==(kind!="taught")
    assert result["__meta__"]["execution_authorized"] is False
    assert result["__meta__"]["context_revalidation_required"] is True
    assert bool(pdag.find_objective_path("rota teste",teacher_only=True))==(kind=="teacher")


@pytest.mark.parametrize("mode",["ready","mismatch","long","structured","legacy_provider","retracted"])
def test_trajectory_existing_fast_path_uses_exact_reader(pdag,mode):
    """Real checked-in selection fragment, real SQLite; no execution."""
    import ast
    from pathlib import Path
    from types import SimpleNamespace as NS
    from unittest.mock import Mock
    objective="rota teste" if mode!="long" else "x"*40+" final"
    key="trajectory:"+objective[:40]
    _record_verified_fixture(pdag,key,"outro objetivo" if mode=="mismatch" else objective)
    if mode=="retracted":pdag.deactivate_route(key)
    tree=ast.parse(Path(__file__).with_name("causal_trajectory.py").read_text(encoding="utf-8-sig"))
    method=next(n for n in ast.walk(tree) if isinstance(n,ast.AsyncFunctionDef)
                and n.name=="executar_trajetoria_completa")
    body=method.body
    start=next(i for i,n in enumerate(body) if isinstance(n,ast.Assign)
        and any(isinstance(t,ast.Name) and t.id=="goals" for t in n.targets))
    end=next(i for i,n in enumerate(body[start:],start) if isinstance(n,ast.If)
        and ast.unparse(n.test).startswith("habito and"))
    wrapper=ast.parse("def run(self,objetivo):\n    pass\n    return habito")
    wrapper.body[0].body=body[start:end]+wrapper.body[0].body[1:]
    read=Mock(wraps=pdag.find_objective_path)
    forbidden=Mock(side_effect=AssertionError("legacy approximate read"))
    provider=NS(find_myelinated_path=forbidden,find_taught_path=forbidden)
    if mode!="legacy_provider":provider.find_objective_path=read
    env={"parse_objectives":lambda _: ["fresh"] if mode=="structured" else []}
    exec(compile(ast.fix_missing_locations(wrapper),"trajectory_selection","exec"),env)
    result=env["run"](NS(pdag=provider),objective)
    assert bool(result)==(mode=="ready")
    forbidden.assert_not_called()
    if mode in ("structured","legacy_provider"):read.assert_not_called()
    else:read.assert_called_once_with(objective)


def test_new_long_objective_storage_does_not_overwrite_legacy_route(pdag):
    from pdag_engine import trajectory_storage_key
    import sqlite3
    prefix="x"*40
    legacy="trajectory:"+prefix
    _record_verified_fixture(pdag,legacy,prefix+" historical")
    a,b=prefix+" A",prefix+" a"
    ka,kb=trajectory_storage_key(a),trajectory_storage_key(b)
    assert len({legacy,ka,kb})==3
    assert ka.startswith("trajectory-full:v1:")
    for key,objective in ((ka,a),(kb,b)):
        pdag.record_execution(key,objective,{"passos":[{"acao":"WAIT"}]},.85)
    assert pdag.flush_pending_writes(5.)
    with closing(sqlite3.connect(pdag.db_path)) as conn:
        rows=dict(conn.execute("SELECT context_key,intent FROM pdag_nodes"))
    assert rows=={legacy:prefix+" historical",ka:a,kb:b}
    # New records remain historical only until a long-objective replay gate.
    assert pdag.find_objective_path(a) is None
    assert pdag.find_objective_path(b) is None
    assert trajectory_storage_key(" ABRIR TESTE ")=="trajectory:abrir teste"


@pytest.mark.parametrize("size",[39,40,41,100])
def test_trajectory_storage_key_boundary(size):
    from pdag_engine import trajectory_storage_key
    objective="X"*size
    key=trajectory_storage_key(objective)
    assert (key.startswith("trajectory-full:v1:"))==(size>=40)
    assert key==trajectory_storage_key(" "+objective+" ")


def test_real_trajectory_uses_shared_storage_key_and_no_truncated_ghrr():
    import ast
    from pathlib import Path
    from pdag_engine import trajectory_storage_key
    from types import SimpleNamespace
    from unittest.mock import Mock
    tree=ast.parse(Path(__file__).with_name("causal_trajectory.py").read_text(encoding="utf-8-sig"))
    execute=next(n for n in ast.walk(tree) if isinstance(n,ast.AsyncFunctionDef)
                 and n.name=="executar_trajetoria_completa")
    assign=next(n for n in execute.body if isinstance(n,ast.Assign)
                and any(isinstance(t,ast.Name) and t.id=="chave_pdag" for t in n.targets))
    env={"objetivo":"x"*40+" outro","trajectory_storage_key":trajectory_storage_key}
    exec(compile(ast.Module(body=[assign],type_ignores=[]),"storage_key","exec"),env)
    assert env["chave_pdag"]==trajectory_storage_key(env["objetivo"])
    decompose=next(n for n in ast.walk(tree) if isinstance(n,ast.FunctionDef)
                   and n.name=="decompor_trajetoria_cognitiva")
    read=next(n for n in decompose.body if isinstance(n,ast.If)
              and "syntactic_pdag" in ast.unparse(n.test))
    write=next(n for n in execute.body if isinstance(n,ast.If)
               and "syntactic_pdag" in ast.unparse(n.test))
    provider=SimpleNamespace(syntactic_pdag=Mock())
    for guard in (read,write):
        expr=ast.Expression(guard.test)
        assert eval(compile(expr,"ghrr_guard","eval"),{"self":provider,"objetivo":"rota teste","learn":True}) is True
        assert eval(compile(expr,"ghrr_guard","eval"),{"self":provider,"objetivo":"x"*40+" outro","learn":True}) is False
        assert "[:40]" not in ast.unparse(guard)


@pytest.mark.parametrize("mode",["complete","missing","duplicate","wrong_objective",
    "wrong_step","wrong_ncd","wrong_count","other_route","not_observed"])
def test_semantic_skill_executor_requires_persisted_transition_evidence(pdag,mode):
    import sqlite3
    import json
    from pdag_engine import trajectory_storage_key
    objective="rota teste"
    key=trajectory_storage_key(objective)
    with closing(sqlite3.connect(pdag.db_path)) as conn, conn:
        conn.execute("INSERT INTO concepts (id,definicao,status_habilidade) VALUES ('teste','fixture',1)")
        conn.execute("INSERT INTO concept_skill_routes VALUES ('teste',?)",(key,))
    steps=[{"acao":"WAIT","feedback":{"lambda_obs":1,"ncd_real":.3}},
           {"acao":"WAIT","feedback":{"lambda_obs":1,"ncd_real":.4}}]
    for i,step in enumerate(steps):
        if mode=="missing" and i==1:continue
        for repeat in range(2 if mode=="duplicate" and i==1 else 1):
            pdag.record_transition("before","action","after",1,
                .1 if mode=="wrong_ncd" and i==1 else step["feedback"]["ncd_real"],"fixture",
                execution_id=f"fixture-{i}-{repeat}",intent="other" if mode=="wrong_objective" else objective,
                steps_json=json.dumps({"executed_step":{"acao":"CLICK" if mode=="wrong_step" else "WAIT"}}),
                trajectory_id="fixture-traj",step_index=i,step_count=3 if mode=="wrong_count" else 2)
    assert pdag.flush_pending_writes(5.)
    if mode=="not_observed":
        with closing(sqlite3.connect(pdag.db_path)) as conn, conn:
            conn.execute("UPDATE transitions SET source='synthetic' WHERE trajectory_id='fixture-traj'")
    committed=pdag.validate_semantic_skill(key,steps,trajectory_id="fixture-traj",
                                 objective="other" if mode=="other_route" else objective)
    assert (committed is True)==(mode=="complete")
    with closing(sqlite3.connect(pdag.db_path)) as conn:
        assert conn.execute("SELECT status_habilidade FROM concepts WHERE id='teste'").fetchone()[0]==(2 if mode=="complete" else 1)


def test_both_trajectory_paths_pass_identity_to_existing_skill_validator():
    import ast
    from pathlib import Path
    tree=ast.parse(Path(__file__).with_name("causal_trajectory.py").read_text(encoding="utf-8-sig"))
    method=next(n for n in ast.walk(tree) if isinstance(n,ast.AsyncFunctionDef)
                and n.name=="executar_trajetoria_completa")
    calls=[n for n in ast.walk(method) if isinstance(n,ast.Call) and n.args
           and ast.unparse(n.args[0])=="self.pdag.validate_semantic_skill"]
    assert len(calls)==2
    for call in calls:
        assert {kw.arg:ast.unparse(kw.value) for kw in call.keywords}=={
            "trajectory_id":"semantic_route_id","objective":"objetivo"}


@pytest.mark.parametrize("mode",["observed","absent","compound","suffix","wrong_app","extra_step","no_budget","expired","revoked","native_error","bool_hwnd"])
def test_final_trajectory_observation_uses_existing_resolver_and_not_step_receipts(monkeypatch,mode):
    import ast
    import asyncio
    from pathlib import Path
    from types import SimpleNamespace
    from unittest.mock import Mock
    from contextvars import ContextVar
    import adaptive_resource_controller
    from htn_planner import parse_objectives, literal_open_target
    tree=ast.parse(Path(__file__).with_name("causal_trajectory.py").read_text(encoding="utf-8-sig"))
    fn=next(n for n in ast.walk(tree) if isinstance(n,ast.AsyncFunctionDef) and n.name=="_final_goal_observation")
    env={"asyncio":asyncio,"require_action_allowed":Mock(),"literal_open_target":literal_open_target}
    exec(compile(ast.Module(body=[fn],type_ignores=[]),"final_observation","exec"),env)
    budget=SimpleNamespace(check_active=Mock())
    if mode=="expired":
        budget.check_active.side_effect=RuntimeError("expired")
    if mode=="revoked":
        env["require_action_allowed"].side_effect=PermissionError("revoked")
    current=ContextVar("fixture_budget",default=None if mode=="no_budget" else budget)
    monkeypatch.setattr(adaptive_resource_controller,"current_task_budget",current)
    reader=Mock(return_value=None if mode=="absent" else True if mode=="bool_hwnd" else 42)
    if mode=="native_error":reader.side_effect=OSError("unavailable")
    host=SimpleNamespace(resolver=SimpleNamespace(foreground_app_hwnd=reader))
    objective={"compound":"abra notepad e escreva oi","suffix":"abra notepad e salve o arquivo"}.get(mode,"abra notepad")
    goals=parse_objectives(objective)
    steps=[{"p":"OPEN_APP","app":"calc" if mode=="wrong_app" else "notepad","feedback":{"lambda_obs":1}}]
    if mode=="extra_step":steps.append({"p":"TYPE","text":"oi","feedback":{"lambda_obs":1}})
    coro=env[fn.name](host,goals,steps,objective=objective)
    if mode in ("expired","revoked"):
        with pytest.raises((RuntimeError,PermissionError)):asyncio.run(coro)
        reader.assert_not_called()
        return
    r=asyncio.run(coro)
    assert r["final_app_observed"]==(mode=="observed")
    assert r["goal_state"]==("APP_TARGET_OBSERVED" if mode=="observed" else "GOAL_NOT_VERIFIED")
    if mode in ("compound","suffix","wrong_app","extra_step","no_budget"):reader.assert_not_called()
    else:
        reader.assert_called_once_with("notepad")
        assert budget.check_active.call_count==2
        assert env["require_action_allowed"].call_count==2


def test_trajectory_returns_distinct_final_observation_on_both_success_paths():
    import ast
    from pathlib import Path
    tree=ast.parse(Path(__file__).with_name("causal_trajectory.py").read_text(encoding="utf-8-sig"))
    fn=next(n for n in ast.walk(tree) if isinstance(n,ast.AsyncFunctionDef) and n.name=="executar_trajetoria_completa")
    successes=[n.value for n in ast.walk(fn) if isinstance(n,ast.Return) and isinstance(n.value,ast.Dict)
        and any(isinstance(key,ast.Constant) and key.value=="status" and isinstance(value,ast.Constant)
                and value.value=="CONCLUIDO" for key,value in zip(n.value.keys,n.value.values))]
    assert len(successes)==2
    for d in successes:
        assert any(key is None and ast.unparse(value)=="goal_observation" for key,value in zip(d.keys,d.values))
        assert any(isinstance(key,ast.Constant) and key.value=="steps_observed" and isinstance(value,ast.Constant)
                   and value.value is True for key,value in zip(d.keys,d.values))
    assert sum(isinstance(n,ast.Call) and ast.unparse(n.func)=="self._final_goal_observation" for n in ast.walk(fn))==2


@pytest.mark.parametrize("receipt,can_continue",[
    ({"status":"CONCLUIDO"},False),
    ({"status":"CONCLUIDO","goal_state":"APP_TARGET_OBSERVED","final_app_observed":True,"steps_observed":True},True),
    ({"status":"CONCLUIDO","goal_state":"APP_TARGET_OBSERVED","final_app_observed":True},False),
    ({"status":"FALHA_REALIDADE","goal_state":"APP_TARGET_OBSERVED","final_app_observed":True},False),
    ({"status":"CONCLUIDO","goal_state":"GOAL_NOT_VERIFIED","final_app_observed":False},False),
    (None,False)])
def test_compound_visual_continuation_requires_final_app_observation(receipt,can_continue):
    import ast
    from pathlib import Path
    tree=ast.parse(Path(__file__).with_name("BRAINNET.py").read_text(encoding="utf-8-sig"))
    guard=next(n for n in ast.walk(tree) if isinstance(n,ast.If)
        and "res_abrir" in ast.unparse(n.test) and "APP_TARGET_OBSERVED" in ast.unparse(n.test))
    assert bool(eval(compile(ast.Expression(guard.test),"visual_continuation","eval"),
                     {"res_abrir":receipt})) is (not can_continue)


@pytest.mark.parametrize("mode",["observed","unknown","compound","suffix","wrong_key","bad_step","false_flag"])
def test_route_reinforcement_requires_bounded_final_evidence(mode):
    import ast
    from pathlib import Path
    from htn_planner import parse_objectives, literal_open_target
    from pdag_engine import trajectory_storage_key
    tree=ast.parse(Path(__file__).with_name("causal_trajectory.py").read_text(encoding="utf-8-sig"))
    fn=next(n for n in ast.walk(tree) if isinstance(n,ast.FunctionDef)
            and n.name=="_route_reinforcement_eligible")
    fn.decorator_list=[]
    env={"parse_objectives":parse_objectives,"trajectory_storage_key":trajectory_storage_key,
         "literal_open_target":literal_open_target}
    exec(compile(ast.Module(body=[fn],type_ignores=[]),"route_learning","exec"),env)
    objective={"compound":"abra notepad e escreva oi",
               "suffix":"abra notepad e salve o arquivo"}.get(mode,"abra notepad")
    key=trajectory_storage_key(objective) if mode!="wrong_key" else "trajectory:other"
    observation={"goal_state":"GOAL_NOT_VERIFIED" if mode=="unknown" else "APP_TARGET_OBSERVED",
                 "final_app_observed":mode not in ("unknown","false_flag")}
    steps=[{"p":"OPEN_APP","app":"notepad","feedback":{"lambda_obs":0 if mode=="bad_step" else 1}}]
    assert env[fn.name](objective,key,steps,observation)==(mode=="observed")


def test_both_trajectory_paths_gate_positive_learning_and_use_failure_receipt():
    import ast
    from pathlib import Path
    tree=ast.parse(Path(__file__).with_name("causal_trajectory.py").read_text(encoding="utf-8-sig"))
    fn=next(n for n in ast.walk(tree) if isinstance(n,ast.AsyncFunctionDef)
            and n.name=="executar_trajetoria_completa")
    parents={child:parent for parent in ast.walk(fn) for child in ast.iter_child_nodes(parent)}
    positive,negative,other=0,0,0
    for call in ast.walk(fn):
        if not isinstance(call,ast.Call):
            continue
        name=ast.unparse(call.func)
        if name=="self.pdag.record_execution":
            reward=next(kw.value.value for kw in call.keywords if kw.arg=="reinforcement")
            if reward==0:
                negative+=1
                continue
            positive+=1
        elif name in ("self.syntactic_pdag.store_route","self.vsa.register_cleanup") or (
                name=="asyncio.to_thread" and call.args
                and ast.unparse(call.args[0])=="self.pdag.validate_semantic_skill"):
            other+=1
        else:
            continue
        node=call
        guarded=False
        while node in parents:
            node=parents[node]
            if isinstance(node,ast.If) and any(isinstance(x,ast.Name) and x.id=="learn"
                    for x in ast.walk(node.test)):
                guarded=True
        assert guarded
    assert (positive,negative,other)==(2,0,4)
    assert sum(isinstance(n,ast.Call) and ast.unparse(n.func)=="self._report_route_failure"
               for n in ast.walk(fn))==2
    assert not any(isinstance(n,ast.Call) and ast.unparse(n.func)=="self._executar_primitiva"
                   for n in ast.walk(fn))
    assert sum(isinstance(n,ast.Call) and ast.unparse(n.func)=="self._route_reinforcement_eligible"
               for n in ast.walk(fn))==2


@pytest.mark.parametrize("receipt,observed,expected",[
    ({"learning_state":"ROUTE_REINFORCEMENT_REQUESTED","steps_observed":True},True,"ROUTE_REINFORCEMENT_REQUESTED"),
    ({"learning_state":"ROUTE_REINFORCEMENT_REQUESTED","steps_observed":True},False,"STEP_EVIDENCE_ONLY"),
    ({"steps_observed":True},True,"STEP_EVIDENCE_ONLY"),
    ({"learning_state":"OTHER"},False,"LEARNING_UNCONFIRMED")])
def test_ui_reports_learning_request_without_claiming_persistence(receipt,observed,expected):
    import ast
    from pathlib import Path
    tree=ast.parse(Path(__file__).with_name("BRAINNET.py").read_text(encoding="utf-8-sig"))
    branch=next(n for n in ast.walk(tree) if isinstance(n,ast.If)
        and "res_traj" in ast.unparse(n.test) and "SUCESSO_MIELINIZADO" in ast.unparse(n.test))
    start=next(i for i,n in enumerate(branch.body) if isinstance(n,ast.Assign)
        and any(isinstance(x,ast.Name) and x.id=="learning_state" for x in n.targets))
    env={"res_traj":receipt,"app_observed":observed}
    exec(compile(ast.Module(body=branch.body[start:start+3],type_ignores=[]),"learning_ui","exec"),env)
    assert env["learning_state"]==expected
    assert env["learning_text"]


def test_semantic_skill_receipt_without_linked_concept_is_not_confirmed(pdag):
    from pdag_engine import trajectory_storage_key
    assert pdag.validate_semantic_skill(trajectory_storage_key("rota teste"),
        [{"acao":"WAIT","feedback":{"lambda_obs":1,"ncd_real":.5}}],
        trajectory_id="fixture",objective="rota teste") is not True


def test_semantic_skill_receipt_reaches_both_trajectory_success_paths():
    import ast
    from pathlib import Path
    tree=ast.parse(Path(__file__).with_name("causal_trajectory.py").read_text(encoding="utf-8-sig"))
    fn=next(n for n in ast.walk(tree) if isinstance(n,ast.AsyncFunctionDef)
            and n.name=="executar_trajetoria_completa")
    fields=[value for n in ast.walk(fn) if isinstance(n,ast.Return) and isinstance(n.value,ast.Dict)
        for key,value in zip(n.value.keys,n.value.values) if isinstance(key,ast.Constant)
        and key.value=="semantic_skill_evidence_committed"]
    assert len(fields)==2
    assert all(ast.unparse(x)=="semantic_skill_committed is True" for x in fields)
    calls=[n for n in ast.walk(fn) if isinstance(n,ast.Assign)
        and isinstance(n.value,ast.Await) and "validate_semantic_skill" in ast.unparse(n.value)]
    assert len(calls)==2
    assert all(ast.unparse(n.targets[0])=="semantic_skill_committed" for n in calls)


@pytest.mark.parametrize("value,state,expected",[
    (True,"ROUTE_REINFORCEMENT_REQUESTED",True),
    (None,"ROUTE_REINFORCEMENT_REQUESTED",False),
    (1,"ROUTE_REINFORCEMENT_REQUESTED",False),
    (True,"STEP_EVIDENCE_ONLY",False)])
def test_ui_reports_only_confirmed_linked_skill_receipt(value,state,expected):
    import ast
    from pathlib import Path
    tree=ast.parse(Path(__file__).with_name("BRAINNET.py").read_text(encoding="utf-8-sig"))
    branch=next(n for n in ast.walk(tree) if isinstance(n,ast.If)
        and "res_traj" in ast.unparse(n.test) and "SUCESSO_MIELINIZADO" in ast.unparse(n.test))
    start=next(i for i,n in enumerate(branch.body) if isinstance(n,ast.Assign)
        and any(isinstance(x,ast.Name) and x.id=="semantic_skill_committed" for x in n.targets))
    env={"res_traj":{"semantic_skill_evidence_committed":value},
         "learning_state":state,"learning_text":"Reforço solicitado."}
    exec(compile(ast.Module(body=branch.body[start:start+2],type_ignores=[]),"skill_ui","exec"),env)
    assert env["semantic_skill_committed"] is expected
    assert ("Evidência da habilidade" in env["learning_text"]) is expected


def _permanent_row(engine, key):
    import sqlite3
    assert engine.flush_pending_writes(5.)
    with closing(sqlite3.connect(engine.db_path)) as conn:
        return conn.execute("SELECT is_permanent,is_myelinated,teacher_verified FROM pdag_nodes WHERE context_key=?",
                            (key,)).fetchone()


@pytest.mark.parametrize("mode",["taught","confirmed"])
def test_retention_tag_survives_updates_and_reload(pdag,mode):
    import numpy as np
    key="trajectory:rota teste"
    pipeline={"passos":[{"acao":"CLICK"}]}
    if mode=="taught":
        assert pdag.record_human_demonstration(key,"rota teste",pipeline)
    else:
        assert pdag.record_user_confirmed_route(key,"rota teste",pipeline,
                   np.ones(pdag.dim,dtype=np.complex64),None)
    idx=pdag.id_to_index[key]
    assert bool(pdag.is_permanent[idx])
    assert _permanent_row(pdag,key)[0]==1
    pdag.record_execution(key,"rota teste",pipeline,0.)
    assert _permanent_row(pdag,key)==(1,0,0)
    # Retention is not factual verification; failed competence must not replay.
    assert pdag.find_objective_path("rota teste",teacher_only=True) is None
    pdag.last_active[idx]=time.time()-100*86400
    pdag.weights[idx]=.01
    assert pdag.apply_ebbinghaus_decay(90)==0
    assert _permanent_row(pdag,key)==(1,0,0)
    pdag.close()
    reloaded=MyelinatedPDAGEngine(pdag.db_path,max_nodes=100,dim=pdag.dim)
    try:
        idx=reloaded.id_to_index[key]
        assert bool(reloaded.is_permanent[idx])
        assert not reloaded.teacher_verified[idx] and not reloaded.is_myelinated[idx]
        reloaded.last_active[idx]=time.time()-100*86400
        reloaded.weights[idx]=.01
        assert reloaded.apply_ebbinghaus_decay(90)==0
        assert _permanent_row(reloaded,key)==(1,0,0)
    finally:
        reloaded.close()


def test_retention_tag_does_not_leak_to_new_slot(tmp_path):
    engine=MyelinatedPDAGEngine(str(tmp_path/"slots.db"),max_nodes=1,dim=16)
    try:
        old="trajectory:ensinada"
        engine.record_human_demonstration(old,"ensinada",{"passos":[{"acao":"CLICK"}]})
        assert bool(engine.is_permanent[0])
        engine.record_execution("new","new",{"passos":[]},.85)
        assert not engine.is_permanent[0]
        assert _permanent_row(engine,old)[0]==1
        assert _permanent_row(engine,"new")[0]==0
    finally:
        engine.close()


def test_revert_restores_retention_tag_from_archived_route(pdag):
    key="trajectory:rota teste"
    pipeline={"passos":[{"acao":"CLICK"}]}
    pdag.record_execution(key,"rota teste",pipeline,.85)
    assert _permanent_row(pdag,key)[0]==0
    pdag.record_human_demonstration(key,"rota teste",pipeline)
    assert _permanent_row(pdag,key)[0]==1
    pdag.revert_route(key)
    assert not pdag.is_permanent[pdag.id_to_index[key]]
    assert _permanent_row(pdag,key)[0]==0


def test_explicit_penalty_does_not_remove_retention_tag(pdag):
    key="trajectory:rota teste"
    pdag.record_human_demonstration(key,"rota teste",{"passos":[{"acao":"CLICK"}]})
    pdag.apply_user_report_penalty("rota teste","fixture")
    assert _permanent_row(pdag,key)==(1,0,0)
    assert bool(pdag.is_permanent[pdag.id_to_index[key]])


def test_report_archives_exact_route_and_survives_reload(pdag):
    import json
    import sqlite3
    key="trajectory:rota teste"
    _record_verified_fixture(pdag,key,"rota teste")
    with closing(sqlite3.connect(pdag.db_path)) as con:
        original,version=con.execute("SELECT pipeline_spec,version FROM pdag_nodes WHERE context_key=?",(key,)).fetchone()
    result=pdag.apply_user_report_penalty(" ROTA TESTE ","fixture")
    assert result["status"]=="PENALTY_APPLIED"
    with closing(sqlite3.connect(pdag.db_path)) as con:
        archived=con.execute("SELECT snapshot_json FROM habits_history WHERE context_key=? AND version=?",(key,version)).fetchone()
        assert json.loads(archived[0])["pipeline_spec"]==original
        assert con.execute("SELECT version FROM pdag_nodes WHERE context_key=?",(key,)).fetchone()==(version+1,)
        assert con.execute("SELECT context_key,lambda_obs FROM causal_blackbox WHERE snapshot_id=?",(result["snapshot_id"],)).fetchone()==(key,0)
    assert pdag.find_objective_path("rota teste") is None
    pdag.close()
    other=MyelinatedPDAGEngine(pdag.db_path,max_nodes=100,dim=pdag.dim)
    try:
        assert other.find_objective_path("rota teste") is None
        assert other.route_versions(key)[-1]["version"]==version+1
    finally:other.close()


def test_report_does_not_punish_ambiguous_legacy_prefix(pdag):
    from pdag_engine import trajectory_storage_key
    prefix="x"*40
    legacy="trajectory:"+prefix
    _record_verified_fixture(pdag,legacy,prefix+" histórico")
    assert pdag.apply_user_report_penalty(prefix+" outro")["status"]=="NOT_FOUND"
    assert _permanent_row(pdag,legacy)[1:]==(1,1)
    objective=prefix+" Novo"
    key=trajectory_storage_key(objective)
    _record_verified_fixture(pdag,key,objective)
    assert pdag.apply_user_report_penalty(prefix+" novo")["status"]=="NOT_FOUND"
    assert pdag.apply_user_report_penalty(objective)["status"]=="PENALTY_APPLIED"
    assert _permanent_row(pdag,key)[1:]==(0,0)
    assert _permanent_row(pdag,legacy)[1:]==(1,1)


def test_report_does_not_reactivate_deactivated_route(pdag):
    key="trajectory:rota teste"
    _record_verified_fixture(pdag,key,"rota teste")
    pdag.deactivate_route(key)
    before=pdag.route_versions(key)
    assert pdag.apply_user_report_penalty("rota teste")["status"]=="NOT_FOUND"
    assert pdag.route_versions(key)==before and not pdag.is_active[pdag.id_to_index[key]]


def test_report_archive_failure_rolls_back_without_false_success(pdag,monkeypatch):
    import sqlite3
    key="trajectory:rota teste"
    _record_verified_fixture(pdag,key,"rota teste")
    before=pdag.route_versions(key)
    original=pdag._archive_route
    def fail(conn,key):
        original(conn,key)
        raise sqlite3.OperationalError("fixture")
    monkeypatch.setattr(pdag,"_archive_route",fail)
    assert pdag.apply_user_report_penalty("rota teste")["status"]=="UNAVAILABLE"
    assert pdag.route_versions(key)==before
    assert pdag.find_objective_path("rota teste",teacher_only=True) is not None


def _blackbox_report_fixture(pdag, action, observation, *, marker_failure=False):
    # Execute the exact checked-in consumer without importing desktop or LLM.
    import ast
    import logging
    from collections import deque
    from pathlib import Path
    from types import SimpleNamespace
    from unittest.mock import Mock
    from typing import Dict, Any
    tree=ast.parse(Path(__file__).with_name("error_blackbox.py").read_text(encoding="utf-8-sig"))
    fn=next(n for n in ast.walk(tree) if isinstance(n,ast.FunctionDef)
            and n.name=="registrar_falha_e_punir")
    env=dict(Dict=Dict,Any=Any,time=time,logger=logging.getLogger("blackbox-fixture"))
    exec(compile(ast.Module(body=[fn],type_ignores=[]),"blackbox_consumer","exec"),env)
    vsa=Mock()
    if marker_failure:vsa.register_cleanup.side_effect=RuntimeError("fixture")
    host=SimpleNamespace(pdag=pdag,vsa=vsa,buffer_circular=deque(maxlen=50))
    report=env[fn.name](host,"rota teste",action,{"conclusao":True},observation,"fixture")
    assert host.buffer_circular[-1] is report
    return report,vsa


@pytest.mark.parametrize("observation",[
    {}, {"lambda_obs":False,"ncd_real":.1},
    {"lambda_obs":0,"ncd_real":True},
    {"lambda_obs":0,"ncd_real":float("nan")},
    {"lambda_obs":0,"ncd_real":1.5},
])
def test_blackbox_unconfirmed_failure_does_not_penalize_or_assimilate(pdag,observation):
    key="trajectory:rota teste"
    _record_verified_fixture(pdag,key,"rota teste")
    before=pdag.route_versions(key)
    report,vsa=_blackbox_report_fixture(pdag,{"tipo":"TRAJECTORY_FAILED"},observation)
    assert report["penalty_state"]=="INSUFFICIENT_EVIDENCE" and report["penalty_deferred"]
    assert not report["somatic_marker_registered"]
    assert pdag.route_versions(key)==before
    assert pdag.find_objective_path("rota teste",teacher_only=True)
    vsa.generate_vector.assert_not_called()


@pytest.mark.parametrize("manual",[False,True])
def test_blackbox_receives_durable_exact_penalty_before_marker(pdag,manual):
    key="trajectory:rota teste"
    _record_verified_fixture(pdag,key,"rota teste")
    report,vsa=_blackbox_report_fixture(pdag,
        {"tipo":"USER_REPORT" if manual else "TRAJECTORY_FAILED"},
        {} if manual else {"lambda_obs":0,"ncd_real":.1})
    assert report["penalty_state"]=="PENALTY_APPLIED"
    assert report["penalty_source"]==("HUMAN_REPORT" if manual else "OBSERVED_STEP_FAILURE")
    assert report["penalty_snapshot_id"] and report["somatic_marker_registered"]
    assert pdag.find_objective_path("rota teste") is None
    vsa.register_cleanup.assert_called_once()


@pytest.mark.parametrize("receipt",[{"status":"UNAVAILABLE"},{"status":"NOT_FOUND"},None])
def test_blackbox_missing_penalty_receipt_never_adds_marker(receipt):
    from unittest.mock import Mock
    provider=Mock()
    provider.apply_user_report_penalty.return_value=receipt
    report,vsa=_blackbox_report_fixture(provider,{"tipo":"USER_REPORT"},{})
    assert report["penalty_state"]==(receipt or {}).get("status","UNAVAILABLE")
    assert not report["somatic_marker_registered"]
    vsa.generate_vector.assert_not_called()


def test_blackbox_marker_failure_does_not_hide_committed_penalty(pdag):
    _record_verified_fixture(pdag,"trajectory:rota teste","rota teste")
    report,vsa=_blackbox_report_fixture(pdag,{"tipo":"USER_REPORT"},{},marker_failure=True)
    assert report["penalty_state"]=="PENALTY_APPLIED"
    assert not report["somatic_marker_registered"]
    assert pdag.find_objective_path("rota teste") is None


@pytest.mark.parametrize("timing",["before","equal","mixed","after","legacy"])
def test_penalized_semantic_skill_requires_new_complete_trajectory(pdag,timing):
    import json
    import sqlite3
    objective="rota teste"
    key="trajectory:"+objective
    _record_verified_fixture(pdag,key,objective)
    with closing(sqlite3.connect(pdag.db_path)) as conn, conn:
        conn.execute("INSERT INTO concepts (id,definicao,status_habilidade) VALUES ('retention','fixture',2)")
        conn.execute("INSERT INTO concept_skill_routes VALUES ('retention',?)",(key,))
    steps=[{"acao":"WAIT","feedback":{"lambda_obs":1,"ncd_real":.3}},
           {"acao":"WAIT","feedback":{"lambda_obs":1,"ncd_real":.4}}]
    for i,step in enumerate(steps):
        pdag.record_transition("before","action","after",1,step["feedback"]["ncd_real"],"fixture",
            execution_id=f"recovery-{i}",intent=objective,
            steps_json=json.dumps({"executed_step":{"acao":"WAIT"}}),
            trajectory_id="recovery-traj",step_index=i,step_count=2)
    assert pdag.flush_pending_writes(5.)
    receipt=pdag.apply_user_report_penalty(objective,"fixture")
    assert receipt["status"]=="PENALTY_APPLIED"
    with closing(sqlite3.connect(pdag.db_path)) as conn, conn:
        penalty=conn.execute("SELECT timestamp FROM causal_blackbox WHERE snapshot_id=?",
                             (receipt["snapshot_id"],)).fetchone()[0]
        # Explicit fixture timestamps: do not depend on wall-clock sleeps.
        offsets={"before":(-2,-1),"equal":(0,1),"mixed":(-1,1),
                 "after":(1,2),"legacy":(1,2)}[timing]
        for i,offset in enumerate(offsets):
            conn.execute("UPDATE transitions SET timestamp=? WHERE trajectory_id=? AND step_index=?",
                         (penalty+offset,"recovery-traj",i))
        assert conn.execute("SELECT status_habilidade FROM concepts WHERE id='retention'").fetchone()==(1,)
        history_before=conn.execute("SELECT * FROM transitions WHERE trajectory_id='recovery-traj' ORDER BY id").fetchall()
    kwargs={} if timing=="legacy" else dict(trajectory_id="recovery-traj",objective=objective)
    committed=pdag.validate_semantic_skill(key,steps,**kwargs)
    assert (committed is True)==(timing=="after")
    with closing(sqlite3.connect(pdag.db_path)) as conn:
        assert conn.execute("SELECT status_habilidade FROM concepts WHERE id='retention'").fetchone()==(2 if timing=="after" else 1,)
        assert conn.execute("SELECT * FROM transitions WHERE trajectory_id='recovery-traj' ORDER BY id").fetchall()==history_before
    # Semantic evidence does not restore an invalidated executable route.
    assert pdag.find_objective_path(objective,teacher_only=True) is None



@pytest.mark.parametrize("mode",["measured","exception","not_measured","bad_ncd","wrong_key","cancelled","no_blackbox"])
def test_trajectory_negative_evidence_flows_to_existing_blackbox(pdag,mode):
    import ast
    import asyncio
    import logging
    import numpy as np
    from pathlib import Path
    from threading import Event
    from types import SimpleNamespace
    from unittest.mock import Mock
    from adaptive_resource_controller import current_task_budget,SharedTaskBudget,ExecutionLimits
    from pdag_engine import trajectory_storage_key
    objective="rota teste"
    key=trajectory_storage_key(objective)
    _record_verified_fixture(pdag,key,objective)
    tree=ast.parse(Path(__file__).with_name("causal_trajectory.py").read_text(encoding="utf-8-sig"))
    fn=next(n for n in ast.walk(tree) if isinstance(n,ast.AsyncFunctionDef)
            and n.name=="_report_route_failure")
    env=dict(np=np,asyncio=asyncio,trajectory_storage_key=trajectory_storage_key,
             logger=logging.getLogger("failure_fixture"),require_action_allowed=Mock())
    exec(compile(ast.Module(body=[fn],type_ignores=[]),"trajectory_failure","exec"),env)
    def report(**kw):
        result,_=_blackbox_report_fixture(pdag,kw["acao_executada"],kw["estado_observado"])
        return result
    reporter=Mock(side_effect=report)
    engine=SimpleNamespace(blackbox=None if mode=="no_blackbox" else
                           SimpleNamespace(registrar_falha_e_punir=reporter))
    feedback={"status":"FAILED_FACTUAL","lambda_obs":0,"ncd_real":.1,
              "verification_ms":2.,"execution_id":"fixture"}
    if mode=="exception":feedback=None
    elif mode=="not_measured":feedback.pop("verification_ms")
    elif mode=="bad_ncd":feedback["ncd_real"]=float("nan")
    cancel=Event()
    if mode=="cancelled":cancel.set()
    budget=SharedTaskBudget("failure-fixture","BALANCED",time.monotonic()+60,cancel,
                            ExecutionLimits(1,0,0,0))
    before=pdag.route_versions(key)
    token=current_task_budget.set(budget)
    try:
        state=asyncio.run(env[fn.name](engine,objective,
                    "trajectory:other" if mode=="wrong_key" else key,feedback))
    finally:current_task_budget.reset(token)
    if mode=="measured":
        assert state=="PENALTY_APPLIED"
        reporter.assert_called_once()
        assert pdag.find_objective_path(objective,teacher_only=True) is None
        assert pdag.route_versions(key)!=before
    else:
        assert state==("UNAVAILABLE" if mode in ("cancelled","no_blackbox") else "INSUFFICIENT_EVIDENCE")
        reporter.assert_not_called()
        assert pdag.route_versions(key)==before


def test_unconfirmed_click_returns_recovery_required_without_second_dispatch():
    import ast
    import asyncio
    from pathlib import Path
    from types import SimpleNamespace
    from unittest.mock import AsyncMock
    tree=ast.parse(Path(__file__).with_name("causal_trajectory.py").read_text(encoding="utf-8-sig"))
    fn=next(n for n in ast.walk(tree) if isinstance(n,ast.AsyncFunctionDef)
            and n.name=="executar_trajetoria_completa")
    loop=next(n for n in fn.body if isinstance(n,ast.For) and ast.unparse(n.target)=="(idx, p)")
    failure=next(n for n in loop.body if isinstance(n,ast.If)
                 and ast.unparse(n.test)=="resultado['lambda_obs'] != 1")
    wrapper=ast.parse("async def branch(self,resultado,p,objetivo,chave_pdag,is_background,monologo,idx,passos,t0):\n    pass")
    wrapper.body[0].body=[failure]
    env=dict(time=time)
    exec(compile(ast.fix_missing_locations(wrapper),"failed_step_branch","exec"),env)
    host=SimpleNamespace(_report_route_failure=AsyncMock(return_value="INSUFFICIENT_EVIDENCE"),
                         _executar_primitiva=AsyncMock())
    step={"acao":"CLICK","target":"fixture","feedback":{"lambda_obs":0,"ncd_real":None}}
    feedback={"lambda_obs":0,"failure_reason":"ACTION_EXCEPTION: fixture"}
    r=asyncio.run(env["branch"](host,feedback,step,"rota teste","trajectory:rota teste",
                                False,[],0,[step],time.perf_counter_ns()))
    assert r["status"]=="FALHA_REALIDADE" and not r["sucesso_real"]
    assert r["detalhes"]["recovery_state"]=="NEW_OBSERVATION_REQUIRED"
    assert r["detalhes"]["penalty_state"]=="INSUFFICIENT_EVIDENCE"
    host._report_route_failure.assert_awaited_once()
    host._executar_primitiva.assert_not_called()


def test_history_operations_resolve_long_case_variants_without_legacy_alias(pdag):
    import sqlite3
    from pdag_engine import trajectory_storage_key
    prefix="x"*40
    legacy="trajectory:"+prefix
    a,b=prefix+" A",prefix+" a"
    ka,kb=trajectory_storage_key(a),trajectory_storage_key(b)
    for key,objective in ((legacy,prefix+" historico"),(ka,a),(kb,b)):
        _record_verified_fixture(pdag,key,objective)
    assert pdag.route_versions(a)==pdag.route_versions(ka)
    assert pdag.route_versions(b)==pdag.route_versions(kb)
    with pytest.raises(ValueError):
        pdag.route_versions(prefix+" historico")
    with pytest.raises(ValueError):
        pdag.deactivate_route(prefix+" ausente")
    assert pdag.deactivate_route(a)==ka
    with closing(sqlite3.connect(pdag.db_path)) as conn:
        rows=dict(conn.execute("SELECT context_key,is_active FROM pdag_nodes"))
    assert rows=={legacy:1,ka:0,kb:1}
    assert pdag.route_versions(ka)[-1]["is_active"] is False
    assert pdag.route_versions(kb)[-1]["is_active"] is True
    assert pdag.find_objective_path(a) is None
    assert pdag.find_objective_path(b) is None


def test_history_rejects_mismatched_short_objective_without_explicit_key(pdag):
    key="trajectory:rota teste"
    _record_verified_fixture(pdag,key,"outro objetivo")
    with pytest.raises(ValueError):
        pdag.deactivate_route("rota teste")
    assert pdag.route_versions(key)[-1]["is_active"] is True


def test_explicit_long_key_can_access_and_restore_archived_version(pdag):
    from pdag_engine import trajectory_storage_key
    objective="x"*40+" Historico"
    key=trajectory_storage_key(objective)
    _record_verified_fixture(pdag,key,objective)
    assert pdag.apply_user_report_penalty(objective)["status"]=="PENALTY_APPLIED"
    before=pdag.route_versions(key)
    assert pdag.revert_route(key)==before[-1]["version"]+1
    assert len(pdag.route_versions(objective))==len(before)+1
    assert pdag.find_objective_path(objective) is None


def test_deactivation_downgrades_linked_concept_without_deleting_history(pdag):
    import sqlite3
    key="trajectory:rota teste"
    _record_verified_fixture(pdag,key,"rota teste")
    with closing(sqlite3.connect(pdag.db_path)) as conn, conn:
        conn.execute("INSERT INTO concepts (id,definicao,status_habilidade) VALUES ('inactive','fixture',2)")
        conn.execute("INSERT INTO concept_skill_routes VALUES ('inactive',?)",(key,))
        original=conn.execute("SELECT pipeline_spec FROM pdag_nodes WHERE context_key=?",(key,)).fetchone()
    assert pdag.deactivate_route(key)==key
    with closing(sqlite3.connect(pdag.db_path)) as conn:
        assert conn.execute("SELECT status_habilidade FROM concepts WHERE id='inactive'").fetchone()==(1,)
        assert conn.execute("SELECT route_key FROM concept_skill_routes WHERE concept_id='inactive'").fetchone()==(key,)
        assert conn.execute("SELECT pipeline_spec FROM pdag_nodes WHERE context_key=?",(key,)).fetchone()==original
    assert pdag.find_objective_path("rota teste",teacher_only=True) is None


@pytest.mark.parametrize("legacy",[False,True])
def test_inactive_route_cannot_revalidate_linked_skill_from_transition(pdag,legacy):
    import json
    import sqlite3
    objective="rota teste"
    key="trajectory:"+objective
    _record_verified_fixture(pdag,key,objective)
    with closing(sqlite3.connect(pdag.db_path)) as conn, conn:
        conn.execute("INSERT INTO concepts (id,definicao,status_habilidade) VALUES ('inactive_validation','fixture',2)")
        conn.execute("INSERT INTO concept_skill_routes VALUES ('inactive_validation',?)",(key,))
    pdag.deactivate_route(key)
    step={"acao":"WAIT","feedback":{"lambda_obs":1,"ncd_real":.4}}
    pdag.record_transition("before","action","after",1,.4,"fixture",
        execution_id="inactive-step",intent=objective,
        steps_json=json.dumps({"executed_step":{"acao":"WAIT"}}),
        trajectory_id="inactive-traj",step_index=0,step_count=1)
    assert pdag.flush_pending_writes(5.)
    kwargs={} if legacy else {"trajectory_id":"inactive-traj","objective":objective}
    assert pdag.validate_semantic_skill(key,[step],**kwargs) is not True
    with closing(sqlite3.connect(pdag.db_path)) as conn:
        assert conn.execute("SELECT status_habilidade FROM concepts WHERE id='inactive_validation'").fetchone()==(1,)
        assert conn.execute("SELECT COUNT(*) FROM transitions WHERE trajectory_id='inactive-traj'").fetchone()==(1,)
    assert pdag.route_versions(key)[-1]["is_active"] is False


def test_verified_proposal_provenance_survives_reload_without_writes(pdag):
    import hashlib
    import sqlite3
    key="trajectory:rota teste"
    _record_verified_fixture(pdag,key,"rota teste")
    with closing(sqlite3.connect(pdag.db_path)) as con:
        version,spec=con.execute("SELECT version,pipeline_spec FROM pdag_nodes WHERE context_key=?",(key,)).fetchone()
        before=tuple(con.iterdump())
    ctx={"hwnd":7,"pid":8}
    first=pdag.propose_verified_procedure(key,ctx,expected_intent="rota teste")
    assert first["route_version"]==version
    assert first["route_spec_sha256"]==hashlib.sha256(spec.encode("utf-8")).hexdigest()
    assert first["source_kind"]=="exact_objective_read"
    assert not first["execution_authorized"]
    pdag.close()
    restored=MyelinatedPDAGEngine(pdag.db_path,max_nodes=100,dim=pdag.dim)
    try:
        assert restored.propose_verified_procedure(key,ctx,expected_intent="rota teste")==first
        with closing(sqlite3.connect(restored.db_path)) as con:
            assert tuple(con.iterdump())==before
    finally:restored.close()


def test_restoring_pre_failure_version_preserves_spec_but_not_validity(pdag):
    import sqlite3
    import json
    key="trajectory:rota teste"
    _record_verified_fixture(pdag,key,"rota teste")
    with closing(sqlite3.connect(pdag.db_path)) as con:
        original,version=con.execute("SELECT pipeline_spec,version FROM pdag_nodes WHERE context_key=?",(key,)).fetchone()
    assert pdag.apply_user_report_penalty("rota teste","fixture")["status"]=="PENALTY_APPLIED"
    # The restored content predates the recorded failure. No replay.
    assert pdag.revert_route(key)==version+2
    with closing(sqlite3.connect(pdag.db_path)) as con:
        assert con.execute("SELECT pipeline_spec,is_active,teacher_verified,is_myelinated FROM pdag_nodes WHERE context_key=?",(key,)).fetchone()==(original,0,0,0)
        archived=con.execute("SELECT snapshot_json FROM habits_history WHERE context_key=? AND version=?",(key,version)).fetchone()
        assert json.loads(archived[0])["pipeline_spec"]==original
    assert pdag.find_objective_path("rota teste") is None
    assert pdag.propose_verified_procedure(key,{"hwnd":7,"pid":8},expected_intent="rota teste") is None
    pdag.close()
    restored=MyelinatedPDAGEngine(pdag.db_path,max_nodes=100,dim=pdag.dim)
    try:
        assert restored.route_versions(key)[-1]["is_active"] is False
        assert restored.find_objective_path("rota teste",teacher_only=True) is None
    finally:restored.close()


@pytest.mark.parametrize("column,value",[
    ("is_myelinated",0),("teacher_verified",0),("is_active",0),
    ("pipeline_spec","not json"),("pipeline_spec","[]"),
    ("pipeline_spec",'{"passos":[null]}'),
])
def test_legacy_procedure_reader_rejects_persisted_inconsistency(pdag,column,value):
    import sqlite3
    key="trajectory:abrir_app_generico"
    _record_verified_fixture(pdag,key,"abrir_app_generico")
    idx=pdag.id_to_index[key]
    assert pdag.is_verified_demonstration("abrir_app_generico")
    with closing(sqlite3.connect(pdag.db_path)) as con,con:
        con.execute(f"UPDATE pdag_nodes SET {column}=? WHERE context_key=?",(value,key))
    assert pdag.is_myelinated[idx] and pdag.teacher_verified[idx]
    assert pdag.find_myelinated_path(key,exact_only=True) is None
    assert pdag.propose_verified_procedure(key,{"hwnd":7,"pid":8}) is None
    assert not pdag.is_verified_demonstration("abrir_app_generico")


def test_legacy_procedure_receipt_is_bound_to_durable_payload(pdag):
    import hashlib
    import sqlite3
    key="trajectory:abrir_app_generico"
    _record_verified_fixture(pdag,key,"abrir_app_generico")
    with closing(sqlite3.connect(pdag.db_path)) as con:
        row=con.execute("SELECT version,pipeline_spec FROM pdag_nodes WHERE context_key=?",(key,)).fetchone()
        before=tuple(con.iterdump())
    result=pdag.find_myelinated_path(key,exact_only=True)
    assert result["__meta__"]["route_version"]==row[0]
    assert result["__meta__"]["route_spec_sha256"]==hashlib.sha256(row[1].encode("utf-8")).hexdigest()
    assert result["__meta__"]["teacher_verified"] is True
    assert result["__meta__"]["execution_authorized"] is False
    assert result["__meta__"]["context_revalidation_required"] is True
    with closing(sqlite3.connect(pdag.db_path)) as con:
        assert tuple(con.iterdump())==before


def test_approximate_lookup_cannot_recover_newly_teacher_verified_row(pdag):
    import sqlite3
    import numpy as np
    from types import SimpleNamespace
    key="trajectory:rota aproximada"
    for _ in range(4):
        pdag.record_execution(key,"rota aproximada",{"passos":[{"acao":"WAIT"}]},.85)
    assert pdag.flush_pending_writes(5.)
    idx=pdag.id_to_index[key]
    vector=np.ones(pdag.dim,dtype=np.complex64)
    pdag.phase_matrix[idx]=vector
    engine=SimpleNamespace(text_to_hypervector=lambda _:vector)
    assert pdag.find_myelinated_path("other",engine)["__meta__"]["teacher_verified"] is False
    with closing(sqlite3.connect(pdag.db_path)) as con,con:
        con.execute("UPDATE pdag_nodes SET teacher_verified=1 WHERE context_key=?",(key,))
    assert not pdag.teacher_verified[idx]
    assert pdag.find_myelinated_path("other",engine) is None


@pytest.mark.parametrize("column,value",[("is_myelinated",2),("teacher_verified",2),("pipeline_spec",b'{"passos":[{"acao":"CLICK"}]}')])
def test_exact_objective_rejects_noncanonical_persisted_flags_or_spec(pdag,column,value):
    import sqlite3
    key="trajectory:rota teste"
    _record_verified_fixture(pdag,key,"rota teste")
    assert pdag.find_objective_path("rota teste",teacher_only=True) is not None
    with closing(sqlite3.connect(pdag.db_path)) as con,con:
        con.execute(f"UPDATE pdag_nodes SET {column}=? WHERE context_key=?",(value,key))
    assert pdag.find_objective_path("rota teste",teacher_only=True) is None
    assert pdag.propose_verified_procedure(key,{"hwnd":7,"pid":8},expected_intent="rota teste") is None


def _abstract_transfer_fixture(pdag):
    from hyperdimensional import FHRRHyperdimensionalEngine
    from role_binding import abstract_app_demonstration
    vsa=FHRRHyperdimensionalEngine(dim=pdag.dim)
    feedback={"lambda_obs":1,"ncd_real":.2,"observed_hwnd":7}
    steps=[{"acao":"HOTKEY","keys":["win"],"feedback":feedback},
           {"acao":"TYPE","text":"notepad","feedback":feedback},
           {"acao":"HOTKEY","keys":["enter"],"feedback":feedback}]
    key="trajectory:abrir_app_generico"
    pdag.record_demonstration(key,"abrir_app_generico",abstract_app_demonstration(steps,"notepad"),vsa)
    return key,vsa


@pytest.mark.parametrize("column,value",[
    ("teacher_verified",0),("teacher_verified",2),("is_myelinated",0),
    ("is_active",0),("pipeline_spec","bad json"),("pipeline_spec","[]"),
])
def test_abstract_transfer_refuses_durable_inconsistency(pdag,column,value):
    import sqlite3
    key,vsa=_abstract_transfer_fixture(pdag)
    assert pdag.find_abstract_opening("gridcraft",vsa) is not None
    with closing(sqlite3.connect(pdag.db_path)) as con,con:
        con.execute(f"UPDATE pdag_nodes SET {column}=? WHERE context_key=?",(value,key))
    assert pdag.teacher_verified[pdag.id_to_index[key]]
    assert pdag.find_abstract_opening("gridcraft",vsa) is None


def test_abstract_transfer_carries_source_provenance_without_authority(pdag):
    import sqlite3
    key,vsa=_abstract_transfer_fixture(pdag)
    historical=pdag.find_objective_path("abrir_app_generico",teacher_only=True)["__meta__"]
    with closing(sqlite3.connect(pdag.db_path)) as con:
        before=tuple(con.iterdump())
    result=pdag.find_abstract_opening("gridcraft",vsa)
    assert result["pipeline"]==[{"acao":"OPEN_APP","app":"gridcraft"}]
    assert result["source"]==key and not result["pending_validation"]
    assert result["route_version"]==historical["route_version"]
    assert result["route_spec_sha256"]==historical["route_spec_sha256"]
    assert not result["execution_authorized"] and result["context_revalidation_required"]
    with closing(sqlite3.connect(pdag.db_path)) as con:
        assert tuple(con.iterdump())==before
