"""Real queue, authority and temporal correlation; fake hardware only."""
import asyncio
from threading import Event
from time import monotonic
from types import SimpleNamespace

import pytest
from actuator_bridge import ActuatorBridge, CommandPriority
from execution_authority import authorization_scope, current_authorization, require_action_allowed
from temporal_evidence import TemporalEvidence
from wave_expression_action import expression_delivery
from wave_task_context import wave_task, current_wave_context, wave_context


class FakeEffector:
    def __init__(self):
        self.entered = Event()
        self.release = Event()
        self.calls = []

    def mouse_move(self, x, y, **kwargs):
        require_action_allowed('mouse_move')
        self.calls.append(('move', x, current_wave_context(), current_authorization()))
        self.entered.set()
        if x == 1:
            assert self.release.wait(3)
        return True

    def mouse_click(self, *args):
        require_action_allowed('mouse_click')
        self.calls.append(('click', args, current_wave_context(), current_authorization()))
        return True


@wave_task
def new_context():
    return current_wave_context()


async def dispatch(bridge, token, context, action='mouse_move', x=1, timeout=2):
    with authorization_scope(token), wave_context(context):
        return await bridge.dispatch(action, {'x': x, 'y': 0}, timeout_sec=timeout)


async def until(predicate, timeout=1):
    end = monotonic() + timeout
    while not predicate():
        assert monotonic() < end, 'condition not reached'
        await asyncio.sleep(.001)


def test_no_token_and_background_denied_even_with_wave_context():
    async def scenario():
        f=FakeEffector(); b=ActuatorBridge(f)
        await b.start()
        try:
            with wave_context(new_context()):
                with pytest.raises(PermissionError):
                    await b.dispatch('mouse_move', {'x':2})
                with authorization_scope(Event()):
                    with pytest.raises(PermissionError):
                        await b.dispatch('mouse_move', {'x':2}, CommandPriority.BACKGROUND)
            assert not f.calls
        finally:
            await b.stop()
    asyncio.run(scenario())


def test_real_two_workers_exclusive_and_contextual():
    async def scenario():
        f=FakeEffector(); b=ActuatorBridge(f,max_workers=2); bus=TemporalEvidence()
        b.temporal_observer=bus.publish
        owner=SimpleNamespace(vsa=SimpleNamespace(wave_monitor=SimpleNamespace(temporal=bus)))
        a,c=new_context(),new_context(); ta,tb=Event(),Event()
        await b.start()
        try:
            one=asyncio.create_task(dispatch(b,ta,a))
            await until(f.entered.is_set)
            two=asyncio.create_task(dispatch(b,tb,c,x=2))
            await until(lambda:b._queue.qsize()==0 and b._queue._unfinished_tasks==2)
            assert len(f.calls)==1 and b._input_lock.locked()
            with wave_context(a):
                expression_delivery(owner,'aios:stream',{'source':'MOACMemory','state':'STREAMING'},lambda:None)
            f.release.set()
            results=await asyncio.wait_for(asyncio.gather(one,two),2)
            assert [r.status for r in results]==['completed','completed']
            assert f.calls==[('move',1,a,ta),('move',2,c,tb)]
            snap=bus.snapshot()
            pair=next(p for p in snap['task_correlation']['pairs'] if {p['a'],p['b']}=={'expression','action_worker'})
            assert pair['contexts']==1 and pair['sum_overlap_ms']>0
            assert not snap['action_authorized']
        finally:
            f.release.set(); await b.stop()
    asyncio.run(scenario())


def test_cancel_revokes_queued_followup_and_prevents_second_click():
    async def scenario():
        f=FakeEffector(); b=ActuatorBridge(f,max_workers=2); token=Event(); key=new_context()
        await b.start()
        try:
            one=asyncio.create_task(dispatch(b,token,key,'mouse_click_at'))
            await until(f.entered.is_set)
            two=asyncio.create_task(dispatch(b,token,key,x=2))
            await until(lambda:b._queue._unfinished_tasks==2)
            one.cancel()
            with pytest.raises(asyncio.CancelledError): await one
            assert token.is_set()
            f.release.set()
            assert (await asyncio.wait_for(two,2)).status=='failed'
            await asyncio.wait_for(b._queue.join(),2)
            assert [x[0] for x in f.calls]==['move']
        finally:
            f.release.set(); await b.stop()
    asyncio.run(scenario())


def test_timeout_keeps_exclusive_lock_until_native_returns():
    async def scenario():
        f=FakeEffector(); b=ActuatorBridge(f,max_workers=2); token=Event(); key=new_context()
        await b.start()
        try:
            one=asyncio.create_task(dispatch(b,token,key,'mouse_click_at',timeout=.05))
            await until(f.entered.is_set)
            await until(token.is_set)
            two=asyncio.create_task(dispatch(b,Event(),new_context(),x=2))
            await until(lambda:b._queue._unfinished_tasks==2)
            assert b._input_lock.locked() and len(f.calls)==1 and not one.done()
            f.release.set()
            r1,r2=await asyncio.wait_for(asyncio.gather(one,two),2)
            assert r1.status in ('timed_out','failed') and r2.status=='completed'
            assert [(x[0],x[1]) for x in f.calls]==[('move',1),('move',2)]
        finally:
            f.release.set(); await b.stop()
    asyncio.run(scenario())


def test_stop_revokes_inflight_and_drains_queued_before_native_returns():
    async def scenario():
        f=FakeEffector(); b=ActuatorBridge(f,max_workers=1); ta,tb=Event(),Event()
        await b.start()
        one=asyncio.create_task(dispatch(b,ta,new_context(),'mouse_click_at'))
        two=stop=None
        try:
            await until(f.entered.is_set)
            two=asyncio.create_task(dispatch(b,tb,new_context(),x=2))
            await until(lambda:b._queue.qsize()==1)
            stop=asyncio.create_task(b.stop())
            await until(lambda:not b._running)
            assert ta.is_set() and tb.is_set()
            assert b._queue.empty() and not stop.done() and b._input_lock.locked()
            f.release.set()
            await asyncio.wait_for(stop,2)
            await asyncio.wait_for(asyncio.gather(one,two,return_exceptions=True),2)
            assert [x[0] for x in f.calls]==['move']
            assert b._queue._unfinished_tasks==0
            await b.start()
            assert (await dispatch(b,Event(),new_context(),x=3)).status=='completed'
        finally:
            f.release.set()
            if stop is not None: await asyncio.gather(stop,return_exceptions=True)
            for t in (one,two):
                if t is not None and not t.done(): t.cancel()
            await asyncio.gather(*[t for t in (one,two) if t is not None],return_exceptions=True)
            await b.stop()
    asyncio.run(scenario())
