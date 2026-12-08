"""Windows-only smoke: native UIA on our own disposable test window.
No operator desktop, input automation, model or operational database.
"""
import json
import os
from pathlib import Path
import sqlite3
from contextlib import closing
import subprocess
import sys
import tempfile
import time


def fixture(ready):
    import win32api
    import win32con
    import win32gui
    instance = win32api.GetModuleHandle(None)
    cls = win32gui.WNDCLASS()
    cls.hInstance = instance
    cls.lpszClassName = 'BrainnetNativeSmokeFixture'
    cls.lpfnWndProc = win32gui.DefWindowProc
    atom = win32gui.RegisterClass(cls)
    hwnd = win32gui.CreateWindow(atom, 'Brainnet native fixture',
        win32con.WS_POPUP | win32con.WS_BORDER, 40, 40, 320, 160,
        0, 0, instance, None)
    win32gui.CreateWindow('BUTTON', 'PRIVATE_FIXTURE_LABEL',
        win32con.WS_CHILD | win32con.WS_VISIBLE | win32con.BS_PUSHBUTTON,
        20, 20, 180, 40, hwnd, 0, instance, None)
    # A second, inert control exercises structural edit-field recognition.
    # Its synthetic contents are never requested by our read-only scanner.
    win32gui.CreateWindow('EDIT', 'PRIVATE_FIXTURE_EDIT_VALUE',
        win32con.WS_CHILD | win32con.WS_VISIBLE | win32con.WS_BORDER | win32con.ES_AUTOHSCROLL,
        20, 80, 240, 28, hwnd, 0, instance, None)
    win32gui.ShowWindow(hwnd, win32con.SW_SHOWNOACTIVATE)
    win32gui.UpdateWindow(hwnd)
    ready.write_text(json.dumps({'hwnd': int(hwnd), 'pid': os.getpid()}), encoding='utf-8')
    win32gui.PumpMessages()


def functional_fixture(ready):
    """Only synthetic labels and an empty edit; no input handlers or web service."""
    import win32api
    import win32con
    import win32gui
    instance=win32api.GetModuleHandle(None)
    cls=win32gui.WNDCLASS()
    cls.hInstance=instance
    cls.lpszClassName='BrainnetFunctionalSmokeFixture'
    cls.lpfnWndProc=win32gui.DefWindowProc
    atom=win32gui.RegisterClass(cls)
    hwnd=win32gui.CreateWindow(atom,'Brainnet functional fixture',
        win32con.WS_POPUP | win32con.WS_BORDER,40,40,360,160,0,0,instance,None)
    label=win32gui.CreateWindow('STATIC','&Mensagem',
        win32con.WS_CHILD | win32con.WS_VISIBLE | win32con.WS_GROUP,
        20,20,200,24,hwnd,101,instance,None)
    edit=win32gui.CreateWindow('EDIT','',
        win32con.WS_CHILD | win32con.WS_VISIBLE | win32con.WS_BORDER |
        win32con.WS_TABSTOP | win32con.ES_AUTOHSCROLL,
        20,50,210,32,hwnd,102,instance,None)
    button=win32gui.CreateWindow('BUTTON','Enviar',
        win32con.WS_CHILD | win32con.WS_VISIBLE | win32con.WS_TABSTOP | win32con.BS_PUSHBUTTON,
        240,50,90,32,hwnd,103,instance,None)
    # Explicit native sibling ordering for the standard static/edit label.
    flags=win32con.SWP_NOMOVE | win32con.SWP_NOSIZE | win32con.SWP_NOACTIVATE
    win32gui.SetWindowPos(label,win32con.HWND_TOP,0,0,0,0,flags)
    win32gui.SetWindowPos(edit,label,0,0,0,0,flags)
    win32gui.SetWindowPos(button,edit,0,0,0,0,flags)
    win32gui.ShowWindow(hwnd,win32con.SW_SHOWNOACTIVATE)
    win32gui.UpdateWindow(hwnd)
    temp=ready.with_suffix('.tmp')
    temp.write_text(json.dumps({'hwnd':int(hwnd),'pid':os.getpid()}),encoding='utf-8')
    temp.replace(ready)
    win32gui.PumpMessages()


