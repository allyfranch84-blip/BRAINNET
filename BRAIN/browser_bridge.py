# ==============================================================================
# BRAINNET V8 - SISTEMA OPERACIONAL COGNITIVO
# MODULO: browser_bridge.py
# FUNCAO: Compatibilidade offline da ponte Chromium legada em quarentena.
#         O transporte e os efeitos externos permanecem desabilitados.
# ==============================================================================

from __future__ import annotations

import json
import logging
from pathlib import Path
from contextlib import contextmanager
from contextvars import ContextVar
import queue
import re
import sqlite3
import subprocess
import threading
import time
from typing import Any, Dict, List, Optional
import urllib.parse
import uuid

BRAIN_DIR = Path(__file__).resolve().parent
_research_scope = ContextVar("brainnet_research_scope", default=None)

from hyperdimensional import FHRRHyperdimensionalEngine

logger = logging.getLogger("BRAINNET_BrowserBridge")


class BrowserDeepBridge:
    SCHEMA_WEB_HD = """
    CREATE TABLE IF NOT EXISTS hd_web_memory (
        mem_id TEXT PRIMARY KEY,
        query TEXT NOT NULL,
        url TEXT NOT NULL,
        title TEXT NOT NULL,
        category TEXT NOT NULL,
        summary_text TEXT NOT NULL,
        salience_score REAL NOT NULL,
        access_count INTEGER NOT NULL DEFAULT 1,
        is_consolidated INTEGER NOT NULL DEFAULT 0,
        vector_bytes BLOB NOT NULL,
        created_at REAL NOT NULL,
        last_accessed REAL NOT NULL
    );
    CREATE INDEX IF NOT EXISTS idx_web_salience ON hd_web_memory (is_consolidated, salience_score);
    """

    def __init__(self, vsa: FHRRHyperdimensionalEngine, resolver: Any, effector: Any, db_path: str = "core1_pdag.db", port: int = 9876) -> None:
        self.vsa = vsa
        self.resolver = resolver
        self.effector = effector
        self.db_path = str(BRAIN_DIR / db_path)
        self.port = port

        self._cmd_queue: queue.Queue[Dict[str, Any]] = queue.Queue()
        self._pending_results: Dict[str, queue.Queue[Dict[str, Any]]] = {}
        self._last_heartbeat: float = 0.0
        self.last_links_cache: List[Dict[str, Any]] = []
        self.last_page_context: Dict[str, Any] = {}
        self._research_tab_ids = set()

        self._init_db()

    def _init_db(self) -> None:
        with sqlite3.connect(self.db_path) as conn:
            conn.executescript(self.SCHEMA_WEB_HD)

    def _extract_youtube_transcript(self, url: str) -> str:
        # Legacy extraction cannot establish a trusted network destination.
        return ""

    def _start_server(self) -> None:
        raise PermissionError("Legacy Chromium bridge disabled")

    @property
    def extension_connected(self) -> bool:
        return False

    def _next_active_command(self, timeout: float = 8.0) -> Dict[str, Any]:
        raise queue.Empty

    @staticmethod
    def _disabled() -> Dict[str, Any]:
        return {"ok": False, "status": "LEGACY_BRIDGE_DISABLED",
                "error": "Ponte Chromium legada indisponível até revisão de segurança."}

    def send_command(self, action: str, timeout: float = 10.0, **kwargs: Any) -> Dict[str, Any]:
        return self._disabled()

    def ensure_preferred_browser(self, initial_url: Optional[str] = None) -> str:
        # No implicit application launch or focus change on transport failure.
        return "UNAVAILABLE"

    @staticmethod
    def _clean_excerpt(text: str) -> str:
        from html.parser import HTMLParser
        class VisibleText(HTMLParser):
            def __init__(self):
                super().__init__()
                self.parts, self.hidden = [], 0
            def handle_starttag(self, tag, attrs):
                if tag in ("script", "style", "nav", "header", "footer", "aside", "noscript"):
                    self.hidden += 1
            def handle_endtag(self, tag):
                if tag in ("script", "style", "nav", "header", "footer", "aside", "noscript"):
                    self.hidden = max(0, self.hidden - 1)
                elif tag in ("p", "h1", "h2", "li", "article", "main", "div", "br"):
                    self.parts.append("\n")
            def handle_data(self, data):
                if not self.hidden:
                    self.parts.append(data)
        text = str(text or "")
        if re.search(r"</?(?:html|body|main|article|p|h[1-6]|div|script|style|nav)\b", text, re.I):
            parser = VisibleText()
            parser.feed(text)
            text = "".join(parser.parts)
        return text.strip()[:6000]

    def _prepare_page_data(self, page_data: Dict[str, Any]) -> Dict[str, Any]:
        data = dict(page_data)
        raw = str(data.get("text_excerpt") or "")
        if len(raw) > 6000 and isinstance(data.get("tab_id"), int) and self.extension_connected:
            preferred = self.send_command("DOM_ACTION", tab_id=data["tab_id"],
                payload={"mode": "EXTRACT", "preferred_tags": ["main", "article", "p", "h1"], "max_chars": 6000}, timeout=6.0)
            if preferred.get("ok") is True and isinstance(preferred.get("text_excerpt"), str) and preferred["text_excerpt"].strip():
                raw = preferred["text_excerpt"]
        data["text_excerpt"] = BrowserDeepBridge._clean_excerpt(raw)
        for key in ("html", "raw_html", "outerHTML", "innerHTML", "body_html"):
            data.pop(key, None)
        return data

    def memorize_in_hyperdimension(self, query: str, page_data: Dict[str, Any], summary: str) -> Dict[str, Any]:
        page_data = BrowserDeepBridge._prepare_page_data(self, page_data)
        summary = BrowserDeepBridge._clean_excerpt(summary)
        url = page_data.get("url", "")
        title = page_data.get("title", "Sem título")
        raw_text = page_data.get("text_excerpt", "")

        palavras = re.findall(r"\w{4,}", raw_text.lower())
        diversidade = len(set(palavras)) / max(len(palavras), 1)
        fator_tam = min(1.0, len(raw_text) / 1200.0)
        salience = round((diversidade * 0.5) + (fator_tam * 0.5), 4)

        categoria = "PESQUISA_GERAL"
        if page_data.get("links"):
            categoria = page_data["links"][0].get("category", "PESQUISA_GERAL")

        v_mem = self.vsa.encode_compositional(
            action="WEB_RESEARCH",
            target=query.lower().strip()[:60],
            param=categoria,
            context=title[:80]
        )
        mem_id = f"WHD_{uuid.uuid4().hex[:10]}"
        now = time.time()

        with sqlite3.connect(self.db_path) as conn:
            conn.execute(
                """
                INSERT INTO hd_web_memory
                (mem_id, query, url, title, category, summary_text, salience_score, access_count, is_consolidated, vector_bytes, created_at, last_accessed)
                VALUES (?, ?, ?, ?, ?, ?, ?, 1, 0, ?, ?, ?)
                """,
                (mem_id, query, url, title, categoria, summary, salience, v_mem.tobytes(), now, now)
            )

        self.vsa.register_cleanup(mem_id, v_mem)
        return {"mem_id": mem_id, "salience": salience, "category": categoria}

    @contextmanager
    def research_tab_scope(self):
        owned = set()
        token = _research_scope.set(owned)
        try:
            yield
        finally:
            _research_scope.reset(token)
            if owned:
                try:
                    result = self.close_research_tabs(tab_ids=owned)
                    if result.get("ok") is not True:
                        logger.warning("[CONCEITOS]: Extração concluída; fechamento das abas não confirmado: %s", result)
                except Exception:
                    logger.exception("[CONCEITOS]: Falha ao fechar abas de pesquisa identificadas")

    def _remember_research_tab(self, page):
        tab_id = page.get("tab_id")
        if type(tab_id) is int:
            if not hasattr(self, "_research_tab_ids"):
                self._research_tab_ids = set()
            self._research_tab_ids.add(tab_id)
            scope = _research_scope.get()
            if scope is not None:
                scope.add(tab_id)

    def deep_search_and_optionally_open_link(self, query: str, open_link_index: Optional[int] = None) -> Dict[str, Any]:
        return self._disabled()

    def open_cached_nth_link(self, index: int, use_physical_mouse: bool = False) -> Dict[str, Any]:
        return self._disabled()

    def control_video_or_click_hitbox(self, action_mode: str = "toggle", physical_click: bool = False, button_text: str = "") -> Dict[str, Any]:
        return self._disabled()

    def close_research_tabs(self, tab_ids=None) -> Dict[str, Any]:
        return self._disabled()

    def _close_research_tabs_keyboard(self, tab_ids):
        return {**self._disabled(), "closed_count": 0}

    def deep_multi_tab_research(self, query: str) -> Dict[str, Any]:
        return self._disabled()
