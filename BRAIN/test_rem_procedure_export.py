"""Real P-DAG and skill loader, temporary files; no native motor."""
import ast
import json
import os
from pathlib import Path
from types import SimpleNamespace
from typing import List
from contextlib import closing
import sqlite3
import pytest
from test_pdag_engine import pdag, _record_verified_fixture

def export(pdag, directory):
    path=Path(__file__).with_name("rem_sleep_engine.py")
    tree=ast.parse(path.read_text(encoding="utf-8-sig"))
    cls=next(n for n in tree.body if isinstance(n,ast.ClassDef) and n.name=="REMSleepEngine")
    fn=next(n for n in cls.body if isinstance(n,ast.FunctionDef) and n.name=="crystallize_habits_to_skills")
    env=dict(Path=Path,List=List,json=json,os=os)
    exec(compile(ast.Module(body=[fn],type_ignores=[]),str(path),"exec"),env)
    return env[fn.name](SimpleNamespace(skills_dir=directory,_get_pdag=lambda:pdag))

def dump(pdag):
    with closing(sqlite3.connect(pdag.db_path)) as con:
        return tuple(con.iterdump())

def test_export_verified_procedure_and_reload_without_mutation(pdag,tmp_path):
    from skill_loader import DynamicSkillLoader
    import asyncio
    intent="rota teste"
    _record_verified_fixture(pdag,"trajectory:"+intent,intent)
    before=dump(pdag)
    assert export(pdag,tmp_path)==["rota_teste"]
    path=tmp_path/"auto_rota_teste.py"
    data=path.read_bytes()
    loader=DynamicSkillLoader(tmp_path)
    r=asyncio.run(loader.execute_skill("rota_teste"))
    assert r["status"]=="PROPOSAL_ONLY"
    assert not r["executed"] and not r["verified"] and not r["execution_authorized"]
    assert r["context_revalidation_required"]
    assert r["payload"]["passos"][0]["acao"]=="CLICK"
    r["payload"]["passos"].clear()
    assert asyncio.run(loader.execute_skill("rota_teste"))["payload"]["passos"]
    assert export(pdag,tmp_path)==[] and path.read_bytes()==data
    assert dump(pdag)==before

@pytest.mark.parametrize("mode",["mismatch","long","unverified","retracted"])
def test_ineligible_routes_never_export(pdag,tmp_path,mode):
    intent="x"*40+" final" if mode=="long" else "rota teste"
    key="trajectory:"+intent[:40]
    if mode=="unverified":
        pdag.record_human_demonstration(key,intent,{"passos":[{"acao":"CLICK"}]})
    else:
        _record_verified_fixture(pdag,key,"outro" if mode=="mismatch" else intent)
        if mode=="retracted":
            pdag.deactivate_route(key)
    assert pdag.flush_pending_writes(5.)
    before=dump(pdag)
    assert export(pdag,tmp_path)==[]
    assert list(tmp_path.iterdir())==[] and dump(pdag)==before

def test_preserve_manual_and_existing_collision(pdag,tmp_path):
    _record_verified_fixture(pdag,"trajectory:rota teste","rota teste")
    existing=tmp_path/"auto_rota_teste.py"
    existing.write_bytes(b"# existing skill\n")
    assert export(pdag,tmp_path)==[]
    assert existing.read_bytes()==b"# existing skill\n"

def test_capacity_never_deletes_existing_skills(pdag,tmp_path):
    _record_verified_fixture(pdag,"trajectory:rota teste","rota teste")
    for i in range(101):
        (tmp_path/f"manual_{i}.py").write_text("# preserved",encoding="utf-8")
    assert export(pdag,tmp_path)==[]
    assert len(list(tmp_path.glob("*.py")))==101
    assert all(p.read_text(encoding="utf-8")=="# preserved" for p in tmp_path.glob("*.py"))

def test_failed_publication_leaves_no_partial_skill(pdag,tmp_path,monkeypatch):
    _record_verified_fixture(pdag,"trajectory:rota teste","rota teste")
    def unavailable(*args):
        raise OSError("unsupported filesystem")
    monkeypatch.setattr(os,"link",unavailable)
    assert export(pdag,tmp_path)==[]
    assert list(tmp_path.iterdir())==[]

