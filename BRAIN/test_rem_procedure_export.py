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
