"""C4: controlled integration of persisted competence and the existing Kernel boundary.

Uses actual P-DAG, SQLite, historical reader and task budget. Executes the
extracted existing proposal branch, not the complete Windows Kernel. The
demonstration is synthetic; no perception, motor, model or native effect.
"""
import ast
import logging
import os
import sqlite3
import time
from contextlib import closing
from pathlib import Path
from threading import Event
from types import SimpleNamespace

import pytest

from adaptive_resource_controller import SharedTaskBudget, ExecutionLimits, current_task_budget
from memory_recall import read_record
from pdag_engine import MyelinatedPDAGEngine

OBJECTIVE = "abrir teste"
KEY = "trajectory:" + OBJECTIVE


@pytest.fixture
def proposal_boundary(monkeypatch):
    tree = ast.parse(Path(__file__).with_name("BRAINNET.py").read_text(encoding="utf-8-sig"))
    method = next(n for n in ast.walk(tree)
                  if isinstance(n, ast.FunctionDef) and n.name == "_executar_comando_interno")
    matches = [n for n in ast.walk(method) if isinstance(n, ast.If)
               and "BRAINNET_PROCEDURAL_PROPOSALS" in ast.unparse(n.test)]
    assert len(matches) == 1
    wrapper = ast.parse("def run(self,prompt_raw,ctx_agora):\n    pass\n    return ctx_agora")
    wrapper.body[0].body[0] = matches[0]
    env = dict(os=os, current_task_budget=current_task_budget, logger=logging.getLogger("c4_fixture"))
    exec(compile(ast.fix_missing_locations(wrapper), "actual_kernel_proposal_branch", "exec"), env)
    monkeypatch.setenv("BRAINNET_PROCEDURAL_PROPOSALS", "1")
    return env["run"]


def _engine(path):
    return MyelinatedPDAGEngine(str(path), max_nodes=16, dim=16)


def _snapshot(path):
    with closing(sqlite3.connect(path)) as conn:
        return tuple(conn.iterdump())


def _invoke(boundary, engine, session, ctx, *, cancelled=False, objective=OBJECTIVE):
    stop = Event()
    if cancelled:
        stop.set()
    budget = SharedTaskBudget(session, "BALANCED", time.monotonic()+60, stop,
                              ExecutionLimits(1,0,0,0))
    token = current_task_budget.set(budget)
    try:
        host = SimpleNamespace(_kernel=SimpleNamespace(pdag=engine), _active_workspace_chat=session)
        return boundary(host, objective, ctx), budget.snapshot()
    finally:
        current_task_budget.reset(token)


def test_retained_competence_reaches_existing_kernel_boundary_without_grant(tmp_path, proposal_boundary):
    path = tmp_path / "core1_pdag.db"
    first = _engine(path)
    try:
        assert first.record_demonstration(KEY, OBJECTIVE, {"passos":[{"acao":"CLICK",
            "feedback":{"lambda_obs":1,"ncd_real":.5,"observed_hwnd":7}}]})
        assert first.flush_pending_writes(5.)
        before = _snapshot(path)
        context = {"hwnd":7,"pid":8}
        result, budget = _invoke(proposal_boundary, first, "session-a", context)
        p = result["procedural_proposal"]
        assert "procedural_proposal" not in context
        assert budget["inference_calls_used"] == 0
        assert p["context_revalidation_required"] and not p["execution_authorized"]
        assert _snapshot(path) == before
    finally:
        first.close()
    second = _engine(path)
    try:
        # New task and engine instance, not a whole application restart.
        new_ctx = {"hwnd":70,"pid":80}
        result, budget = _invoke(proposal_boundary, second, "session-b", new_ctx, objective="  ABRIR TESTE ")
        q = result["procedural_proposal"]
        assert q == p
        assert result["hwnd"] == 70 and "procedural_proposal" not in new_ctx
        assert q["context_revalidation_required"] and not q["execution_authorized"]
        assert budget["inference_calls_used"] == 0
        historical = read_record(tmp_path, "pdag_nodes", KEY)
        provenance = historical["route_provenance"]
        assert provenance["route_version"] == q["route_version"]
        assert provenance["route_spec_sha256"] == q["route_spec_sha256"]
        assert not provenance["live_context_verified"] and not historical["execution_authorized"]
        assert _snapshot(path) == before

        # Neither a cancelled task nor a different objective can receive the candidate.
        for kwargs in ({"cancelled":True}, {"objective":"outro objetivo"}):
            rejected, rejected_budget = _invoke(proposal_boundary, second, "session-c", new_ctx, **kwargs)
            assert "procedural_proposal" not in rejected
            assert rejected_budget["inference_calls_used"] == 0
        assert _snapshot(path) == before

        assert second.apply_user_report_penalty(OBJECTIVE, "fixture")["status"] == "PENALTY_APPLIED"
        after = _snapshot(path)
    finally:
        second.close()
    third = _engine(path)
    try:
        result, budget = _invoke(proposal_boundary, third, "session-d", {"hwnd":7,"pid":8})
        assert "procedural_proposal" not in result
        assert budget["inference_calls_used"] == 0
        historical = read_record(tmp_path, "pdag_nodes", KEY)
        provenance = historical["route_provenance"]
        assert historical["status"] == "OBSERVED"
        assert provenance["route_version"] > p["route_version"]
        assert not provenance["stored_teacher_verified"] and not provenance["stored_is_myelinated"]
        assert not provenance["live_context_verified"] and not historical["execution_authorized"]
        assert _snapshot(path) == after
    finally:
        third.close()
