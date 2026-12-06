"""Disposable Windows probe for SEC-BROWSER-005; never import BRAINNET or expose its API."""
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from importlib.metadata import version
import json
from pathlib import Path
import secrets
import subprocess
import sys
import tempfile
from threading import Lock, Thread

PIN = '6.2.1'
DENIED_URI = 'data:text/html,fixture'
HOOKS = ('on_webview_ready', 'on_script_notify', 'on_navigation_completed')


class ProbeEvidence:
    def __init__(self, url):
        self.url = url
        self.issued = set()
        self.received = set()
        self.lock = Lock()
        self.guard_installed = False
        self.blocked = False
        self.errors = []

    def issue(self):
        with self.lock:
            token = secrets.token_hex(24)
            self.issued.add(token)
            return token

    def receive(self, source, raw):
        if source != self.url or type(raw) is not str or len(raw) > 1024:
            return False
        try:
            data = json.loads(raw)
        except (ValueError, RecursionError):
            return False
        if type(data) is not dict or set(data) != {'fixture'} or type(data['fixture']) is not str:
            return False
        with self.lock:
            token = data['fixture']
            if token not in self.issued or token in self.received:
                return False
            self.received.add(token)
            return True

    def result(self):
        ok = self.guard_installed and len(self.received) == 2 and self.blocked and not self.errors
        return {'status': 'PASSED_NATIVE_PROBE' if ok else 'INCOMPLETE_NATIVE_PROBE',
                'guard_before_navigation': self.guard_installed,
                'distinct_fixture_messages': len(self.received),
                'forbidden_navigation_cancelled': self.blocked,
                'errors': list(self.errors), 'privileged_api_exposed': False}


@contextmanager
def replace_probe_hooks(cls, replacements):
    if set(replacements) != set(HOOKS):
        raise ValueError('All three hooks must be replaced together')
    old = {name: getattr(cls, name) for name in HOOKS}
    if not all(callable(v) for v in (*old.values(), *replacements.values())):
        raise TypeError('Unexpected backend hook')
    try:
        for name in HOOKS:
            setattr(cls, name, replacements[name])
        yield
    finally:
        for name, value in old.items():
            setattr(cls, name, value)


def native_worker():
    if sys.platform != 'win32':
        raise RuntimeError('Windows WebView2 required')
    if version('pywebview') != PIN:
        raise RuntimeError('Unreviewed PyWebView version')
    sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'BRAIN'))
    from shell_origin_guard import ShellOriginGuard
    import webview
    from webview.platforms.edgechromium import EdgeChrome
    from System import Action

    # Only a fresh, private fixture listener. No operational service/port.
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *_):
            pass

        def do_GET(self):
            if self.path != '/' or self.headers.get('Host') != f'127.0.0.1:{self.server.server_port}':
                self.send_error(404)
                return
            token = evidence.issue()
            html = ('<!doctype html><meta charset="utf-8"><title>Disposable security probe</title>'
                    '<p>Disposable security probe. No BRAINNET API.</p><script>'
                    'window.chrome.webview.postMessage(' + json.dumps({'fixture': token}) + ');</script>')
            body = html.encode('utf-8')
            self.send_response(200)
            self.send_header('Content-Type', 'text/html; charset=utf-8')
            self.send_header('Cache-Control', 'no-store')
            self.send_header('Content-Length', str(len(body)))
            self.end_headers()
            self.wfile.write(body)

    with ThreadingHTTPServer(('127.0.0.1', 0), Handler) as server, tempfile.TemporaryDirectory(prefix='brainnet-sec005-') as profile:
        url = f'http://127.0.0.1:{server.server_port}/'
        evidence = ProbeEvidence(url)
        worker = Thread(target=server.serve_forever, daemon=True)
        worker.start()
        guards = []

        def close(adapter):
            adapter.form.BeginInvoke(Action(adapter.form.Close))

        def fail(adapter, reason):
            evidence.errors.append(reason)
            close(adapter)

        def ready(adapter, sender, args):
            try:
                if not args.IsSuccess:
                    fail(adapter, 'WEBVIEW_INITIALIZATION_FAILED')
                    return
                core = sender.CoreWebView2
                core.Settings.IsWebMessageEnabled = False
                core.Settings.AreHostObjectsAllowed = False
                guard = ShellOriginGuard(url, lambda reason: fail(adapter, reason)).install(core)
                guards.append(guard)

                def record_cancel(_, event):
                    if str(event.Uri) == DENIED_URI:
                        evidence.blocked = bool(event.Cancel)
                        close(adapter)

                core.NavigationStarting += record_cancel
                evidence.guard_installed = True
                core.Settings.IsWebMessageEnabled = True  # fixture messages only, no API
                core.Navigate(url)
            except Exception as exc:
                fail(adapter, 'BOOTSTRAP_' + type(exc).__name__)

        def receive(adapter, sender, args):
            try:
                if not evidence.receive(str(args.Source), str(args.WebMessageAsJson)):
                    fail(adapter, 'UNEXPECTED_FIXTURE_MESSAGE')
                    return
                core = adapter.webview.CoreWebView2
                if len(evidence.received) == 1:
                    core.Reload()
                elif len(evidence.received) == 2:
                    core.Navigate(DENIED_URI)
                else:
                    fail(adapter, 'EXCESS_FIXTURE_MESSAGES')
            except Exception as exc:
                fail(adapter, 'RECEIVE_' + type(exc).__name__)

        def completed(adapter, sender, args):
            # Do not call original completion hook: it injects PyWebView JS API.
            pass

        try:
            # Patch only this standalone process before any window is constructed.
            # The original message handler and bootstrap are never called here.
            with replace_probe_hooks(EdgeChrome, dict(zip(HOOKS, (ready, receive, completed)))):
                webview.create_window('SEC-BROWSER-005 disposable probe', url=url, js_api=None)
                webview.start(gui='edgechromium', debug=False, private_mode=True, storage_path=profile)
        finally:
            server.shutdown()
            worker.join(timeout=3)
        return evidence.result()


def main():
    if sys.argv[1:] == ['--worker']:
        try:
            result = native_worker()
        except Exception as exc:
            result = {'status': 'BLOCKED_NATIVE_PROBE', 'reason': type(exc).__name__ + ': ' + str(exc)[:160]}
        print(json.dumps(result, ensure_ascii=True), flush=True)
        return 0 if result['status'] == 'PASSED_NATIVE_PROBE' else 1
    if sys.argv[1:] != ['--run-native']:
        print('Opt-in required: --run-native (Windows disposable fixture only).')
        return 2
    if sys.platform != 'win32':
        print(json.dumps({'status': 'BLOCKED_NATIVE_PROBE', 'reason': 'Windows WebView2 required'}))
        return 1
    try:
        run = subprocess.run([sys.executable, __file__, '--worker'], timeout=60, check=False)
        return run.returncode
    except subprocess.TimeoutExpired:
        print(json.dumps({'status': 'INCOMPLETE_NATIVE_PROBE', 'reason': 'timeout'}))
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
