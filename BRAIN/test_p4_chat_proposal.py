"""Physical lab approval integration: all evidence and dispatch are mocked."""
from types import SimpleNamespace
from unittest.mock import AsyncMock,patch
from concurrent.futures import Future
from test_p41_approval_buttons import setup,proposal


def test_p4_chat_proposal_and_invalid_approval_does_not_dispatch():
    k,b,patches=setup()
    try:
        r=proposal(b)
        assert r['status']=='PENDING_APPROVAL' and not r['dispatched']
        assert r['task_id']==r['task_budget']['task_id']
        assert b.approve_p4_proposal('invalid',r['pending_operation_id'])['status']=='ACTION_BLOCKED'
        k.bridge.dispatch.assert_not_called()
    finally:
        for item in reversed(patches):item.stop()


def test_p4_observation_failure_blocks():
    k,b,patches=setup()
    try:
        with patch('capability_lab.observe_physical_monitor',return_value={'status':'ERROR'}), \
             patch('capability_lab.observe_cursor_monitors',return_value={'interactive_desktop_verified':True}):
            r=b.send_command('/mouse fisico mova o mouse em qualquer direção')
        assert r['status']=='ACTION_BLOCKED' and not r['dispatched']
        k.bridge.dispatch.assert_not_called()
    finally:
        for item in reversed(patches):item.stop()


def test_p4_confirmation_exact_and_replay_blocked_without_real_motor():
    k,b,patches=setup()
    try:
        r=proposal(b)
        assert r['status']=='PENDING_APPROVAL'
        task,op=r['task_id'],r['pending_operation_id']
        k.bridge.dispatch=AsyncMock(return_value=SimpleNamespace(result={'status':'EFFECT_UNVERIFIED'},status='completed'))
        def submit(coro,loop):
            future=Future()
            try:coro.send(None)
            except StopIteration as value:future.set_result(value.value)
            return future
        with patch('BRAINNET.asyncio.run_coroutine_threadsafe',side_effect=submit):
            assert b.approve_p4_proposal(task,'wrong-operation')['status']=='ACTION_BLOCKED'
            assert b.approve_p4_proposal(task,op)['status']=='EFFECT_UNVERIFIED'
            assert b.approve_p4_proposal(task,op)['status']=='ACTION_BLOCKED'
        k.bridge.dispatch.assert_awaited_once()
        action,payload=k.bridge.dispatch.call_args.args
        assert action=='mouse_move_relative'
        assert (payload['proposal'].dx,payload['proposal'].dy)==(10,0)
    finally:
        for item in reversed(patches):item.stop()
