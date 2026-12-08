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
    win32gui.ShowWindow(hwnd, win32con.SW_SHOWNOACTIVATE)
    win32gui.UpdateWindow(hwnd)
    ready.write_text(json.dumps({'hwnd': int(hwnd), 'pid': os.getpid()}), encoding='utf-8')
    win32gui.PumpMessages()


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
                    'sensitive_absent':all(r.get('name') is None and r.get('automation_id') is None for r in rows)})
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
            assert same and report['structural_verified'] and report['private_label_absent']
            assert report['expected_source'] and report['expected_phrase']
            assert report['action_authorized'] is False and report['facts_verified'] is False
            assert report['inference_calls']==0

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
            # The concept consumer deliberately coalesces initial identity
            # errors with unavailable memory; the raw UIA receipt remains
            # TARGET_INVALID. Do not confuse the generic refusal with success.
            assert stale['status']=='CONTEXT_OR_MEMORY_UNAVAILABLE', stale
            assert stale['identity_verified'] is False and stale['facts_verified'] is False
            assert stale['goal_verified'] is False and stale['semantic_learning_blocked'] is True
            assert stale['action_authorized'] is False and stale['dispatched'] is False
            assert not stale.get('source_urls') and 'controle de interface' not in stale['reply']
            assert len(calls)==scan_count and logical_dump(path)==before
            print(json.dumps(dict(schema='brainnet.native.context_loss.v1',
                native_context_loss=True, own_fixture_terminated=True,
                native_window_absent=True, raw_status=invalid['status'],
                concept_status=stale['status'], new_scans=len(calls)-scan_count,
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
    elif len(sys.argv)==1:
        run()
    else:
        raise SystemExit('invalid arguments')
