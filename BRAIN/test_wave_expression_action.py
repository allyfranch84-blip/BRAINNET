import asyncio
from threading import Event, Thread
from types import SimpleNamespace
import pytest
import wave_expression_action as w


def test_expression_only_known_stream_and_preserves_return(monkeypatch):
    seen=[]
    monkeypatch.setattr(w, '_host_emit', lambda owner,*a: seen.append(a))
    obj=object(); owner=object()
    assert w.expression_delivery(owner,'aios:stream',{'source':'MOACMemory','state':'STREAMING','text':'private'},lambda:obj) is obj
    assert w.expression_delivery(owner,'aios:message',{},lambda:obj) is obj
    assert w.expression_delivery(owner,'aios:stream',{'source':[],'state':'STREAMING'},lambda:obj) is obj
    assert len(seen)==1 and seen[0][:2]==('host_expression','COMPLETED')
    assert 'private' not in repr(seen)


def test_delivery_and_verification_preserve_errors(monkeypatch):
    seen=[]
    monkeypatch.setattr(w,'_host_emit',lambda owner,*a:seen.append(a))
    def fail(): raise RuntimeError('original')
    with pytest.raises(RuntimeError,match='original'):
        w.expression_delivery(None,'aios:stream',{'source':'MOACVehicle','state':'ERROR'},fail)
    with pytest.raises(RuntimeError,match='original'):
        w.verification_call(None,fail)
    verdict=(0,'not verified')
    assert w.verification_call(None,lambda:verdict) is verdict
    assert [a[:2] for a in seen]==[('host_expression','FAILED'),('host_verification','FAILED'),('host_verification','COMPLETED')]


def test_worker_cancel_read_and_exceptions():
    events=[]
    class Worker:
        temporal_observer=staticmethod(lambda *a:events.append(a))
        @w.observe_authorized_worker
        async def run(self,item):
            if item.action=='denied': raise PermissionError('denied')
            if item.action=='cancel': raise asyncio.CancelledError()
            return item
    async def scenario():
        worker=Worker(); item=SimpleNamespace(action='mouse_move')
        assert await worker.run(item) is item
        await worker.run(SimpleNamespace(action='read'))
        with pytest.raises(PermissionError): await worker.run(SimpleNamespace(action='denied'))
        with pytest.raises(asyncio.CancelledError): await worker.run(SimpleNamespace(action='cancel'))
    asyncio.run(scenario())
    assert [a[:2] for a in events]==[('host_action','COMPLETED'),('host_action','FAILED'),('host_action','CANCELLED')]


def test_expression_while_worker_active(monkeypatch):
    seen=[]; entered=Event(); release=Event()
    monkeypatch.setattr(w,'_host_emit',lambda owner,*a:seen.append(a))
    class Worker:
        temporal_observer=staticmethod(lambda *a:seen.append(a))
        @w.observe_authorized_worker
        async def run(self,item):
            entered.set(); assert await asyncio.to_thread(release.wait,2)
    t=Thread(target=lambda:asyncio.run(Worker().run(SimpleNamespace(action='mouse_move'))))
    t.start()
    try:
        assert entered.wait(2)
        w.expression_delivery(None,'aios:stream',{'source':'HTTPInferenceBackend','state':'STREAMING'},lambda:None)
    finally:
        release.set();t.join(2)
    assert not t.is_alive()
    expression,action=seen
    assert expression[0]=='host_expression' and action[0]=='host_action'
    assert action[2]<=expression[2]<=expression[3]<=action[3]


def test_observer_failure_does_not_change_result(monkeypatch):
    def fail(*a): raise RuntimeError('telemetry')
    monkeypatch.setattr(w,'_host_emit',fail)
    assert w.verification_call(None,lambda:17)==17
    class Worker:
        temporal_observer=staticmethod(fail)
        @w.observe_authorized_worker
        async def run(self,item): return 42
    assert asyncio.run(Worker().run(SimpleNamespace(action='click')))==42
