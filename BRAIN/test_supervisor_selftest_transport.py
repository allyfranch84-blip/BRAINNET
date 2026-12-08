"""Existing loopback supervisor, synthetic selftest payload; no operator action."""
import io
import json
import threading
from types import SimpleNamespace as NS
from unittest.mock import Mock
import pytest
import local_supervisor as local
import remote_supervisor as remote


def test_real_loopback_retains_instance_and_complete_selftest_receipt(monkeypatch):
    monkeypatch.setenv('BRAINNET_SUPERVISOR_TOKEN','fixture-only-token-'+'x'*32)
    monkeypatch.setenv('BRAINNET_SUPERVISOR_PORT','0')
    monkeypatch.delenv('BRAINNET_EVALUATION_ARCHIVE',raising=False)
    monkeypatch.delenv('BRAINNET_SUPERVISOR_GOAL',raising=False)
    bridge=NS(_kernel=NS(_runtime_task_lock=threading.Lock(),_runtime_tasks={}))
    run=Mock(return_value={'status':'PASS_SIMULATED','passed':1,'total':1,
                           'real_actions_executed':False,'details':'x'*5000})
    monkeypatch.setitem(__import__('sys').modules,'runtime_selftest',NS(run=run))
    server=local.start(bridge)
    try:
        monkeypatch.setenv('BRAINNET_SUPERVISOR_PORT',str(server.server_port))
        def call(name):
            r=local.mcp_request('tools/call',{'name':name,'arguments':{}})
            assert not r.get('isError'),r
            return json.loads(r['content'][0]['text'])
        before=call('status')
        result=call('runtime_selftest')
        after=call('status')
        assert before['status']==after['status']=='ONLINE'
        assert before['pid']==result['pid']==after['pid']
        assert before['runtime_instance_id']==result['runtime_instance_id']==after['runtime_instance_id']
        assert len(before['runtime_instance_id'])==32
        assert result['details']=='x'*5000 and not result['real_actions_executed']
        run.assert_called_once_with(type(bridge))
    finally:
        server.shutdown()
        server.server_close()


@pytest.mark.parametrize('name,timeout,limit',[
    ('runtime_selftest',45,65536),('status',4,4096),
    ('observe_browser_structure',10,4096),('eval_result',4,65536)])
def test_transport_budget_is_specific_to_existing_tools(monkeypatch,name,timeout,limit):
    reply=Mock()
    reply.__enter__=Mock(return_value=reply)
    reply.__exit__=Mock(return_value=False)
    reply.read.return_value=b'{}'
    opener=Mock()
    opener.open.return_value=reply
    monkeypatch.setattr(local,'build_opener',lambda *a:opener)
    result=local.mcp_request('tools/call',{'name':name,'arguments':{}})
    assert not result.get('isError')
    assert opener.open.call_args.kwargs['timeout']==timeout
    reply.read.assert_called_once_with(limit+1)


def test_remote_selftest_transport_failure_is_not_kernel_offline(monkeypatch):
    monkeypatch.setattr(remote,'dispatch_runtime',lambda *a:{'isError':True})
    api=Mock()
    remote.dispatch_comment(api,'/fixture',{'id':123},{'tool':'runtime_selftest'},None)
    body=api.call_args.args[1]['body']
    data=json.loads(body.split('\n\n',1)[1])
    assert json.loads(data['receipt']['content'][0]['text'])=={
        'status':'SELFTEST_RECEIPT_UNAVAILABLE','execution_confirmed':False}
