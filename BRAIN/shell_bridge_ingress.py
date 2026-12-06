"""Offline host ingress policy. Admission is not permission to execute effects.

Only a reviewed native adapter may call these methods. In particular, document
identity must be bound to the sender by the adapter, never inferred from a page
claim or from the current URL alone. No runtime or PyWebView wiring here.
"""
import json
from dataclasses import dataclass
from threading import RLock

MAX_MESSAGE = 64 * 1024
MAX_IDS = 4096
MAX_PENDING = 64


def _safe_id(value):
    return (type(value) is str and 0 < len(value) <= 128 and value.isascii()
            and all(c.isalnum() or c in '_-' for c in value))


def _pairs(pairs):
    out = {}
    for key, value in pairs:
        if key in out:
            raise ValueError('Duplicate JSON key')
        out[key] = value
    return out


def _reject_constant(value):
    raise ValueError('Non-finite JSON number')


def _decode(raw):
    return json.loads(raw, object_pairs_hook=_pairs, parse_constant=_reject_constant)


@dataclass(frozen=True, eq=False)
class Admission:
    method: str
    arguments_json: str
    request_id: str


class ShellBridgeIngress:
    def __init__(self, allows_origin, native_control, validators):
        if not callable(allows_origin) or native_control is None:
            raise ValueError('Native origin policy and control identity required')
        self._validators = dict(validators)
        if not self._validators or any(not _safe_id(k) or k.startswith('_')
                                       or not callable(v) for k, v in self._validators.items()):
            raise ValueError('Explicit flat method validators required')
        self._allows_origin = allows_origin
        self._control = native_control
        self._lock = RLock()
        self._document = None
        self._url = None
        self._ready = False
        self._closed = False
        self._seen = set()
        self._pending = {}

    def _invalidate(self):
        self._document = None
        self._url = None
        self._ready = False
        self._seen.clear()
        self._pending.clear()

    def begin_navigation(self, native_control, url):
        with self._lock:
            self._invalidate()
            if self._closed or native_control is not self._control or not self._allows_origin(url):
                return None
            self._document = object()
            self._url = url
            return self._document

    def commit_document(self, native_control, document, url, *, verified_local_server):
        with self._lock:
            if (self._closed or native_control is not self._control or document is None
                    or document is not self._document):
                return False
            if (url != self._url or not self._allows_origin(url)
                    or verified_local_server is not True or self._ready):
                self._invalidate()
                return False
            self._ready = True
            return True

    def close(self):
        with self._lock:
            self._closed = True
            self._invalidate()

    def _current(self, control, document, source, current_url):
        return (not self._closed and self._ready and control is self._control
                and document is not None and document is self._document
                and source == current_url == self._url and self._allows_origin(source))

    def admit(self, native_control, document, source, current_url, raw):
        """Validate before decoding/dispatch. Return a host-only one-shot admission."""
        with self._lock:
            if not self._current(native_control, document, source, current_url):
                return None
            if (type(raw) is not str or len(raw) > MAX_MESSAGE
                    or len(self._seen) >= MAX_IDS or len(self._pending) >= MAX_PENDING):
                return None
            try:
                if len(raw.encode('utf-8')) > MAX_MESSAGE:
                    return None
                envelope = _decode(raw)
                if type(envelope) is not list or len(envelope) != 3:
                    return None
                method, encoded, request_id = envelope
                if (not _safe_id(method) or method not in self._validators
                        or not _safe_id(request_id) or request_id in self._seen
                        or type(encoded) is not str):
                    return None
                params = _decode(encoded)
                if type(params) is not list or self._validators[method](params) is not True:
                    return None
                # Canonicalize after validation, with no mutable payload in the receipt.
                encoded = json.dumps(params, ensure_ascii=True, allow_nan=False, separators=(',', ':'))
            except (ValueError, TypeError, UnicodeError, RecursionError, OverflowError):
                return None
            except Exception:
                # A failing schema must not grant admission.
                return None
            if (not self._current(native_control, document, source, current_url)
                    or request_id in self._seen or len(self._seen) >= MAX_IDS
                    or len(self._pending) >= MAX_PENDING):
                return None
            receipt = Admission(method, encoded, request_id)
            self._seen.add(request_id)
            self._pending[request_id] = receipt
            return receipt

    def take(self, receipt, native_control, document, source, current_url):
        """Consume just before handoff to the existing authority gate, not an actuator."""
        with self._lock:
            if type(receipt) is not Admission or not self._current(native_control, document, source, current_url):
                return None
            if self._pending.get(receipt.request_id) is not receipt:
                return None
            del self._pending[receipt.request_id]
            return receipt.method, _decode(receipt.arguments_json), receipt.request_id