def run_functional():
    from perception_eye import PerceptionEye,HAS_UIA_NATIVE
    from uia_chat_readonly import inspect_window,window_binding,observation_fresh
    from situated_desktop_intent import candidates
    from situated_scene_context import native_functional_context,scene_context,functional_prompt_context,reobserve_native_function
    from adaptive_resource_controller import SharedTaskBudget,ExecutionLimits
    from threading import Event
    from types import SimpleNamespace
    from unittest.mock import Mock
    if os.name!='nt' or not HAS_UIA_NATIVE:
        raise RuntimeError('WINDOWS_NATIVE_REQUIRED')
    with tempfile.TemporaryDirectory(prefix='brainnet-functional-smoke-') as tmp:
        ready=Path(tmp)/'ready.json'
        proc=subprocess.Popen([sys.executable,str(Path(__file__).resolve()),
                               '--functional-fixture',str(ready)])
        try:
            deadline=time.monotonic()+20
            while not ready.is_file():
                if proc.poll() is not None or time.monotonic()>=deadline:
                    raise RuntimeError('FUNCTIONAL_FIXTURE_UNAVAILABLE')
                time.sleep(.05)
            ids=json.loads(ready.read_text(encoding='utf-8'))
            assert ids['pid']==proc.pid
            binding=window_binding(inspect_window(ids['hwnd']))
            assert binding and binding['pid']==proc.pid and proc.poll() is None
            window={**binding,'app':'synthetic-fixture'}
            started=time.monotonic()
            # The only sensitive-property read is the exact disposable fixture
            # with artificial labels, never an operator or external window.
            eye=PerceptionEye.__new__(PerceptionEye)
            rows=eye.scan_uia_properties(ids['hwnd'],max_controls=20,include_sensitive=True)
            assert window_binding(inspect_window(ids['hwnd']))==binding
            assert observation_fresh(started,time.monotonic())
            assert 0<len(rows)<20 and all(r.get('process_id')==proc.pid for r in rows)
            controls=candidates(rows,window,{},'','focus_field','text_entry')
            functions=native_functional_context(window,rows,controls)
            scene=scene_context(window,rows,controls)
            projected=functional_prompt_context(functions)
            supported=[k for k,v in projected.items() if v['concept']=='message_composer']
            report=dict(schema='brainnet.native.functional_context_smoke.v1',
                native_fixture=True,real_uia=True,synthetic_labels=True,
                observed_count=len(rows),editable_candidates=len(controls),
                supported_count=len(supported),graph_present=scene is not None,
                edit_name_observed=any(r.get('control_type')=='EditControl' and
                    'mensagem' in str(r.get('name') or '').casefold() for r in rows),
                send_name_observed=any(r.get('control_type')=='ButtonControl' and
                    'enviar' in str(r.get('name') or '').casefold() for r in rows),
                no_authority=all(v.get('action_authorized') is False and
                    v.get('semantic_verified') is False for v in projected.values()),
                elapsed_ms=(time.monotonic()-started)*1000)
            print(json.dumps(report,allow_nan=False),flush=True)
            assert report['edit_name_observed'] and report['send_name_observed']
            assert len(controls)==1 and len(supported)==1
            ref=supported[0]
            assert 'send_affordance' in projected[ref]['evidence']
            assert scene and scene['action_authorized'] is False and not scene['partial']
            assert any(n['ref']==ref and n['kind']=='Textbox' for n in scene['nodes'])
            assert report['no_authority']
            assert all(set(v)<= {'concept','evidence','sources','semantic_verified','action_authorized'}
                       for v in projected.values())
            # Controlled removal of the send-label evidence must not retain
            # the composer hypothesis just because the same field is editable.
            reduced=[{**r,'name':''} if r.get('control_type')=='ButtonControl' else dict(r)
                     for r in rows]
            negative=native_functional_context(window,reduced,controls)
            assert negative[ref]['concept']!='message_composer'
            assert window_binding(inspect_window(ids['hwnd']))==binding
            assert observation_fresh(started,time.monotonic())
            print(json.dumps({'schema':'brainnet.native.functional_context_check.v1',
                'native_positive':True,'synthetic_negative_perturbation':True,
                'no_authority':True,'real_input_executed':False},allow_nan=False),flush=True)

            # Reuse the real pre-action observer; the host is only a minimal
            # fixture, and the wrapper counts calls to the real UIA provider.
            budget=SharedTaskBudget('native-functional-reobserve','BALANCED',
                time.monotonic()+30,Event(),ExecutionLimits(1,0,0,0))
            def bounded_scan(hwnd,**kwargs):
                assert hwnd==ids['hwnd'] and proc.poll() is None
                assert window_binding(inspect_window(hwnd))==binding
                assert kwargs=={'max_controls':1200,'max_depth':24}
                return eye.scan_uia_properties(hwnd,**kwargs)
            scanner=Mock(side_effect=bounded_scan)
            host=SimpleNamespace(_kernel=SimpleNamespace(
                eye=SimpleNamespace(scan_uia_properties=scanner),vision=None))
            start=time.monotonic()
            fresh=reobserve_native_function(host,window,controls[ref],
                'message_composer',budget)
            elapsed=(time.monotonic()-start)*1000
            assert fresh and fresh['concept']=='message_composer'
            assert fresh['semantic_verified'] is False and fresh['action_authorized'] is False
            assert 'send_affordance' in fresh['evidence']
            scanner.assert_called_once_with(ids['hwnd'],max_controls=1200,max_depth=24)
            # Only terminate our own fixture. An old descriptor must not
            # acquire new evidence or authorize anything after native loss.
            proc.terminate()
            proc.wait(timeout=10)
            assert inspect_window(ids['hwnd']) is None
            lost=reobserve_native_function(host,window,controls[ref],
                'message_composer',budget)
            assert lost is None
            assert scanner.call_count==1
            assert budget.snapshot()['inference_calls_used']==0
            print(json.dumps(dict(schema='brainnet.native.functional_reobservation.v1',
                native_fixture=True,real_uia=True,host_minimal=True,
                current_hypothesis='message_composer',semantic_verified=False,
                action_authorized=False,elapsed_ms=elapsed,
                native_window_absent=True,stale_hypothesis_rejected=True,
                new_scans_after_loss=0,inference_calls=0,
                real_input_executed=False),allow_nan=False),flush=True)
        finally:
            if proc.poll() is None:
                proc.terminate()
            proc.wait(timeout=10)