def test_multiline_intent_is_data_only(pdag,tmp_path):
    from skill_loader import DynamicSkillLoader
    import asyncio
    intent="rota\nlinha dois"
    _record_verified_fixture(pdag,"trajectory:"+intent.lower().strip(),intent)
    names=export(pdag,tmp_path)
    assert len(names)==1
    loader=DynamicSkillLoader(tmp_path)
    r=asyncio.run(loader.execute_skill(names[0]))
    assert r["intent"]==intent and r["executed"] is False


def _write_skill(path, name, value):
    path.write_text("from skill_loader import skill\n"
        f"@skill(name={name!r})\ndef invoke():\n    return {value!r}\n",
        encoding="utf-8")


def test_loader_removes_deleted_export_from_shared_registry(pdag,tmp_path):
    from skill_loader import DynamicSkillLoader
    import asyncio
    _record_verified_fixture(pdag,"trajectory:rota teste","rota teste")
    assert export(pdag,tmp_path)==["rota_teste"]
    loader=DynamicSkillLoader(tmp_path)
    shared=loader.registry
    (tmp_path/"auto_rota_teste.py").unlink()
    assert loader.sync_skills() is shared and "rota_teste" not in shared
    with pytest.raises(KeyError):
        asyncio.run(loader.execute_skill("rota_teste"))


def test_loader_collision_abstains_and_recovers(tmp_path):
    from skill_loader import DynamicSkillLoader
    import asyncio
    first,second=tmp_path/"a.py",tmp_path/"b.py"
    _write_skill(first,"same",1)
    loader=DynamicSkillLoader(tmp_path)
    shared=loader.registry
    assert asyncio.run(loader.execute_skill("same"))==1
    _write_skill(second,"SAME",2)
    loader.sync_skills()
    assert shared=={} and loader.registry is shared
    with pytest.raises(KeyError):
        asyncio.run(loader.execute_skill("same"))
    second.unlink()
    assert asyncio.run(loader.execute_skill("same"))==1


def test_loader_failed_replacement_never_reuses_old_callable(tmp_path):
    from skill_loader import DynamicSkillLoader
    import asyncio
    path=tmp_path/"a.py"
    _write_skill(path,"same",1)
    loader=DynamicSkillLoader(tmp_path)
    path.write_text("def broken(:",encoding="utf-8")
    with pytest.raises(KeyError):
        asyncio.run(loader.execute_skill("same"))
    assert loader.registry=={}
    _write_skill(path,"same",2)
    assert asyncio.run(loader.execute_skill("same"))==2


def test_loader_forced_reload_reads_current_same_size_source(tmp_path):
    from skill_loader import DynamicSkillLoader
    import asyncio
    path=tmp_path/"a.py"
    _write_skill(path,"same",1)
    loader=DynamicSkillLoader(tmp_path)
    stat=path.stat()
    _write_skill(path,"same",2)
    os.utime(path,ns=(stat.st_atime_ns,stat.st_mtime_ns))
    loader.sync_skills(force=True)
    assert asyncio.run(loader.execute_skill("same"))==2


def test_loader_directory_disappearance_clears_shared_registry(tmp_path):
    from skill_loader import DynamicSkillLoader
    directory=tmp_path/"skills"
    directory.mkdir()
    _write_skill(directory/"a.py","same",1)
    loader=DynamicSkillLoader(directory)
    shared=loader.registry
    directory.rename(tmp_path/"archived")
    assert loader.sync_skills() is shared and not shared


def _bridge_run_skill(kernel, name):
    # Execute the exact production method without booting the Windows Kernel.
    path=Path(__file__).with_name("BRAINNET.py")
    tree=ast.parse(path.read_text(encoding="utf-8-sig"))
    cls=next(n for n in tree.body if isinstance(n,ast.ClassDef) and n.name=="BrainnetBridge")
    fn=next(n for n in cls.body if isinstance(n,ast.FunctionDef) and n.name=="run_skill")
    env={"Dict":dict,"Any":object}
    exec(compile(ast.Module(body=[fn],type_ignores=[]),str(path),"exec"),env)
    return env["run_skill"](SimpleNamespace(_kernel=kernel),name,"execute",{})


