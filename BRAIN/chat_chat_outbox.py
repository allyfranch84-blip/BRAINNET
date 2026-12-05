"""Explicit, bounded user-to-supervisor message. Never execute message text."""
import json
import threading
import time
import uuid

MAX_CHARS = 280
TTL_SECONDS = 600


def valid_text(text):
    return (type(text) is str and bool(text.strip()) and len(text) <= MAX_CHARS
            and not any((ord(c) < 32 and c not in "\n\t")
                        or 0xD800 <= ord(c) <= 0xDFFF for c in text))


class ChatChatOutbox:
    def __init__(self, enabled, clock=time.monotonic):
        self.enabled = bool(enabled)
        self.clock = clock
        self.lock = threading.Lock()
        self.message = None
        self.deadline = 0.0
        self.exposed = False
        self.published = False
        self.reply = None

    def _expire(self):
        if self.message is not None and self.clock() >= self.deadline:
            self.message = None
            self.exposed = False
            self.published = False
            self.reply = None

    def status(self):
        with self.lock:
            self._expire()
            return {"ok": self.enabled, "status": (
                "DISABLED" if not self.enabled else
                "REPLIED" if self.reply is not None else
                "PUBLISHED" if self.published else
                "AVAILABLE_TO_SUPERVISOR" if self.message and not self.exposed else
                "READ_BY_LOCAL_BRIDGE" if self.message else "EMPTY"),
                "message": dict(self.message) if self.message else None,
                "published": self.published,
                "reply": self.reply,
                "max_chars": MAX_CHARS,
                "remaining_s": max(0, int(self.deadline-self.clock())) if self.message else 0}

    def send(self, text):
        if not self.enabled:
            return {"ok": False, "error": "Canal de supervisão não configurado."}
        if type(text) is not str or not text.strip() or len(text) > MAX_CHARS:
            return {"ok": False, "error": "Envie de 1 a 280 caracteres."}
        if any((ord(c) < 32 and c not in "\n\t") or 0xD800 <= ord(c) <= 0xDFFF for c in text):
            return {"ok": False, "error": "Texto contém caracteres não suportados."}
        with self.lock:
            self._expire()
            if self.message is not None:
                return {"ok": False, "error": "Limpe a mensagem anterior antes de enviar outra."}
            self.message = {"message_id": uuid.uuid4().hex, "text": text,
                            "kind": "user_explicit_message"}
            self.deadline = self.clock() + TTL_SECONDS
            self.exposed = False
            self.published = False
            self.reply = None
            return {"ok": True, "status": "AVAILABLE_TO_SUPERVISOR",
                    "message_id": self.message["message_id"]}

    def clear(self):
        with self.lock:
            self.message = None
            self.exposed = False
            self.published = False
            self.reply = None
            self.deadline = 0.0
        return {"ok": True}

    def mark_published(self, message_id):
        with self.lock:
            self._expire()
            if not self.enabled or not self.message or self.message["message_id"] != message_id:
                return {"ok": False, "status": "MESSAGE_UNAVAILABLE"}
            self.published = True
            return {"ok": True, "status": "PUBLISHED"}

    def receive_reply(self, message_id, text):
        if not valid_text(text):
            return {"ok": False, "status": "INVALID_TEXT"}
        with self.lock:
            self._expire()
            if (not self.enabled or not self.message or not self.published
                    or self.message["message_id"] != message_id):
                return {"ok": False, "status": "MESSAGE_UNAVAILABLE"}
            if self.reply is not None and self.reply != text:
                return {"ok": False, "status": "REPLY_ALREADY_EXISTS"}
            self.reply = text
            return {"ok": True, "status": "REPLIED", "message_id": message_id}

    def read_for_supervisor(self):
        with self.lock:
            self._expire()
            if not self.enabled or self.message is None:
                return None
            self.exposed = True
            return dict(self.message)


def attach_to_observe(response, outbox, limit):
    """Keep task receipts intact unless the bounded response would overflow."""
    if outbox is None:
        return response
    message = outbox.read_for_supervisor()
    if message is None:
        return response
    full = {**response, "chat_chat": message}
    if len(json.dumps(full).encode()) <= limit:
        return full
    return {"status": response.get("status"), "task_id": response.get("task_id"),
            "task_details_omitted": True, "chat_chat": message}
