# SEC-BROWSER-005 — disposable native bootstrap validation
Base SEC-BROWSER-004 eb2a4d1c968e5d979b9b1d960b532f4fcda362db. Separate branch; no production wiring, no changes to GUI or previously reviewed PRs.

## Upstream evidence
Pinned PyWebView 6.2.1, webview/platforms/edgechromium.py, blob 0c8a3400151653355656fcc4fc499e69e21383f2: __init__ binds on_webview_ready, on_script_notify and on_navigation_completed before EnsureCoreWebView2Async (101–120); original ready enables messaging and loads real_url (267–306); original completion injects PyWebView (end of file). Existing script handler calls js_bridge_call without native Source check in that function (225–251). Adding a later handler is not interception. Inspect installed backend and runtime before activation. Reference: https://github.com/r0x0r/pywebview/blob/6.2.1/webview/platforms/edgechromium.py ; https://learn.microsoft.com/en-us/microsoft-edge/webview2/concepts/security .

## Probe and validation
A disposable process replaces the three handlers BEFORE creation, with no js_api or kernel. Uses a fresh loopback-only ephemeral fixture server, fresh temporary profile, native Source and two distinct per-response markers, reload, and a data URI navigation expected to be cancelled. No external URL, production port, or command dispatch. Markers are fixture evidence, NOT trusted document identity or authority. The probe does not prove message order/replay across a malicious document, server authentication in production, bridge preservation or real actuator revocation. Cancellation flag is an event observation, not a complete network isolation proof. No monkeypatch in operational runtime.

Linux Python 3.13.5: 7 unittest passed (0.001 s), py_compile OK; --run-native returned BLOCKED_NATIVE_PROBE (Windows required). Offline tests cover evidence and replacement helpers only, not the native implementation. Exact tested blobs verified: 501125a8549541aa93bb6c3434f5735594eaf389 and d53f460ef140b24f252bd441f3f89815d91915a4.

## Reproduction after coordinator grants isolated Windows window
From checkout of this branch, first run:
python -m unittest discover -s benchmarks/security -p test_webview2_bootstrap_probe.py
Then, with PyWebView 6.2.1 and WebView2 present, in separate disposable process:
python benchmarks/security/webview2_bootstrap_probe.py --run-native
Expect a JSON receipt; nonzero exit, timeout, or missing evidence is not a pass. No real native test run yet; API/backend compatibility may fail. Do not use operational GUI session simultaneously. Do not treat fixture success as production approval.

Next: inspect native results, prove verified per-document sender and local server identity, approve exact API/schema mapping with GUI/P63, integrate admission into existing authorization and revocation, test real GUI with simulated privileged effects and failure paths. SEC-BROWSER-003/004 remain inactive. No activation, merge or restart.
