"""Testes simulados do adaptador de inferencia; sem servidor, GPU ou modelo real."""
import io
import json
import tempfile
import unittest
from pathlib import Path
from urllib.error import URLError
from unittest.mock import Mock, patch

from inference_backend import (
    BackendUnavailable, ConfigurationError, HTTPInferenceBackend, InferenceCancelled,
    InferenceRequest, InferenceTimeout, InvalidResponse, LlamaProcessManager,
    ModelUnavailable, ProcessFailed, UnsupportedOperation, create_backend, validate_model_artifacts,
)


class Response:
    def __init__(self, data=b'', lines=(), status=200):
        self.data, self.lines, self.status = data, iter(lines), status
    def __enter__(self): return self
    def __exit__(self, *args): pass
    def read(self, size=-1): return self.data if size < 0 else self.data[:size]
    def readline(self): return next(self.lines, b'')


class FakeProcess:
    def __init__(self):
        self.returncode, self.stdout, self.terminated, self.killed = None, io.StringIO('startup\n'), False, False
        self.pid = 12345
    def poll(self): return self.returncode
    def terminate(self): self.terminated = True; self.returncode = 0
    def kill(self): self.killed = True; self.returncode = -9
    def wait(self, timeout=None): return self.returncode


class TestInferenceBackend(unittest.TestCase):
    def make(self, opener): return HTTPInferenceBackend('http://127.0.0.1:8080', 'test-model', 'llamacpp', opener=opener)

    def test_unavailable(self):
        def opener(*a, **k): raise URLError(ConnectionRefusedError('offline'))
        with self.assertRaises(BackendUnavailable): self.make(opener).generate(InferenceRequest(prompt='x'))

    def test_invalid_endpoint(self):
        for endpoint in ['file:///x', 'http://example.com:8080', 'http://127.0.0.1:abc', 'http://user:pass@localhost']:
            with self.subTest(endpoint=endpoint), self.assertRaises(ConfigurationError): self.make_for_endpoint(endpoint)

    @staticmethod
    def make_for_endpoint(endpoint): return HTTPInferenceBackend(endpoint, 'model', 'llamacpp')

    def test_complete_response(self):
        opener = Mock(return_value=Response(json.dumps({'content': 'ola'}).encode()))
        result = self.make(opener).generate(InferenceRequest(prompt='oi', request_id='one'))
        self.assertEqual((result.text, result.request_id, result.backend), ('ola', 'one', 'llamacpp'))
        self.assertEqual(json.loads(opener.call_args.args[0].data)['prompt'], 'oi')

    def test_chat_complete(self):
        opener = Mock(return_value=Response(json.dumps({'choices':[{'message':{'content':'ola'}}]}).encode()))
        self.assertEqual(self.make(opener).chat(InferenceRequest(messages=[{'role':'user','content':'oi'}])).text, 'ola')

    def test_llama_chat_explicitly_requests_json_format(self):
        opener = Mock(return_value=Response(
            json.dumps({"choices": [{"message": {"content": '{"intent_type":"none"}'}}]}).encode()
        ))
        backend = self.make(opener)
        messages = [{"role": "user", "content": "Não abra o Paint."}]

        structured = backend.chat(InferenceRequest(messages=messages, json_output=True))
        payload = json.loads(opener.call_args.args[0].data)
        self.assertEqual(payload["response_format"], {"type": "json_object"})
        self.assertEqual(payload["temperature"], 0)
        self.assertEqual(json.loads(structured.text), {"intent_type": "none"})

        backend.chat(InferenceRequest(messages=messages))
        payload = json.loads(opener.call_args.args[0].data)
        self.assertNotIn("response_format", payload)
        self.assertNotIn("temperature", payload)

    def test_ollama_full_and_stream(self):
        opener = Mock(return_value=Response(json.dumps({'response': 'ola', 'done': True}).encode()))
        backend = HTTPInferenceBackend('http://127.0.0.1:11435', 'm', 'ollama', opener=opener)
        self.assertEqual(backend.generate(InferenceRequest(prompt='oi')).text, 'ola')
        opener.return_value = Response(lines=[b'{"response":"o","done":false}\n', b'{"response":"i","done":true}\n'])
        self.assertEqual(''.join(backend.stream(InferenceRequest(prompt='oi'))), 'oi')

    def test_imported_qwen35_disables_native_thinking_on_both_ollama_routes(self):
        backend = HTTPInferenceBackend('http://127.0.0.1:11435', 'brainnet-qwen35:4b-q4', 'ollama')
        request = InferenceRequest(prompt='oi', messages=[{'role':'user','content':'oi'}])
        for chat in (False, True):
            for stream in (False, True):
                path, body, model = backend._payload(request, chat, stream)
                self.assertEqual(path, '/api/chat' if chat else '/api/generate')
                self.assertIs(body['think'], False)
                self.assertEqual(model, 'brainnet-qwen35:4b-q4')
        other = HTTPInferenceBackend('http://127.0.0.1:11435', 'qwen3:4b-thinking', 'ollama')
        self.assertNotIn('think', other._payload(request, False, True)[1])

    def test_qwen35_repetitive_reasoning_diagnostic_native_and_leaked(self):
        from inference_backend import ReasoningLoop
        model='brainnet-qwen35:4b-q4'
        line='Wait, check: repeat exactly the same instruction before answering.\n'
        for native in (True,False):
            field='thinking' if native else 'response'
            fragments=([] if native else ['Think','ing Process:\n'])+[line]*3
            opener=Mock(return_value=Response(lines=[
                (json.dumps({field:fragment,'done':False})+'\n').encode()
                for fragment in fragments]))
            backend=HTTPInferenceBackend('http://127.0.0.1:11435',model,'ollama',opener=opener)
            with self.subTest(native=native),self.assertRaises(ReasoningLoop):
                list(backend.stream_events(InferenceRequest(prompt='oi',request_id='loop-test')))
            self.assertFalse(backend.cancel('loop-test'))

    def test_qwen35_regular_answer_repetition_not_classified_as_reasoning(self):
        line='This is ordinary answer content with a repeating example.\n'
        opener=Mock(return_value=Response(lines=[
            (json.dumps({'response':fragment,'done':False})+'\n').encode() for fragment in [line]*3
        ]+[b'{"response":"","done":true}\n']))
        backend=HTTPInferenceBackend('http://127.0.0.1:11435','brainnet-qwen35:4b-q4','ollama',opener=opener)
        self.assertEqual(''.join(backend.stream(InferenceRequest(prompt='oi'))),line*3)


    def test_reasoning_preface_never_reaches_content_and_terminal_is_observed(self):
        from inference_backend import ReasoningLoop
        lines=[{'response':'Think','done':False},
               {'response':'ing Process:\nChecking instructions.','done':False},
               {'response':'','done':True,'done_reason':'stop','eval_count':17,'prompt_eval_count':23}]
        opener=Mock(return_value=Response(lines=[(json.dumps(x)+'\n').encode() for x in lines]))
        backend=HTTPInferenceBackend('http://127.0.0.1:11435','brainnet-qwen35:4b-q4','ollama',opener=opener)
        events=[]
        with self.assertRaises(ReasoningLoop) as captured:
            for event in backend.stream_events(InferenceRequest(prompt='oi',request_id='terminal-loop')):
                events.append(event)
        self.assertFalse(any(e['channel']=='CONTENT' for e in events))
        self.assertEqual(captured.exception.terminal['output_tokens'],17)
        self.assertFalse(backend.cancel('terminal-loop'))

    def test_short_normal_prefix_is_not_lost(self):
        opener=Mock(return_value=Response(lines=[b'{"response":"Think","done":true}\n']))
        backend=HTTPInferenceBackend('http://127.0.0.1:11435','brainnet-qwen35:4b-q4','ollama',opener=opener)
        self.assertEqual(''.join(backend.stream(InferenceRequest(prompt='x'))),'Think')

    def test_reasoning_only_completed_nonstream_is_not_answer(self):
        from inference_backend import ReasoningLoop
        opener=Mock(return_value=Response(json.dumps({'response':'','thinking':'plan','done':True,'eval_count':3}).encode()))
        backend=HTTPInferenceBackend('http://127.0.0.1:11435','brainnet-qwen35:4b-q4','ollama',opener=opener)
        with self.assertRaises(ReasoningLoop) as captured:
            backend.generate(InferenceRequest(prompt='oi'))
        self.assertEqual(captured.exception.terminal['output_tokens'],3)

    def test_ollama_bounded_keep_alive_is_optional(self):
        backend=HTTPInferenceBackend('http://127.0.0.1:11435','qwen3:4b-thinking','ollama')
        self.assertEqual(backend._payload(InferenceRequest(prompt='x',keep_alive=120),False,True)[1]['keep_alive'],120)
        self.assertNotIn('keep_alive',backend._payload(InferenceRequest(prompt='x'),False,True)[1])
        for value in (-1,601,True,'forever'):
            with self.subTest(value=value), self.assertRaises(ConfigurationError):
                backend._payload(InferenceRequest(prompt='x',keep_alive=value),False,True)

    def test_health_check(self):
        backend = self.make(Mock(return_value=Response(status=200)))
        self.assertTrue(backend.health_check())

    def test_404_unknown_endpoint_is_not_model_error(self):
        from urllib.error import HTTPError
        def opener(*a, **k): raise HTTPError('http://localhost',404,'missing',{},io.BytesIO(b'not found'))
        with self.assertRaises(BackendUnavailable): self.make(opener).generate(InferenceRequest(prompt='x'))

    def test_streaming(self):
        lines=[b'data: {"choices":[{"delta":{"content":"o"},"finish_reason":null}]}\n', b'data: {"choices":[{"delta":{"content":"i"},"finish_reason":null}]}\n', b'data: [DONE]\n']
        backend=self.make(Mock(return_value=Response(lines=lines)))
        self.assertEqual(''.join(backend.stream(InferenceRequest(messages=[{'role':'user','content':'oi'}]),chat=True)), 'oi')

    def test_cancel(self):
        lines=[b'data: {"content":"a","stop":false}\n', b'data: {"content":"b","stop":true}\n']
        backend=self.make(Mock(return_value=Response(lines=lines)))
        iterator=backend.stream(InferenceRequest(prompt='x',request_id='cancel-me'))
        self.assertEqual(next(iterator),'a')
        self.assertTrue(backend.cancel('cancel-me'))
        with self.assertRaises(InferenceCancelled): next(iterator)
        self.assertFalse(backend.cancel('cancel-me'))

    def test_timeout(self):
        def opener(*a, **k): raise URLError(TimeoutError('timeout'))
        with self.assertRaises(InferenceTimeout): self.make(opener).generate(InferenceRequest(prompt='x'))

    def test_incomplete_stream(self):
        backend=self.make(Mock(return_value=Response(lines=[b'data: {"content":"a","stop":false}\n'])))
        with self.assertRaises(InvalidResponse): list(backend.stream(InferenceRequest(prompt='x')))

    def test_model_unavailable(self):
        from urllib.error import HTTPError
        def opener(*a, **k): raise HTTPError('http://localhost',404,'missing',{},io.BytesIO(b'{"error":"model not found"}'))
        with self.assertRaises(ModelUnavailable): self.make(opener).generate(InferenceRequest(prompt='x'))

    def test_wrong_local_model_is_rejected(self):
        opener = Mock()
        with self.assertRaises(ModelUnavailable):
            self.make(opener).generate(InferenceRequest(prompt='x', model='another'))
        opener.assert_not_called()

    def test_backend_selection_and_unsupported(self):
        self.assertEqual(create_backend().kind,'ollama')
        self.assertEqual(create_backend({'backend':'llamacpp'}).kind,'llamacpp')
        with self.assertRaises(ConfigurationError): create_backend({'backend':'invalid'})
        with self.assertRaises(UnsupportedOperation): self.make(Mock()).vision(InferenceRequest())
        with self.assertRaises(UnsupportedOperation): self.make(Mock()).embed(InferenceRequest())

    def test_missing_executable_is_configuration_error(self):
        manager=LlamaProcessManager(None,None,probe=lambda:False,port_probe=lambda *a:False)
        with self.assertRaises(ConfigurationError): manager.start()

    def test_existing_external_process_not_stopped(self):
        manager=LlamaProcessManager(None,None,probe=lambda:True)
        self.assertEqual(manager.start(),'external')
        self.assertFalse(manager.stop())

    def test_crash_and_controlled_recovery(self):
        with patch.object(Path, 'is_file', return_value=True), patch('inference_backend.validate_model_artifacts'):
            executable=Path('llama-server.exe')
            model=Path('small.gguf')
            processes=[FakeProcess(),FakeProcess()]
            popen=Mock(side_effect=processes)
            manager=LlamaProcessManager(str(executable),str(model),probe=lambda:False,port_probe=lambda *a:False,popen=popen,max_starts=2,recovery_interval=0)
            self.assertEqual(manager.start(),'started')
            processes[0].returncode=23
            with self.assertRaisesRegex(ProcessFailed,'23'): manager.raise_if_failed('r')
            self.assertEqual(manager.start(),'started')
            processes[1].returncode=24
            with self.assertRaises(ProcessFailed): manager.start()
            self.assertEqual(popen.call_count,2)
            self.assertTrue(manager.stop())

    def test_kernel_not_imported_or_started_by_factory(self):
        import sys
        before=sys.modules.get('BRAINNET')
        create_backend({'backend':'llamacpp'})
        self.assertIs(sys.modules.get('BRAINNET'), before)