def test_bridge_refreshes_existing_registry_before_dispatch(tmp_path):
    from skill_loader import DynamicSkillLoader
    path=tmp_path/"a.py"
    _write_skill(path,"demo",1)
    loader=DynamicSkillLoader(tmp_path)
    k=SimpleNamespace(skill_loader=loader,skill_registry=loader.registry)
    assert _bridge_run_skill(k,"demo")["result"]==1
    path.unlink()
    assert not _bridge_run_skill(k,"demo")["ok"]
    assert not loader.registry


def test_bridge_never_falls_back_on_failed_refresh():
    def fail(**kwargs):
        raise RuntimeError("unavailable")
    def old():
        pytest.fail("stale callable invoked")
    k=SimpleNamespace(skill_loader=SimpleNamespace(sync_skills=fail),skill_registry={"demo":old})
    assert not _bridge_run_skill(k,"demo")["ok"]
    k.minimal_mode=True
    k.skill_loader=SimpleNamespace(sync_skills=old)
    assert not _bridge_run_skill(k,"demo")["ok"]
    assert not _bridge_run_skill(SimpleNamespace(skill_registry={"demo":old}),"demo")["ok"]


def test_bridge_delivers_current_rem_proposal_never_success(pdag,tmp_path):
    from skill_loader import DynamicSkillLoader
    _record_verified_fixture(pdag,"trajectory:rota teste","rota teste")
    assert export(pdag,tmp_path)==["rota_teste"]
    loader=DynamicSkillLoader(tmp_path)
    k=SimpleNamespace(skill_loader=loader,skill_registry=loader.registry,pdag=pdag)
    before=dump(pdag)
    result=_bridge_run_skill(k,"rota_teste")
    assert result["ok"] is False
    res=result["result"]
    assert res["status"]=="PROPOSAL_ONLY" and res["context_revalidation_required"]
    assert not res["executed"] and not res["verified"] and not res["execution_authorized"]
    assert res["payload"]["passos"][0]["acao"]=="CLICK"
    assert dump(pdag)==before


def test_bridge_rejects_revoked_rem_proposal_without_deleting_file(pdag,tmp_path):
    from skill_loader import DynamicSkillLoader
    _record_verified_fixture(pdag,"trajectory:rota teste","rota teste")
    assert export(pdag,tmp_path)==["rota_teste"]
    loader=DynamicSkillLoader(tmp_path)
    k=SimpleNamespace(skill_loader=loader,skill_registry=loader.registry,pdag=pdag)
    file=tmp_path/"auto_rota_teste.py"
    original=file.read_bytes()
    pdag.deactivate_route("trajectory:rota teste")
    assert pdag.flush_pending_writes(5.)
    before=dump(pdag)
    result=_bridge_run_skill(k,"rota_teste")
    assert not result["ok"] and result["result"]["status"]=="PROPOSAL_UNAVAILABLE"
    assert "payload" not in result["result"]
    assert file.read_bytes()==original and dump(pdag)==before


@pytest.mark.parametrize("mode",["missing","changed","legacy","exception"])
def test_bridge_rejects_unavailable_or_mismatched_rem_proposal(tmp_path,mode):
    from skill_loader import DynamicSkillLoader
    result={"status":"PROPOSAL_ONLY","mode":"CRYSTALLIZED_ZERO_LLM",
            "intent":"rota teste","payload":{"passos":[{"acao":"CLICK"}]}}
    if mode=="legacy":
        result.pop("intent")
    _write_skill(tmp_path/"a.py","demo",result)
    loader=DynamicSkillLoader(tmp_path)
    def lookup(intent, *, teacher_only):
        assert teacher_only is True
        if mode=="exception":
            raise RuntimeError("unavailable")
        return {"passos":[{"acao":"TYPE"}],"__meta__":{"teacher_verified":True,
            "is_myelinated":True,"context_key":"trajectory:rota teste"}}
    k=SimpleNamespace(skill_loader=loader,skill_registry=loader.registry,
        pdag=None if mode=="missing" else SimpleNamespace(find_objective_path=lookup))
    r=_bridge_run_skill(k,"demo")
    assert r["ok"] is False and r["result"]["status"]=="PROPOSAL_UNAVAILABLE"
    assert "payload" not in r["result"]


