"""Explicit local opt-in, fixed loopback services, owned process handles only."""
import json
import os
from pathlib import Path
import shutil
import socket
import subprocess
import time
import psutil
from urllib.request import build_opener, ProxyHandler, HTTPRedirectHandler


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def probe(port, path, kind):
    try:
        opener = build_opener(ProxyHandler({}), NoRedirect())
        with opener.open(f"http://127.0.0.1:{port}{path}", timeout=2) as response:
            if response.status != 200:
                return False
            body = response.read(16384)
        if kind == "ollama":
            return isinstance(json.loads(body).get("version"), str)
        return b"/@vite/client" in body and b'id="root"' in body
    except (OSError, ValueError, AttributeError):
        return False


def port_bind_state(port):
    """Test actual bind availability, not whether a TCP connect times out.

    Windows may take longer than a short connect timeout to reject a
    connection on an unused loopback port. Exclusive bind detects occupied
    or reserved ports without adopting or terminating any existing process.
    """
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as candidate:
            if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
                candidate.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
            candidate.bind(("127.0.0.1", port))
        return {"status": "AVAILABLE"}
    except OSError as exc:
        return {"status": "BIND_BLOCKED", "errno": exc.errno,
                "winerror": getattr(exc, "winerror", None)}


def service_env():
    # Do not transmit mailbox or MCP credentials to Node or Ollama.
    env = {k: v for k, v in os.environ.items()
           if not k.upper().startswith(("BRAINNET_CONTROL_", "BRAINNET_SUPERVISOR_", "BRAINNET_REVIEWED_"))
           and k.upper() not in ("NODE_OPTIONS", "PYTHONPATH")}
    env["OLLAMA_HOST"] = "127.0.0.1:11435"
    return env


def verified_vite_listener(gui, command, port=5198):
    """Recognize only the exact local managed launch; never acquire kill rights.

    HTTP alone is not identity: the MasterShell exposes a privileged local
    bridge to its page. Fail closed on ambiguous ownership, wildcard binds,
    unexpected CLI/cwd/executable, inaccessible process or changed PID.
    """
    if command is None:
        return None
    args, cwd = command

    def norm(path):
        return os.path.normcase(str(Path(path).resolve()))

    def listener_pid():
        connections = psutil.net_connections(kind="tcp")
        matches = [c for c in connections if c.status == psutil.CONN_LISTEN
                   and c.laddr and c.laddr.port == port]
        if len(matches) != 1 or matches[0].laddr.ip != "127.0.0.1":
            return None
        return matches[0].pid

    try:
        pid = listener_pid()
        if not pid:
            return None
        process = psutil.Process(pid)
        created = process.create_time()
        actual = process.cmdline()
        if (len(actual) != len(args) or len(actual) < 2
                or norm(process.exe()) != norm(args[0])
                or norm(actual[0]) != norm(args[0])
                or norm(actual[1]) != norm(args[1])
                or actual[2:] != args[2:]
                or norm(process.cwd()) != norm(cwd)
                or norm(cwd) != norm(gui)
                or process.username().casefold() != psutil.Process().username().casefold()):
            return None
        if not probe(port, "/", "vite"):
            return None
        if listener_pid() != pid or psutil.Process(pid).create_time() != created:
            return None
        return {"pid": pid, "create_time": created}
    except (OSError, ValueError, psutil.Error, AttributeError):
        return None