class TestSupervisorAddendum(unittest.TestCase):
    def manager(self, processes, **kwargs):
        popen = Mock(side_effect=processes)
        manager = LlamaProcessManager('independent/llama-server.exe', 'small.gguf',
            probe=lambda: False, port_probe=lambda *args: False, popen=popen, **kwargs)
        checker = patch('inference_backend.validate_model_artifacts')
        checker.start()
        self.addCleanup(checker.stop)
        return manager, popen

    @patch.object(Path, 'is_file', return_value=True)
    def test_repeated_crashes_degraded_with_history(self, _):
        processes = [FakeProcess(), FakeProcess()]
        manager, popen = self.manager(processes, max_starts=2, recovery_interval=0, version='test')
        manager.start()
        processes[0].returncode = 10
        self.assertEqual(manager.status()['state'], 'crashed')
        manager.start()
        processes[1].returncode = 11
        with self.assertRaises(ProcessFailed): manager.start()
        status = manager.status()
        self.assertEqual((status['state'], status['exit_code'], status['reason']), ('degraded', 11, 'restart_limit'))
        self.assertEqual((status['pid'], status['version'], status['backend']), (12345, 'test', 'llamacpp'))
        self.assertEqual(popen.call_count, 2)
        self.assertTrue(any(e['event'] == 'process_exit' for e in status['events']))

    def test_port_occupied_does_not_start_or_kill(self):
        manager = LlamaProcessManager(None, None, probe=lambda: False, port_probe=lambda *a: True, popen=Mock())
        with self.assertRaises(BackendUnavailable): manager.start()
        self.assertEqual(manager.status()['reason'], 'port_occupied')
        manager._popen.assert_not_called()
        self.assertFalse(manager.stop())

    @patch.object(Path, 'is_file', return_value=False)
    def test_missing_model_has_specific_error(self, _):
        with patch.object(Path, 'is_file', side_effect=[True, False]):
            manager, popen = self.manager([], recovery_interval=0)
            with self.assertRaises(ModelUnavailable): manager.start()
            popen.assert_not_called()

    @patch.object(Path, 'is_file', return_value=True)
    def test_vulkan_startup_exit_is_recorded(self, _):
        p = FakeProcess()
        manager, _ = self.manager([p], device='vulkan', max_starts=1)
        manager.start()
        manager._recent.append('Vulkan initialization failed')
        p.returncode = 7
        status = manager.status()
        self.assertEqual(status['reason'], 'vulkan_error_reported')
        self.assertEqual(status['exit_code'], 7)
        self.assertEqual(status['state'], 'degraded')

    @patch.object(Path, 'is_file', return_value=True)
    def test_transient_failure_waits_then_recovers(self, _):
        now = [100.0]
        p1, p2 = FakeProcess(), FakeProcess()
        manager, popen = self.manager([p1, p2], clock=lambda: now[0], recovery_interval=5)
        manager.start()
        p1.returncode = 1
        with self.assertRaises(ProcessFailed): manager.start()
        self.assertEqual(manager.status()['state'], 'recovery_wait')
        self.assertEqual(popen.call_count, 1)
        now[0] += 5
        self.assertEqual(manager.start(), 'started')
        self.assertEqual(popen.call_count, 2)

    def test_ports_and_ollama_executable_forbidden(self):
        for port in (11434, 11435):
            with self.subTest(port=port), self.assertRaises(ConfigurationError):
                LlamaProcessManager(None, None, endpoint=f'http://127.0.0.1:{port}')
            with self.assertRaises(ConfigurationError):
                create_backend({'backend':'llamacpp', 'endpoint':f'http://127.0.0.1:{port}'})
        import os
        path = Path(os.environ.get('LOCALAPPDATA', '')) / 'Programs' / 'Ollama' / 'lib' / 'ollama' / 'llama-server.exe'
        manager = LlamaProcessManager(str(path), 'model.gguf', probe=lambda:False, port_probe=lambda *a:False)
        with patch.object(Path, 'is_file', return_value=True), self.assertRaises(ConfigurationError):
            manager.start()

    def test_multimodal_artifacts_independent_size_and_hash(self):
        import hashlib
        with tempfile.TemporaryDirectory() as root:
            model=Path(root)/'model.gguf'
            projector=Path(root)/'mmproj.gguf'
            model.write_bytes(b'GGUFmodel')
            projector.write_bytes(b'GGUFprojector')
            arguments=dict(require_vision=True,
                expected_model_size=model.stat().st_size,
                expected_projector_size=projector.stat().st_size,
                expected_model_sha256=hashlib.sha256(model.read_bytes()).hexdigest(),
                expected_projector_sha256=hashlib.sha256(projector.read_bytes()).hexdigest())
            result=validate_model_artifacts(str(model),str(projector),**arguments)
            self.assertFalse(result['compatibility_verified'])
            for key,bad in (('expected_model_size',99),('expected_projector_size',99),
                            ('expected_model_sha256','0'*64),('expected_projector_sha256','0'*64)):
                with self.subTest(key=key),self.assertRaises(ConfigurationError):
                    validate_model_artifacts(str(model),str(projector),**{**arguments,key:bad})
            with self.assertRaises(ConfigurationError):
                validate_model_artifacts(str(model), expected_projector_sha256='0'*64)

    def test_artifacts_checked_separately(self):
        with patch.object(Path, 'is_file', return_value=True), patch.object(Path, 'open', side_effect=lambda *args, **kwargs: io.BytesIO(b'GGUFfake')):
            with self.assertRaises(ConfigurationError): validate_model_artifacts('m.gguf', require_vision=True)
            with self.assertRaises(ConfigurationError): validate_model_artifacts('m.gguf', require_template=True)
            result = validate_model_artifacts('m.gguf', 'mmproj.gguf', require_vision=True)
            self.assertFalse(result['compatibility_verified'])
            self.assertEqual(result['projector'], 'mmproj.gguf')
            with patch.object(Path, 'read_text', return_value='{{ messages }}'):
                result = validate_model_artifacts('m.gguf', 'mmproj.gguf', 'chat.jinja', require_vision=True, require_template=True)
                self.assertTrue(result['template_present'])

    def test_requested_shutdown_recorded(self):
        p = FakeProcess()
        manager, _ = self.manager([p], recovery_interval=0)
        with patch.object(Path, 'is_file', return_value=True): manager.start()
        self.assertTrue(manager.stop())
        self.assertEqual(manager.status()['reason'], 'requested_shutdown')
        self.assertTrue(p.terminated)
        events = [e['event'] for e in manager.status()['events']]
        self.assertIn('STOP_REQUESTED', events)
        self.assertIn('FORCED_TERMINATION', events)
        self.assertNotIn('STOPPED_GRACEFULLY', events)
        self.assertNotIn('PROCESS_FAILED', events)

    @patch.object(Path, 'is_file', return_value=True)
    def test_unexpected_exit_recorded_as_process_failed(self, _):
        p = FakeProcess()
        manager, _ = self.manager([p], recovery_interval=0)
        manager.start()
        p.returncode = 1
        events = [e['event'] for e in manager.status()['events']]
        self.assertIn('PROCESS_FAILED', events)
        self.assertNotIn('STOP_REQUESTED', events)

    def test_absent_gpu_counter_is_unknown(self):
        import importlib.util
        script = Path(__file__).resolve().parent.parent / 'llama_cpp_independent' / 'b12255' / 'benchmark_003c1.py'
        if not script.is_file():
            self.skipTest('Benchmark local b12255 não distribuído no checkout; verificar no Windows equipado.')
        spec = importlib.util.spec_from_file_location('benchmark_003c1', script)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        with patch.object(module.subprocess, 'run', return_value=Mock(returncode=0, stdout='')):
            self.assertEqual(module.gpu_memory(123), 'UNKNOWN')