def test_existing_rem_consumer_rejects_penalized_route_and_preserves_export(pdag,tmp_path):
    from skill_loader import DynamicSkillLoader
    _record_verified_fixture(pdag,"trajectory:rota teste","rota teste")
    assert export(pdag,tmp_path)==["rota_teste"]
    path=tmp_path/"auto_rota_teste.py"
    original=path.read_bytes()
    loader=DynamicSkillLoader(tmp_path)
    k=SimpleNamespace(skill_loader=loader,skill_registry=loader.registry,pdag=pdag)
    assert pdag.apply_user_report_penalty("rota teste")["status"]=="PENALTY_APPLIED"
    before=dump(pdag)
    r=_bridge_run_skill(k,"rota_teste")
    assert r["ok"] is False and r["result"]["status"]=="PROPOSAL_UNAVAILABLE"
    assert "payload" not in r["result"]
    assert path.read_bytes()==original and dump(pdag)==before


def test_rem_export_carries_original_route_version_and_digest(pdag,tmp_path):
    import asyncio
    from skill_loader import DynamicSkillLoader
    intent="rota teste"
    key="trajectory:"+intent
    _record_verified_fixture(pdag,key,intent)
    meta=pdag.find_objective_path(intent,teacher_only=True)["__meta__"]
    assert export(pdag,tmp_path)==["rota_teste"]
    loader=DynamicSkillLoader(tmp_path)
    result=asyncio.run(loader.execute_skill("rota_teste"))
    assert result["route_source"]==key
    assert result["route_version"]==meta["route_version"]
    assert result["route_spec_sha256"]==meta["route_spec_sha256"]
    assert not result["execution_authorized"]
    assert pdag.apply_user_report_penalty(intent)["status"]=="PENALTY_APPLIED"
    _record_verified_fixture(pdag,key,intent)
    new=pdag.find_objective_path(intent,teacher_only=True)["__meta__"]
    assert new["route_version"]>result["route_version"]
    assert export(pdag,tmp_path)==[]
    old=asyncio.run(loader.execute_skill("rota_teste"))
    assert old["route_version"]==result["route_version"]
    assert old["route_spec_sha256"]==result["route_spec_sha256"]


@pytest.mark.parametrize("field,value",[
    ("route_version",True),("route_spec_sha256","unknown"),
    ("context_key","trajectory:other"),("teacher_verified",False),
])
def test_rem_export_refuses_missing_or_invalid_route_receipt(pdag,tmp_path,monkeypatch,field,value):
    _record_verified_fixture(pdag,"trajectory:rota teste","rota teste")
    original=pdag.find_objective_path
    def changed(*args,**kwargs):
        route=original(*args,**kwargs)
        route["__meta__"][field]=value
        return route
    monkeypatch.setattr(pdag,"find_objective_path",changed)
    assert export(pdag,tmp_path)==[]
    assert list(tmp_path.iterdir())==[]


def _recycle_legacy_web(db_path, threshold=.38):
    # Execute exact production method without loading Win32 on Linux.
    import math
    path=Path(__file__).with_name("rem_sleep_engine.py")
    cls=next(n for n in ast.parse(path.read_text(encoding="utf-8-sig")).body
             if isinstance(n,ast.ClassDef) and n.name=="REMSleepEngine")
    fn=next(n for n in cls.body if isinstance(n,ast.FunctionDef) and n.name=="recycle_hd_web_memory")
    env=dict(Dict=dict, math=math, sqlite3=sqlite3, closing=closing)
    exec(compile(ast.Module(body=[fn],type_ignores=[]),str(path),"exec"),env)
    return env[fn.name](SimpleNamespace(db_path=str(db_path)),threshold)