def logical_dump(path):
    with closing(sqlite3.connect(path)) as con:
        return tuple(con.iterdump())


def run():
    if os.name != 'nt':
        raise RuntimeError('WINDOWS_NATIVE_REQUIRED')
    from moac_conceptual_memory import ConceptualIndex, PUBLIC_SCOPE
    from moac_semantic import source_candidates
    from perception_eye import PerceptionEye, HAS_UIA_NATIVE
    from uia_chat_readonly import inspect_window, scan_explicit_concept, scan_explicit_window
    from ui_world_model import observe_explicit_window_world
    if not HAS_UIA_NATIVE:
        raise RuntimeError('UIA_PROVIDER_UNAVAILABLE')
    with tempfile.TemporaryDirectory(prefix='brainnet-native-smoke-') as tmp:
        root = Path(tmp)
        path, ready = root/'fixture.sqlite', root/'ready.json'
        index = ConceptualIndex(path)
        source = {'title':'Button', 'url':'https://pt.wikipedia.org/?oldid=12345',
                  'extract':'Button é um controle de interface.'}
        candidates, _ = source_candidates([source], PUBLIC_SCOPE)
        assert candidates and index.ingest_public(PUBLIC_SCOPE, source, candidates,
            origin_scope='native-fixture')['added'] == 1
        before = logical_dump(path)
        proc = subprocess.Popen([sys.executable, str(Path(__file__).resolve()),
                                 '--fixture', str(ready)])
        try:
            deadline = time.monotonic()+20
            while not ready.is_file():
                if proc.poll() is not None:
                    raise RuntimeError('FIXTURE_EXITED')
                if time.monotonic() >= deadline:
                    raise RuntimeError('FIXTURE_START_TIMEOUT')
                time.sleep(.05)
            ids = json.loads(ready.read_text(encoding='utf-8'))
            assert ids['pid'] == proc.pid
            native = inspect_window(ids['hwnd'])
            if not native or native['pid'] != proc.pid:
                raise RuntimeError('FIXTURE_NATIVE_WINDOW_UNAVAILABLE')
            eye = PerceptionEye.__new__(PerceptionEye)
            calls = []
            def scan(hwnd, **kwargs):
                assert hwnd == ids['hwnd'] and kwargs == {'max_controls':100,'include_sensitive':False}
                rows = eye.scan_uia_properties(hwnd, **kwargs)
                calls.append({'row_count':len(rows), 'button_count':sum(
                    r.get('control_type')=='ButtonControl' for r in rows),
                    'edit_count':sum(r.get('control_type')=='EditControl' for r in rows),
                    'sensitive_absent':all(r.get('name') is None and r.get('automation_id') is None for r in rows),
                    'edit_sensitive_absent':all(r.get('value_readonly') is None and r.get('keyboard_focusable') is None and r.get('is_password') is None for r in rows if r.get('control_type')=='EditControl')})
                assert calls[-1]['sensitive_absent']
                return rows
            start = time.perf_counter()
            result = scan_explicit_concept(ids['hwnd'], proc.pid, 'button', scanner=scan,
                provider_available=HAS_UIA_NATIVE, index=ConceptualIndex(path,read_only=True),
                check_active=lambda:None, scope_allowed=lambda:True)
            elapsed_ms = (time.perf_counter()-start)*1000
            same = logical_dump(path)==before
            report = dict(schema='brainnet.native.perception_hmem_smoke.v1',
                native_fixture=True, real_uia=True, synthetic_knowledge=True,
                host_callbacks_simulated=True, status=result.get('status'),
                scans=calls, elapsed_ms=elapsed_ms, database_unchanged=same,
                structural_verified=result.get('structural_verified',False),
                action_authorized=result.get('action_authorized'),
                facts_verified=result.get('facts_verified'),
                inference_calls=result.get('inference_calls'),
                private_label_absent='PRIVATE_FIXTURE_LABEL' not in repr(result),
                expected_source=result.get('source_urls')==[source['url']],
                expected_phrase='controle de interface' in result.get('reply',''))
            print(json.dumps(report,ensure_ascii=True,allow_nan=False),flush=True)
            assert result['status']=='PERCEPTUAL_CONCEPT_READY'
            assert len(calls)==1 and calls[0]['button_count']==1
            assert calls[0]['edit_count']==1 and calls[0]['edit_sensitive_absent']
            assert 'PRIVATE_FIXTURE_EDIT_VALUE' not in repr(result)
            assert same and report['structural_verified'] and report['private_label_absent']
            assert report['expected_source'] and report['expected_phrase']
            assert report['action_authorized'] is False and report['facts_verified'] is False
            assert report['inference_calls']==0

            # Exercise the existing world-model consumer of this same native
            # fixture. Two generic controls do not identify a specific app;
            # require structural evidence, not a classified application.
            world_start = time.perf_counter()
            world = observe_explicit_window_world(ids['hwnd'], proc.pid,
                scanner=scan, provider_available=HAS_UIA_NATIVE)
            world_ms = (time.perf_counter()-world_start)*1000
            assert 'graph' in world and 'rows' not in world, world.get('status')
            assert world['control_count']==2 and world['kinds'].get('Button')==1
            assert world['kinds'].get('Textbox')==1
            assert calls[-1]['edit_count']==1 and calls[-1]['edit_sensitive_absent']
            assert world['action_authorized'] is False and world['execution_authorized'] is False
            assert world['learned'] is None and world['spatial_memory_updates']==0
            assert 'PRIVATE_FIXTURE_LABEL' not in repr(world)
            assert 'PRIVATE_FIXTURE_EDIT_VALUE' not in repr(world)
            assert len(calls)==2 and calls[-1]['button_count']==1 and logical_dump(path)==before
            print(json.dumps(dict(schema='brainnet.native.ui_world_smoke.v1',
                native_fixture=True, real_uia=True, world_status=world['status'],
                button_count=world['kinds']['Button'], textbox_count=world['kinds']['Textbox'],
                structural_edit_only=True, edit_sensitive_absent=True, graph_present=True,
                private_label_absent=True, implicit_learning=False,
                action_authorized=False, elapsed_ms=world_ms,
                database_unchanged=True),allow_nan=False),flush=True)

            # End only the disposable fixture process we created. The real HWND
            # must no longer be accepted, even with the prior exact PID.
            proc.terminate()
            proc.wait(timeout=10)
            assert inspect_window(ids['hwnd']) is None
            scan_count = len(calls)
            invalid = scan_explicit_window(ids['hwnd'], ids['pid'],
                scanner=scan, provider_available=HAS_UIA_NATIVE, keep_rows=True)
            assert invalid['status']=='TARGET_INVALID', invalid
            assert invalid['control_count'] is None and 'rows' not in invalid
            assert invalid['execution_authorized'] is False
            stale = scan_explicit_concept(ids['hwnd'], ids['pid'], 'button',
                scanner=scan, provider_available=HAS_UIA_NATIVE,
                index=ConceptualIndex(path,read_only=True),
                check_active=lambda:None, scope_allowed=lambda:True)
            # C2 now distinguishes confirmed native identity loss from
            # generic memory/inspection failure. Require the exact receipt.
            assert stale['status']=='CONTEXT_CHANGED', stale
            assert stale['identity_verified'] is False and stale['facts_verified'] is False
            assert stale['goal_verified'] is False and stale['semantic_learning_blocked'] is True
            assert stale['action_authorized'] is False and stale['dispatched'] is False
            assert not stale.get('source_urls') and 'controle de interface' not in stale['reply']
            lost_world = observe_explicit_window_world(ids['hwnd'], ids['pid'],
                scanner=scan, provider_available=HAS_UIA_NATIVE)
            assert lost_world['status']=='TARGET_INVALID', lost_world
            assert 'graph' not in lost_world and 'rows' not in lost_world
            assert lost_world['action_authorized'] is False and lost_world['execution_authorized'] is False
            assert len(calls)==scan_count and logical_dump(path)==before
            print(json.dumps(dict(schema='brainnet.native.context_loss.v1',
                native_context_loss=True, own_fixture_terminated=True,
                native_window_absent=True, raw_status=invalid['status'],
                concept_status=stale['status'], world_status=lost_world['status'],
                new_scans=len(calls)-scan_count,
                database_unchanged=True, action_authorized=False,
                host_callbacks_simulated=True),allow_nan=False),flush=True)
        finally:
            # Only stop the subprocess created by this test.
            if proc.poll() is None:
                proc.terminate()
            proc.wait(timeout=10)


if __name__ == '__main__':
    if len(sys.argv)==3 and sys.argv[1]=='--fixture':
        fixture(Path(sys.argv[2]))
    elif len(sys.argv)==3 and sys.argv[1]=='--functional-fixture':
        functional_fixture(Path(sys.argv[2]))
    elif len(sys.argv)==1:
        run()
        run_functional()
    else:
        raise SystemExit('invalid arguments')