if __name__ == '__main__': unittest.main()


def test_ollama_visual_schema_is_sent_as_format_not_plain_json():
    from visual_scene import visual_output_schema
    schema=visual_output_schema()
    opener=Mock(return_value=Response(json.dumps({'response':'{}','done':True}).encode()))
    backend=HTTPInferenceBackend('http://127.0.0.1:11435','m','ollama',opener=opener)
    backend.generate(InferenceRequest(prompt='componha',json_output=True,json_schema=schema))
    sent=json.loads(opener.call_args.args[0].data)
    assert sent['format']==schema and sent['options']['temperature']==0
    backend.generate(InferenceRequest(prompt='converse',json_output=True))
    assert json.loads(opener.call_args.args[0].data)['format']=='json'


def test_visual_stream_observes_shared_task_cancellation():
    from threading import Event
    event=Event()
    response=Response(lines=[b'{"response":"{","done":false}\n',b'{"response":"}","done":true}\n'])
    backend=HTTPInferenceBackend('http://127.0.0.1:11435','m','ollama',opener=Mock(return_value=response))
    iterator=backend.stream_events(InferenceRequest(prompt='compose',request_id='visual-cancel',
        json_output=True,cancellation_event=event))
    assert next(iterator)=={'channel':'CONTENT','text':'{'}
    event.set()
    with unittest.TestCase().assertRaises(InferenceCancelled):
        next(iterator)
    assert not backend.cancel('visual-cancel')