def test_rem_web_consolidation_preserves_all_source_rows_and_is_idempotent(tmp_path):
    path=tmp_path/"legacy.db"
    rows=[(1,0,.1,0,"rare source"),(2,0,.38,0,"salient source"),
          (3,0,.1,2,"reused source"),(4,1,.9,5,"already consolidated"),
          (5,0,None,0,"unknown salience")]
    with closing(sqlite3.connect(path)) as con,con:
        con.execute("CREATE TABLE hd_web_memory(id INTEGER PRIMARY KEY,is_consolidated INTEGER,salience_score REAL,access_count INTEGER,source TEXT)")
        con.executemany("INSERT INTO hd_web_memory VALUES(?,?,?,?,?)",rows)
    assert _recycle_legacy_web(path)=={"lixo_removido":0,"memorias_consolidadas":2}
    assert _recycle_legacy_web(path)=={"lixo_removido":0,"memorias_consolidadas":0}
    with closing(sqlite3.connect(path)) as con:
        actual=con.execute("SELECT * FROM hd_web_memory ORDER BY id").fetchall()
    expected=[(r[0],1 if r[0] in (2,3) else r[1],*r[2:]) for r in rows]
    assert actual==expected


def test_rem_web_consolidation_does_not_create_missing_table(tmp_path):
    path=tmp_path/"legacy.db"
    with closing(sqlite3.connect(path)) as con,con:
        con.execute("CREATE TABLE other(value TEXT)")
    assert _recycle_legacy_web(path)=={"lixo_removido":0,"memorias_consolidadas":0}
    with closing(sqlite3.connect(path)) as con:
        assert con.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()==[("other",)]


@pytest.mark.parametrize("threshold",[True,float("nan"),float("inf"),-.01,1.01,".38"])
def test_rem_web_consolidation_rejects_invalid_threshold_before_opening_db(tmp_path,threshold):
    path=tmp_path/"not-created.db"
    with pytest.raises(ValueError,match="invalid web salience"):
        _recycle_legacy_web(path,threshold)
    assert not path.exists()


def test_rem_consumer_reloads_current_export_and_retains_revocation_across_sessions(tmp_path):
    from pdag_engine import MyelinatedPDAGEngine
    from skill_loader import DynamicSkillLoader
    path=tmp_path/"core1_pdag.db"
    skills=tmp_path/"skills"
    skills.mkdir()
    intent="rota teste"
    key="trajectory:"+intent
    first=MyelinatedPDAGEngine(str(path),max_nodes=16,dim=16)
    try:
        _record_verified_fixture(first,key,intent)
        assert export(first,skills)==["rota_teste"]
        original=(skills/"auto_rota_teste.py").read_bytes()
        loader=DynamicSkillLoader(skills)
        result=_bridge_run_skill(SimpleNamespace(skill_loader=loader,pdag=first),"rota_teste")
        receipt=result["result"]
        assert not result["ok"] and receipt["status"]=="PROPOSAL_ONLY"
        assert not receipt["execution_authorized"]
        assert receipt["context_revalidation_required"]
        snapshot=dump(first)
    finally:
        first.close()
    second=MyelinatedPDAGEngine(str(path),max_nodes=16,dim=16)
    try:
        loader=DynamicSkillLoader(skills)
        result=_bridge_run_skill(SimpleNamespace(skill_loader=loader,pdag=second),"rota_teste")
        assert not result["ok"] and result["result"]==receipt
        assert dump(second)==snapshot
        assert second.apply_user_report_penalty(intent)["status"]=="PENALTY_APPLIED"
        assert second.flush_pending_writes(5.)
        revoked=dump(second)
    finally:
        second.close()
    third=MyelinatedPDAGEngine(str(path),max_nodes=16,dim=16)
    try:
        loader=DynamicSkillLoader(skills)
        result=_bridge_run_skill(SimpleNamespace(skill_loader=loader,pdag=third),"rota_teste")
        assert not result["ok"]
        assert result["result"]["status"]=="PROPOSAL_UNAVAILABLE"
        assert "payload" not in result["result"]
        assert not result["result"]["execution_authorized"]
        assert (skills/"auto_rota_teste.py").read_bytes()==original
        assert dump(third)==revoked
    finally:
        third.close()