class ManagedServices:
    def __init__(self, root, scratch):
        self.root = Path(root)
        self.scratch = Path(scratch)
        self.gui = self.root / "INTERFACE DE USUARIO" / "BRAINDET IU" / "project"
        self.processes = {}
        self.bind_checks = {}
        self.reused_vite = None
        self.specs = {"vite": (5198, "/"), "ollama": (11435, "/api/version")}

    def _owned_active(self, name):
        process = self.processes.get(name)
        return process is not None and process.poll() is None

    def status(self):
        out = {}
        for name, (port, path) in self.specs.items():
            ready = probe(port, path, name)
            owned = self._owned_active(name)
            reused = (verified_vite_listener(self.gui, self._command("vite"))
                      if name == "vite" and ready and not owned and self.reused_vite else None)
            if name == "vite" and self.reused_vite and reused != self.reused_vite:
                self.reused_vite = None
                reused = None
            out[name] = {"ready": ready, "owned_process_running": owned,
                         "pid": self.processes[name].pid if owned else reused["pid"] if reused else None,
                         "port": port,
                         "last_bind_check": self.bind_checks.get(name),
                         "status": ("OWNED_READY" if owned else "REUSED_VERIFIED" if reused
                                    else "EXTERNAL_READY") if ready else "UNAVAILABLE"}
        return out

    def _command(self, name):
        if name == "vite":
            node = shutil.which("node.exe") or shutil.which("node")
            entry = self.gui / "node_modules" / "vite" / "bin" / "vite.js"
            if not node or not entry.is_file():
                return None
            return ([node, str(entry), "--host", "127.0.0.1", "--port", "5198",
                     "--strictPort"], self.gui)
        ollama = shutil.which("ollama.exe") or shutil.which("ollama")
        return ([ollama, "serve"], self.scratch) if ollama else None

    def _ensure_one(self, name):
        port, path = self.specs[name]
        if probe(port, path, name):
            # A surviving managed Vite may be reused after exact identity
            # verification, without claiming ownership or terminating it.
            if name == "vite" and not self._owned_active(name):
                self.reused_vite = verified_vite_listener(self.gui, self._command("vite"))
                if self.reused_vite is None:
                    return "EXTERNAL_VITE_UNVERIFIED"
            return "READY"
        if name == "vite":
            self.reused_vite = None
        if self._owned_active(name):
            return "OWNED_SERVICE_NOT_READY"
        bind = port_bind_state(port)
        self.bind_checks[name] = bind
        if bind["status"] != "AVAILABLE":
            return "PORT_BIND_BLOCKED"
        # A successful bind is only a point-in-time observation. Vite
        # still uses --strictPort; neither service may switch ports silently.
        command = self._command(name)
        if command is None:
            return "EXECUTABLE_OR_DEPENDENCIES_MISSING"
        args, cwd = command
        try:
            with (self.scratch / (name + ".log")).open("ab") as log:
                env=service_env()
                if name=="ollama":
                    env.setdefault("OLLAMA_NUM_PARALLEL","2")
                    env.setdefault("OLLAMA_MAX_LOADED_MODELS","2")
                process = subprocess.Popen(args, cwd=cwd, env=env,
                    stdin=subprocess.DEVNULL, stdout=log, stderr=log, shell=False,
                    creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            self.processes[name] = process
        except OSError:
            return "START_FAILED"
        deadline = time.monotonic() + 30
        while time.monotonic() < deadline:
            if process.poll() is not None:
                return "PROCESS_EXITED"
            if probe(port, path, name) and process.poll() is None:
                return "READY"
            time.sleep(0.5)
        return "READY_UNCONFIRMED"

    def ensure(self):
        results = {}
        for name in ("vite", "ollama"):
            results[name] = self._ensure_one(name)
            if results[name] != "READY":
                break
        return {"ok": len(results) == 2 and all(v == "READY" for v in results.values()),
                "results": results, "services": self.status()}

    def restart_owned_vite(self):
        """Restart only the exact subprocess created by this controller."""
        if not self._owned_active("vite"):
            return "VITE_NOT_OWNED"
        process = self.processes["vite"]
        try:
            process.terminate()
            process.wait(timeout=8)
        except (OSError, subprocess.TimeoutExpired):
            return "VITE_SHUTDOWN_UNCONFIRMED"
        self.processes.pop("vite", None)
        return self._ensure_one("vite")

    def close(self):
        # Only Popen handles created here. Never stop a pre-existing listener.
        for process in reversed(list(self.processes.values())):
            if process.poll() is None:
                try:
                    process.terminate()
                    process.wait(timeout=8)
                except (OSError, subprocess.TimeoutExpired):
                    pass