def test_visual_stream_cancelled_before_request_never_dispatches():
    from threading import Event
    event=Event();event.set()
    opener=Mock()
    backend=HTTPInferenceBackend('http://127.0.0.1:11435','m','ollama',opener=opener)
    with unittest.TestCase().assertRaises(InferenceCancelled):
        list(backend.stream_events(InferenceRequest(prompt='compose',cancellation_event=event)))
    opener.assert_not_called()


def test_invalid_backend_response_shapes_are_typed_and_release_request():
    cases=[
        ('ollama',False,[]),
        ('ollama',False,{'error':'fixture','done':True,'response':'ignored'}),
        ('ollama',True,{'done':True,'message':None}),
        ('llamacpp',True,{'choices':[{'message':[]}]}),
    ]
    for kind,chat,data in cases:
        backend=HTTPInferenceBackend('http://127.0.0.1:11435','m',kind,
            opener=Mock(return_value=Response(json.dumps(data).encode())))
        req=InferenceRequest(prompt='x',messages=[{'role':'user','content':'x'}],request_id='shape')
        with unittest.TestCase().assertRaises(InvalidResponse) as error:
            (backend.chat if chat else backend.generate)(req)
        assert error.exception.request_id=='shape'
        assert not backend.cancel('shape')


def test_invalid_backend_stream_shapes_never_emit_completion():
    cases=[
        ('ollama',False,b'\xff\n'),
        ('ollama',False,b'[DONE]\n'),
        ('ollama',False,b'null\n'),
        ('ollama',False,b'{"error":"fixture","done":true}\n'),
        ('ollama',True,b'{"message":null,"done":true}\n'),
        ('ollama',False,b'{"response":0,"done":true}\n'),
        ('llamacpp',True,b'{"choices":[]}\n'),
        ('llamacpp',True,b'{"choices":[{"delta":[],"finish_reason":"stop"}]}\n'),
    ]
    for kind,chat,line in cases:
        backend=HTTPInferenceBackend('http://127.0.0.1:11435','m',kind,
            opener=Mock(return_value=Response(lines=[line])))
        req=InferenceRequest(prompt='x',messages=[{'role':'user','content':'x'}],request_id='shape-stream')
        received=[]
        with unittest.TestCase().assertRaises(InvalidResponse) as error:
            for event in backend.stream_events(req,chat=chat):
                received.append(event)
        assert error.exception.request_id=='shape-stream'
        assert not received and not backend.cancel('shape-stream')


def test_c3_default_inference_transport_has_no_proxy_or_redirect():
    from urllib.request import Request,ProxyHandler
    from urllib.error import HTTPError
    from inference_backend import NoRedirect,local_http_opener
    with patch("inference_backend.build_opener") as build:
        opener=local_http_opener()
        proxy,redirect=build.call_args.args
        assert isinstance(proxy,ProxyHandler) and proxy.proxies=={}
        assert isinstance(redirect,NoRedirect)
        assert opener is build.return_value.open
        backend=HTTPInferenceBackend("http://127.0.0.1:11435","qwen2.5:7b","ollama")
        assert backend._opener is build.return_value.open
    req=Request("http://127.0.0.1:11435/api/generate")
    for status in (301,302,303,307,308):
        with unittest.TestCase().assertRaises(HTTPError) as error:
            NoRedirect().redirect_request(req,None,status,"redirect",{},"https://example.invalid")
        assert error.exception.code==status


def test_llama_external_health_uses_same_local_transport():
    from unittest.mock import MagicMock
    response=MagicMock()
    response.__enter__.return_value.status=200
    opener=Mock(return_value=response)
    manager=LlamaProcessManager(None,None,port_probe=lambda *a:False)
    with patch("inference_backend.local_http_opener",return_value=opener):
        assert manager.start()=="external"
    assert opener.call_args.args[0].full_url=="http://127.0.0.1:8080/health"
    assert opener.call_args.kwargs["timeout"]==2


def test_c3_reported_ollama_model_mismatch_rejected_before_content():
    for chat in (False,True):
        for reported in ("another:latest",None,True,""):
            payload={"model":reported,"done":True}
            payload.update({"message":{"content":"wrong"}} if chat else {"response":"wrong"})
            raw=json.dumps(payload).encode()
            opener=Mock(return_value=Response(raw))
            backend=HTTPInferenceBackend("http://127.0.0.1:11435","qwen2.5:1.5b","ollama",opener=opener)
            req=InferenceRequest(prompt="x",messages=[{"role":"user","content":"x"}],request_id="identity")
            with unittest.TestCase().assertRaises(InvalidResponse) as err:
                (backend.chat if chat else backend.generate)(req)
            assert err.exception.request_id=="identity" and not backend.cancel("identity")
            opener.return_value=Response(lines=[raw+b'\n'])
            received=[]
            with unittest.TestCase().assertRaises(InvalidResponse):
                for event in backend.stream_events(req,chat=chat):
                    received.append(event)
            assert not received and not backend.cancel("identity")


def test_c3_ollama_stream_model_change_prevents_completion():
    opener=Mock(return_value=Response(lines=[
        b'{"model":"qwen2.5:1.5b","response":"first","done":false}\n',
        b'{"model":"different","response":"wrong","done":true}\n',
    ]))
    backend=HTTPInferenceBackend("http://127.0.0.1:11435","qwen2.5:1.5b","ollama",opener=opener)
    req=InferenceRequest(prompt="x",request_id="changed")
    received=[]
    with unittest.TestCase().assertRaises(InvalidResponse):
        for event in backend.stream_events(req): received.append(event)
    assert received==[{"channel":"CONTENT","text":"first"}]
    assert not backend.cancel("changed")


def test_c3_ollama_generation_preserves_tag_and_legacy_compatibility():
    for model,reply in (
        ("qwen2.5",{"model":"qwen2.5:latest"}),
        ("qwen2.5:1.5b",{"model":"qwen2.5:1.5b"}),
        ("qwen2.5:1.5b",{}),
    ):
        payload={"response":"fixture","done":True,**reply}
        opener=Mock(return_value=Response(json.dumps(payload).encode()))
        backend=HTTPInferenceBackend("http://127.0.0.1:11435",model,"ollama",opener=opener)
        result=backend.generate(InferenceRequest(prompt="x"))
        assert result.text=="fixture" and result.model==model


def test_c3_reported_output_overrun_never_confirms_generation():
    for kind in ("ollama","llamacpp"):
        for chat in (False,True):
            if kind=="ollama":
                data={"done":True,"eval_count":5,"prompt_eval_count":50}
                data.update({"message":{"content":"fixture"}} if chat else {"response":"fixture"})
            else:
                data={"usage":{"completion_tokens":5,"prompt_tokens":50}}
                data.update({"choices":[{"message":{"content":"fixture"}}]} if chat else {"content":"fixture"})
            backend=HTTPInferenceBackend("http://127.0.0.1:8080","m",kind,
                opener=Mock(return_value=Response(json.dumps(data).encode())))
            req=InferenceRequest(prompt="x",messages=[{"role":"user","content":"x"}],
                                 max_tokens=4,request_id="overrun")
            with unittest.TestCase().assertRaises(InvalidResponse) as err:
                (backend.chat if chat else backend.generate)(req)
            assert err.exception.request_id=="overrun" and not backend.cancel("overrun")


def test_c3_stream_overrun_does_not_emit_completed_receipt():
    for chat in (False,True):
        payload={"done":True,"eval_count":5}
        payload.update({"message":{"content":"fixture"}} if chat else {"response":"fixture"})
        backend=HTTPInferenceBackend("http://127.0.0.1:11435","m","ollama",
            opener=Mock(return_value=Response(lines=[json.dumps(payload).encode()+b'\n'])))
        req=InferenceRequest(prompt="x",messages=[{"role":"user","content":"x"}],
                             max_tokens=4,request_id="overrun-stream")
        events=[]
        with unittest.TestCase().assertRaises(InvalidResponse):
            for item in backend.stream_events(req,chat=chat):events.append(item)
        assert all(item["channel"]!="OPERATIONAL" for item in events)
        assert not backend.cancel("overrun-stream")


def test_c3_output_budget_does_not_count_prompt_tokens_or_unknown_usage():
    for count in (4,None,True):
        backend=HTTPInferenceBackend("http://127.0.0.1:11435","m","ollama",
            opener=Mock(return_value=Response(json.dumps({"response":"fixture","done":True,
                "eval_count":count,"prompt_eval_count":100}).encode())))
        result=backend.generate(InferenceRequest(prompt="x",max_tokens=4,request_id="boundary"))
        assert result.output_tokens==(4 if type(count) is int else None)
        assert result.input_tokens==100
        assert not backend.cancel("boundary")


def test_c3_complete_closes_retained_generator_explicitly():
    from inference_backend import InferenceResult
    for chat in (False,True):
        backend=HTTPInferenceBackend("http://127.0.0.1:11435","m","ollama")
        closed=[]
        def generate():
            try:
                yield InferenceResult("fixture","m","fixture","ollama")
            finally:
                closed.append(True)
        retained=generate()
        with patch.object(backend,"_run",return_value=retained):
            result=(backend.chat if chat else backend.generate)(InferenceRequest(prompt="x"))
        assert result.text=="fixture" and closed==[True]


def test_c3_closure_http_dispatch_preserves_deadline_and_cancellation():
    from inference_backend import EmbeddingRequest
    import threading
    import inference_backend as ib
    for mode in ("generate","chat","stream_events","embed"):
        for scenario in ("remaining","expired","cancelled"):
            clock=[100.]
            stop=threading.Event()
            model="all-minilm:latest" if mode=="embed" else "qwen2.5:1.5b"
            payload={"model":model,"response":"ok","message":{"content":"ok"},
                     "done":True,"done_reason":"stop","eval_count":1,"prompt_eval_count":2}
            if mode=="embed":
                payload={"model":model,"embeddings":[[1.,0.]],"prompt_eval_count":2}
            raw=json.dumps(payload).encode()
            class BoundedResponse(Response):
                def read(self,*args):return self.data
            opener=Mock(return_value=BoundedResponse(raw,lines=[raw+b"\n"]))
            backend=HTTPInferenceBackend("http://127.0.0.1:11435",model,"ollama",opener=opener)
            req=(EmbeddingRequest(inputs=("x",),timeout=5.,request_id="closure",cancellation_event=stop)
                 if mode=="embed" else InferenceRequest(prompt="x",messages=[{"role":"user","content":"x"}],
                     timeout=5.,request_id="closure",cancellation_event=stop))
            original=ib.Request
            def prepare(*args,**kwargs):
                clock[0]+=5. if scenario=="expired" else 2.
                if scenario=="cancelled":stop.set()
                return original(*args,**kwargs)
            def run():
                result=getattr(backend,mode)(req)
                return list(result) if mode=="stream_events" else result
            with patch("inference_backend.time.monotonic",side_effect=lambda:clock[0]),patch("inference_backend.Request",side_effect=prepare):
                if scenario=="remaining":
                    run()
                    assert opener.call_args.kwargs["timeout"]==3.
                else:
                    with unittest.TestCase().assertRaises(InferenceCancelled if scenario=="cancelled" else InferenceTimeout):
                        run()
                    opener.assert_not_called()
            assert not backend.cancel("closure")


def test_compact_intent_uses_complete_chat_response_without_native_thinking():
    from intent_translation import schema
    model='qwen3.5:0.8b'
    data={'model':model,'message':{'content':'{"effect":"observe_screen","kind":"digital","target":"monitor 1"}'},
          'done':True,'done_reason':'stop','eval_count':20}
    opener=Mock(return_value=Response(json.dumps(data).encode()))
    backend=HTTPInferenceBackend('http://127.0.0.1:11435',model,'ollama',opener=opener)
    result=backend.chat(InferenceRequest(messages=[{'role':'user','content':'fixture'}],
        json_schema=schema(),json_output=True,think=False,max_tokens=128,context_tokens=4096))
    payload=json.loads(opener.call_args.args[0].data)
    assert opener.call_args.args[0].full_url.endswith('/api/chat')
    assert payload['stream'] is False and payload['think'] is False
    assert payload['format']==schema() and payload['options']['num_predict']==128
    assert json.loads(result.text)['effect']=='observe_screen'


def test_router_encoder_cpu_only_option_preserves_local_embed_transport():
    from inference_backend import EmbeddingRequest
    model='all-minilm:latest'
    payload={'model':model,'embeddings':[[1.,0.],[0.,1.]],'prompt_eval_count':4}
    opener=Mock(return_value=Response(json.dumps(payload).encode()))
    backend=HTTPInferenceBackend('http://127.0.0.1:11435',model,'ollama',opener=opener)
    r=backend.embed(EmbeddingRequest(inputs=('teste','perfil'),model=model,cpu_only=True))
    body=json.loads(opener.call_args.args[0].data)
    assert body['options']=={'num_gpu':0} and body['truncate'] is False
    assert r.vectors==((1.,0.),(0.,1.))


def test_text_cpu_only_options_and_lease():
    from inference_backend import HTTPInferenceBackend,InferenceRequest,ConfigurationError
    import pytest
    backend=HTTPInferenceBackend('http://127.0.0.1:11435','brainnet-qwen3:0.6b-q8','ollama')
    _,body,_=backend._payload(InferenceRequest(messages=[{'role':'user','content':'teste'}],cpu_only=True,cpu_threads=8,context_tokens=4096,keep_alive=600,think=False),True,False)
    assert body['options']['num_gpu']==0 and body['options']['num_thread']==8 and body['options']['num_ctx']==4096
    assert body['keep_alive']==600 and body['think'] is False
    with pytest.raises(ConfigurationError):backend._payload(InferenceRequest(prompt='x',cpu_only=True,cpu_threads=99),False,False)
