"""Backend de inferencia local opt-in. Importar nao inicia processos nem modelos."""
from __future__ import annotations

from abc import ABC, abstractmethod
from collections import deque
from dataclasses import dataclass
import ipaddress
import json
import logging
import math
import os
from pathlib import Path
import socket
import subprocess
import threading
import time
from typing import Iterator, Optional
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import Request, HTTPRedirectHandler, ProxyHandler, build_opener
import uuid

logger = logging.getLogger("BRAINNET_Inference")


class InferenceError(Exception):
    code = "INFERENCE_ERROR"

    def __init__(self, message: str, request_id: str = ""):
        super().__init__(message)
        self.request_id = request_id


class ConfigurationError(InferenceError): code = "CONFIGURATION_ERROR"
class BackendUnavailable(InferenceError): code = "BACKEND_UNAVAILABLE"
class ModelUnavailable(InferenceError): code = "MODEL_UNAVAILABLE"
class InferenceTimeout(InferenceError): code = "TIMEOUT"
class InferenceCancelled(InferenceError): code = "CANCELLED"
class ProcessFailed(InferenceError): code = "PROCESS_FAILED"
class InvalidResponse(InferenceError): code = "INVALID_RESPONSE"
class ReasoningLoop(InvalidResponse):
    code = "REASONING_LOOP"

    def __init__(self, message, request_id="", *, terminal=None):
        super().__init__(message, request_id)
        self.terminal = terminal

class UnsupportedOperation(InferenceError): code = "UNSUPPORTED_OPERATION"

    
class ReasoningLoopGuard:
    """Bounded diagnostic for repeated checks before a final answer.

    Observe native reasoning, or the exact leaked preface seen in the imported
    Qwen3.5 alias. Ordinary answer content is not inspected for repetition.
    No raw reasoning is logged or persisted; repetition is not a truth test.
    """
    def __init__(self):
        self.prefix = ""
        self.content_mode = None
        self.native_seen = False
        self.answer_seen = False
        self.buffers = {"native": "", "leaked": ""}
        self.lines = {"native": deque(maxlen=64), "leaked": deque(maxlen=64)}

    def _check_lines(self, channel, fragment, rid):
        buffer = self.buffers[channel] + fragment
        parts = buffer.split("\n")
        self.buffers[channel] = parts.pop()[-2048:]
        for line in parts:
            normalized = " ".join(line.casefold().strip(" *-").split())[:512]
            if len(normalized) < 32:
                continue
            recent = self.lines[channel]
            recent.append(normalized)
            if recent.count(normalized) >= 3:
                raise ReasoningLoop("Repeticao de verificacoes sem progresso na resposta; inferencia interrompida.", rid)

    def observe(self, thinking, content, rid):
        if thinking and not self.answer_seen:
            self.native_seen = True
            self._check_lines("native", thinking, rid)
        if not content:
            return ""
        if self.content_mode is None:
            self.prefix += content
            candidate = self.prefix.lstrip().casefold()
            marker = "thinking process:"
            if len(candidate) < len(marker) and marker.startswith(candidate) and len(self.prefix) <= 128:
                return ""
            self.content_mode = "leaked" if candidate.startswith(marker) else "answer"
            content, self.prefix = self.prefix, ""
        if self.content_mode == "leaked":
            self._check_lines("leaked", content, rid)
            # Never publish the known leaked prompt-audit preface as an answer.
            return ""
        self.answer_seen = self.answer_seen or bool(content.strip())
        return content

    def finish(self, rid, terminal):
        if self.content_mode == "leaked" or (self.native_seen and not self.answer_seen and not self.prefix.strip()):
            raise ReasoningLoop("Modelo terminou sem resposta final utilizavel.", rid, terminal=terminal)
        tail, self.prefix = self.prefix, ""
        return tail


@dataclass(frozen=True)
class InferenceRequest:
    prompt: str = ""
    model: Optional[str] = None
    messages: Optional[list] = None
    timeout: float = 60.0
    request_id: Optional[str] = None
    max_tokens: int = 256
    context_tokens: Optional[int] = None
    json_output: bool = False
    json_schema: Optional[dict] = None
    cancellation_event: Optional[threading.Event] = None
    keep_alive: Optional[int] = None
    think: Optional[bool] = None
    cpu_only: bool = False
    cpu_threads: Optional[int] = None


def stream_metadata(fragment):
    """Use only reported non-negative integer counts. Unknown is distinct from zero."""
    def count(key):
        value = fragment.get(key)
        return value if type(value) is int and value >= 0 else None
    return fragment.get("finish_reason"), count("output_tokens"), count("input_tokens")


@dataclass(frozen=True)
class InferenceResult:
    request_id: str
    model: str
    text: str
    backend: str
    output_tokens: Optional[int] = None
    input_tokens: Optional[int] = None
    finish_reason: Optional[str] = None
    native_thinking_status: str = 'NOT_CAPTURED'
    native_thinking_chars: int = 0


@dataclass(frozen=True)
class EmbeddingRequest:
    inputs: tuple[str, ...]
    model: Optional[str] = None
    timeout: float = 60.0
    request_id: Optional[str] = None
    cancellation_event: Optional[threading.Event] = None
    cpu_only: bool = False


@dataclass(frozen=True)
class EmbeddingResult:
    request_id: str
    model: str
    vectors: tuple[tuple[float, ...], ...]
    input_tokens: Optional[int] = None


def validate_model_artifacts(model_path: str, projector_path: Optional[str] = None,
                             chat_template_path: Optional[str] = None, *,
                             require_vision: bool = False, require_template: bool = False,
                             expected_model_sha256: Optional[str] = None,
                             expected_projector_sha256: Optional[str] = None,
                             expected_model_size: Optional[int] = None,
                             expected_projector_size: Optional[int] = None):
    """Confere arquivos separadamente; nao afirma compatibilidade de arquitetura."""
    def check_gguf(value, label, required, expected_sha256, expected_size):
        import hashlib
        import hmac
        import re
        if not value:
            if required or expected_sha256 is not None or expected_size is not None:
                raise ConfigurationError(f"{label} nao configurado")
            return None
        if expected_sha256 is not None and (not isinstance(expected_sha256, str)
                or not re.fullmatch(r'[0-9a-fA-F]{64}', expected_sha256)):
            raise ConfigurationError(f"SHA-256 de {label} invalido")
        if expected_size is not None and (type(expected_size) is not int or expected_size < 4):
            raise ConfigurationError(f"Tamanho de {label} invalido")
        path = Path(value)
        if not path.is_file(): raise ModelUnavailable(f"{label} nao encontrado")
        try:
            with path.open("rb") as source:
                header=source.read(4)
                if header != b"GGUF": raise ConfigurationError(f"{label} nao possui assinatura GGUF")
                if expected_size is not None and os.fstat(source.fileno()).st_size != expected_size:
                    raise ConfigurationError(f"Tamanho de {label} nao confere")
                if expected_sha256 is not None:
                    digest=hashlib.sha256(header)
                    for chunk in iter(lambda: source.read(1024 * 1024), b''):
                        digest.update(chunk)
                    if not hmac.compare_digest(digest.hexdigest(), expected_sha256.lower()):
                        raise ConfigurationError(f"SHA-256 de {label} nao confere")
        except OSError as exc:
            raise ConfigurationError(f"Nao foi possivel ler {label}") from exc
        return str(path)
    model = check_gguf(model_path, "modelo", True, expected_model_sha256, expected_model_size)
    projector = check_gguf(projector_path, "projetor", require_vision, expected_projector_sha256, expected_projector_size)
    template = None
    if chat_template_path:
        try:
            template = Path(chat_template_path).read_text(encoding="utf-8")
        except (OSError, UnicodeError) as exc:
            raise ConfigurationError("Template de chat indisponivel") from exc
        if not template.strip(): raise ConfigurationError("Template de chat vazio")
    elif require_template:
        raise ConfigurationError("Template de chat nao configurado")
    return {"model": model, "projector": projector, "template_present": template is not None,
            "compatibility_verified": False}


class InferenceBackend(ABC):
    @abstractmethod
    def generate(self, request: InferenceRequest) -> InferenceResult: ...
    @abstractmethod
    def chat(self, request: InferenceRequest) -> InferenceResult: ...
    @abstractmethod
    def stream(self, request: InferenceRequest, *, chat: bool = False) -> Iterator[str]: ...
    @abstractmethod
    def health_check(self) -> bool: ...
    @abstractmethod
    def cancel(self, request_id: str) -> bool: ...
    def embed(self, request: InferenceRequest):
        raise UnsupportedOperation("Embeddings nao implementados neste adaptador", request.request_id or "")
    def vision(self, request: InferenceRequest):
        raise UnsupportedOperation("Visao multimodal nao implementada neste adaptador", request.request_id or "")


def _local_endpoint(endpoint: str) -> str:
    try:
        u = urlsplit(endpoint)
        host = u.hostname
        port = u.port
    except ValueError as exc:
        raise ConfigurationError("Endpoint invalido") from exc
    if u.scheme != "http" or not host or u.username or u.password or u.query or u.fragment or u.path not in ("", "/"):
        raise ConfigurationError("Endpoint deve ser URL HTTP local, sem caminho ou credenciais")
    if host.lower() != "localhost":
        try:
            if not ipaddress.ip_address(host).is_loopback:
                raise ConfigurationError("Endpoint deve usar loopback")
        except ValueError as exc:
            raise ConfigurationError("Endpoint deve usar localhost ou IP loopback") from exc
    if port is not None and not 1 <= port <= 65535:
        raise ConfigurationError("Porta invalida")
    return endpoint.rstrip("/")


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise HTTPError(req.full_url, code, "Redirect refused", headers, fp)


def local_http_opener():
    """No environment proxy or HTTP redirect on the local inference path."""
    return build_opener(ProxyHandler({}), NoRedirect()).open


def validate_reported_ollama_model(data, model, rid="", *, required=False):
    """Validate the reported name, not a cryptographic weight identity."""
    if not isinstance(data,dict):
        raise InvalidResponse("Objeto de resposta invalido",rid)
    if "model" not in data and not required:
        return False
    reported=data.get("model")
    allowed={model}
    if ":" not in model.rsplit("/",1)[-1]:
        allowed.add(model+":latest")
    if not isinstance(reported,str) or reported not in allowed:
        raise InvalidResponse("Modelo de resposta divergente",rid)
    return True


class HTTPInferenceBackend(InferenceBackend):
    def __init__(self, endpoint: str, model: Optional[str], kind: str, *, opener=None, supervisor=None):
        self.endpoint = _local_endpoint(endpoint)
        self.model = model
        self.kind = kind
        self._opener = local_http_opener() if opener is None else opener
        self.supervisor = supervisor
        self._lock = threading.Lock()
        self._requests = {}

    def _check(self, rid, cancel, deadline):
        if cancel.is_set():
            logger.info("inference request_id=%s outcome=cancelled", rid)
            raise InferenceCancelled("Inferencia cancelada", rid)
        if self.supervisor is not None:
            self.supervisor.raise_if_failed(rid)
        if time.monotonic() >= deadline:
            logger.warning("inference request_id=%s outcome=timeout", rid)
            raise InferenceTimeout("Prazo de inferencia excedido", rid)

    def _dispatch_timeout(self, rid, cancel, deadline):
        """Recheck after request construction without renewing the HTTP budget."""
        self._check(rid, cancel, deadline)
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise InferenceTimeout("Prazo de inferencia excedido", rid)
        return remaining

    def _http_error(self, exc, rid):
        if self.supervisor is not None:
            self.supervisor.raise_if_failed(rid)
        if isinstance(exc, HTTPError):
            try:
                detail = exc.read(4096).decode("utf-8", errors="replace").casefold()
            except (OSError, AttributeError, TypeError):
                detail = ""
            if exc.code in (400, 404) and "model" in detail and any(word in detail for word in ("not found", "unknown", "not available", "does not exist")):
                raise ModelUnavailable("Modelo solicitado indisponivel", rid) from exc
            raise BackendUnavailable(f"Backend retornou HTTP {exc.code}", rid) from exc
        cause = getattr(exc, "reason", exc)
        if isinstance(cause, (TimeoutError, socket.timeout)):
            logger.warning("inference request_id=%s outcome=http_timeout", rid)
            raise InferenceTimeout("Tempo limite de conexao ou leitura excedido", rid) from exc
        logger.warning("inference request_id=%s outcome=backend_unavailable", rid)
        raise BackendUnavailable(f"Falha de conexao com backend: {cause}", rid) from exc

    def health_check(self) -> bool:
        if self.supervisor is not None:
            self.supervisor.raise_if_failed("")
        path = "/api/version" if self.kind == "ollama" else "/health"
        try:
            with self._opener(Request(self.endpoint + path), timeout=2) as response:
                return response.status == 200
        except (OSError, HTTPError, URLError) as exc:
            self._http_error(exc, "")

    def cancel(self, request_id: str) -> bool:
        with self._lock:
            state = self._requests.get(request_id)
            if state is None:
                return False
            state.set()
            return True

    def _payload(self, request, chat, stream):
        model = request.model or self.model
        if not model:
            raise ConfigurationError("Configure o modelo antes da inferencia", request.request_id or "")
        if self.kind == "llamacpp" and self.model and request.model and request.model != self.model:
            raise ModelUnavailable("Este adaptador esta vinculado a outro modelo", request.request_id or "")
        # Reuse the same role guard as conversational model selection.
        # Unknown aliases retain compatibility; only known non-generators fail here.
        from model_role import generation_blocked
        if generation_blocked(model):
            raise ConfigurationError("Modelo de embeddings nao gera texto", request.request_id or "")
        if request.json_schema is not None:
            if not isinstance(request.json_schema,dict) or request.json_schema.get('type')!='object':
                raise ConfigurationError("Esquema JSON invalido",request.request_id or "")
            if self.kind!='ollama':
                raise UnsupportedOperation("Esquema JSON explicito ainda nao integrado neste backend",request.request_id or "")
        if self.kind == "ollama":
            path = "/api/chat" if chat else "/api/generate"
            body = {"model": model, "stream": stream, "options": {"num_predict": request.max_tokens}}
            if type(request.cpu_only) is not bool:raise ConfigurationError('CPU-only invalido')
            if request.cpu_only:
                body['options']['num_gpu']=0
                if type(request.cpu_threads) is not int or not 1<=request.cpu_threads<=8:raise ConfigurationError('Threads CPU invalidas')
                body['options']['num_thread']=request.cpu_threads
            elif request.cpu_threads is not None:raise ConfigurationError('Threads CPU sem rota CPU')
            if request.keep_alive is not None:
                if type(request.keep_alive) is not int or not 0<=request.keep_alive<=600:
                    raise ConfigurationError("Residencia Ollama invalida")
                body["keep_alive"]=request.keep_alive
            # This imported Qwen3.5 text alias was observed looping on prompt checks.
            # Ask Ollama for the answer channel, not an unbounded thinking pass.
            # Explicit task plans remain separate, structured vehicle calls.
            if request.think is not None:
                if type(request.think) is not bool:
                    raise ConfigurationError("Modo de raciocinio invalido")
                body["think"] = request.think
            elif model.casefold() == "brainnet-qwen35:4b-q4":
                body["think"] = False
            if request.context_tokens is not None:
                if isinstance(request.context_tokens, bool) or not isinstance(request.context_tokens, int) or request.context_tokens <= 0:
                    raise ConfigurationError("Contexto invalido")
                body['options']['num_ctx'] = request.context_tokens
            if request.json_output or request.json_schema is not None:
                body["format"] = request.json_schema if request.json_schema is not None else "json"
                body["options"]["temperature"] = 0
            body.update({"messages": request.messages} if chat else {"prompt": request.prompt})
        else:
            if request.cpu_only or request.cpu_threads is not None:raise UnsupportedOperation('Selecao CPU por pedido exige Ollama')
            path = "/v1/chat/completions" if chat else "/completion"
            body = {"stream": stream, "n_predict": request.max_tokens}
            if chat:
                body = {"model": model, "messages": request.messages, "stream": stream, "max_tokens": request.max_tokens}
                if request.json_output:
                    body["response_format"] = {"type": "json_object"}
                    body["temperature"] = 0
            else:
                body["prompt"] = request.prompt
        if chat and (not isinstance(request.messages, list) or not request.messages):
            raise ConfigurationError("Chat exige lista nao vazia de mensagens", request.request_id or "")
        return path, body, model

    def _run(self, request, chat, streaming, structured=False):
        if (not isinstance(request, InferenceRequest) or isinstance(request.timeout, bool)
            or not isinstance(request.timeout, (int, float)) or not math.isfinite(request.timeout) or request.timeout <= 0
            or isinstance(request.max_tokens, bool) or not isinstance(request.max_tokens, int) or request.max_tokens < 1):
            raise ConfigurationError("Solicitacao ou timeout invalido")
        rid = request.request_id or uuid.uuid4().hex
        path, body, model = self._payload(request, chat, streaming)
        guard = ReasoningLoopGuard() if self.kind == "ollama" and model.casefold() == "brainnet-qwen35:4b-q4" else None
        event = request.cancellation_event if request.cancellation_event is not None else threading.Event()
        with self._lock:
            if rid in self._requests:
                raise ConfigurationError("request_id ja esta em uso", rid)
            self._requests[rid] = event
        deadline = time.monotonic() + request.timeout
        try:
            self._check(rid, event, deadline)
            req = Request(self.endpoint + path, data=json.dumps(body).encode("utf-8"), headers={"Content-Type": "application/json"})
            try:
                with self._opener(req, timeout=self._dispatch_timeout(rid, event, deadline)) as response:
                    if streaming:
                        done = False
                        terminal = {}
                        while True:
                            self._check(rid, event, deadline)
                            line = response.readline()
                            self._check(rid, event, deadline)
                            if not line:
                                break
                            try:
                                line = line.decode("utf-8").strip()
                            except (UnicodeError, AttributeError) as exc:
                                raise InvalidResponse("Fragmento de streaming invalido", rid) from exc
                            if not line or line.startswith(":"):
                                continue
                            if line.startswith("data:"):
                                line = line[5:].strip()
                            if line == "[DONE]":
                                if self.kind == "ollama":
                                    raise InvalidResponse("Marcador de conclusao incompativel", rid)
                                done = True
                                break
                            try:
                                data = json.loads(line)
                            except (ValueError, UnicodeError) as exc:
                                raise InvalidResponse("Fragmento de streaming invalido", rid) from exc
                            if not isinstance(data, dict) or "error" in data:
                                raise InvalidResponse("Objeto de streaming invalido", rid)
                            thinking = ''
                            if self.kind == "ollama":
                                validate_reported_ollama_model(data,model,rid)
                                message = data.get("message", {}) if chat else {}
                                if not isinstance(message, dict):
                                    raise InvalidResponse("Mensagem de streaming invalida", rid)
                                text = message.get("content", "") if chat else data.get("response", "")
                                thinking = message.get("thinking", "") if chat else data.get('thinking', '')
                                done = data.get("done") is True
                            elif chat:
                                choices = data.get("choices")
                                if not isinstance(choices, list) or not choices or not isinstance(choices[0], dict):
                                    raise InvalidResponse("Escolhas de streaming invalidas", rid)
                                delta = choices[0].get("delta", {})
                                if not isinstance(delta, dict):
                                    raise InvalidResponse("Delta de streaming invalido", rid)
                                text = delta.get("content")
                                thinking = delta.get("reasoning_content")
                                done = bool(choices[0].get("finish_reason"))
                            else:
                                text = data.get("content", "")
                                done = data.get("stop") is True
                            if thinking is not None and not isinstance(thinking, str):
                                raise InvalidResponse("Fragmento de pensamento invalido", rid)
                            if text is not None and not isinstance(text, str):
                                raise InvalidResponse("Fragmento nao textual", rid)
                            if guard is not None:
                                text=guard.observe(thinking, text, rid)
                            if thinking and structured:
                                yield {'channel':'THINKING','text':thinking}
                            if text:
                                yield {'channel':'CONTENT','text':text} if structured else text
                            if done:
                                terminal = {'finish_reason': data.get('done_reason') if self.kind == 'ollama' else
                                            (data.get('choices', [{}])[0].get('finish_reason') if chat else data.get('stop_type')),
                                            'output_tokens': data.get('eval_count') if self.kind == 'ollama' else None,
                                            'input_tokens': data.get('prompt_eval_count') if self.kind == 'ollama' else None}
                                for key in ('input_tokens','output_tokens'):
                                    value=terminal[key]
                                    if type(value) is not int or value < 0:
                                        terminal[key]=None
                                if terminal['output_tokens'] is not None and terminal['output_tokens']>request.max_tokens:
                                    raise InvalidResponse("Saida reportada excede limite solicitado",rid)
                                break
                        if not done:
                            raise InvalidResponse("Streaming terminou sem marcador de conclusao", rid)
                        # The consumer may cancel while processing the final content.
                        self._check(rid, event, deadline)
                        if guard is not None:
                            tail=guard.finish(rid,terminal)
                            if tail:
                                yield {'channel':'CONTENT','text':tail} if structured else tail
                        if structured: yield {'channel':'OPERATIONAL','state':'COMPLETED','text':'',
                                              'input_tokens':None,'output_tokens':None,**terminal}
                    else:
                        self._check(rid, event, deadline)
                        try:
                            data = json.loads(response.read().decode("utf-8"))
                        except (ValueError, UnicodeError) as exc:
                            raise InvalidResponse("Resposta JSON invalida", rid) from exc
                        self._check(rid, event, deadline)
                        if not isinstance(data, dict) or "error" in data:
                            raise InvalidResponse("Objeto de resposta invalido", rid)
                        message = {}
                        choice = {}
                        if self.kind == "ollama":
                            validate_reported_ollama_model(data,model,rid)
                            if data.get("done") is not True: raise InvalidResponse("Resposta incompleta", rid)
                            if chat:
                                message = data.get("message")
                                if not isinstance(message, dict):
                                    raise InvalidResponse("Resposta de chat invalida", rid)
                            text = message.get("content") if chat else data.get("response")
                        elif chat:
                            try:
                                choice = data["choices"][0]
                                message = choice["message"]
                                text = message["content"]
                            except (KeyError, IndexError, TypeError) as exc:
                                raise InvalidResponse("Resposta de chat invalida", rid) from exc
                            if not isinstance(choice, dict) or not isinstance(message, dict):
                                raise InvalidResponse("Resposta de chat invalida", rid)
                        else: text = data.get("content")
                        if not isinstance(text, str): raise InvalidResponse("Resposta textual ausente", rid)
                        def count(value):
                            return value if isinstance(value, int) and not isinstance(value, bool) and value >= 0 else None
                        usage = data.get('usage') if isinstance(data.get('usage'), dict) else {}
                        output_tokens = count(data.get('eval_count') if self.kind == 'ollama' else usage.get('completion_tokens'))
                        input_tokens = count(data.get('prompt_eval_count') if self.kind == 'ollama' else usage.get('prompt_tokens'))
                        if output_tokens is not None and output_tokens>request.max_tokens:
                            raise InvalidResponse("Saida reportada excede limite solicitado",rid)
                        reason = data.get('done_reason') if self.kind == 'ollama' else (choice.get('finish_reason') if chat else data.get('stop_type'))
                        native=(message.get('thinking') if chat else data.get('thinking')) if self.kind=='ollama' else (message.get('reasoning_content') if chat else None)
                        native_chars=len(native) if isinstance(native,str) else 0
                        if guard is not None:
                            text=guard.observe(native if isinstance(native,str) else "", text, rid)
                            text+=guard.finish(rid,{'finish_reason':reason,'output_tokens':output_tokens,'input_tokens':input_tokens})
                        yield InferenceResult(rid, model, text, self.kind, output_tokens, input_tokens, reason if isinstance(reason, str) else None,
                            'RECEIVED' if native_chars else 'NOT_PROVIDED',native_chars)
            except (HTTPError, URLError, OSError) as exc:
                self._check(rid, event, deadline)
                self._http_error(exc, rid)
        finally:
            with self._lock:
                self._requests.pop(rid, None)

    def embed(self, request):
        """Explicit bounded batch on the existing Ollama transport, no generation fallback."""
        if self.kind != "ollama":
            return super().embed(request)
        if not isinstance(request, EmbeddingRequest):
            raise ConfigurationError("EmbeddingRequest obrigatorio")
        rid = request.request_id or uuid.uuid4().hex
        if (type(request.timeout) not in (float, int) or not math.isfinite(request.timeout)
                or not 0 < request.timeout <= 120
                or not isinstance(request.inputs, tuple) or not 1 <= len(request.inputs) <= 17
                or any(not isinstance(t,str) or not t.strip() or len(t)>4096 for t in request.inputs)):
            raise ConfigurationError("Lote de embeddings invalido",rid)
        model=request.model or self.model
        from model_role import role
        if role(model)!="EMBEDDING_ONLY":
            raise ConfigurationError("Encoder reconhecido obrigatorio",rid)
        event=request.cancellation_event if request.cancellation_event is not None else threading.Event()
        with self._lock:
            if rid in self._requests:
                raise ConfigurationError("request_id ja esta em uso",rid)
            self._requests[rid]=event
        deadline=time.monotonic()+request.timeout
        try:
            self._check(rid,event,deadline)
            body={"model":model,"input":list(request.inputs),"truncate":False}
            if type(request.cpu_only) is not bool:raise ConfigurationError("Politica CPU invalida",rid)
            if request.cpu_only or model.casefold().rsplit("/",1)[-1].split(":",1)[0] == "qwen3-embedding":
                body["options"]={"num_gpu":0}
            req=Request(self.endpoint+"/api/embed",data=json.dumps(body).encode("utf-8"),
                        headers={"Content-Type":"application/json"})
            try:
                with self._opener(req,timeout=self._dispatch_timeout(rid,event,deadline)) as response:
                    raw=response.read(2_000_001)
                self._check(rid,event,deadline)
                if len(raw)>2_000_000:
                    raise InvalidResponse("Resposta de embeddings excede limite",rid)
                try:
                    data=json.loads(raw.decode("utf-8"))
                except (ValueError,UnicodeError) as exc:
                    raise InvalidResponse("JSON de embeddings invalido",rid) from exc
                if not isinstance(data,dict) or "error" in data:
                    raise InvalidResponse("Resposta de embeddings invalida",rid)
                validate_reported_ollama_model(data,model,rid,required=True)
                reported=data["model"]
                rows=data.get("embeddings")
                if not isinstance(rows,list) or len(rows)!=len(request.inputs):
                    raise InvalidResponse("Quantidade de vetores divergente",rid)
                vectors=[]
                dimension=None
                for row in rows:
                    if not isinstance(row,list) or not 1<=len(row)<=2048:
                        raise InvalidResponse("Dimensao de embedding invalida",rid)
                    if dimension is None: dimension=len(row)
                    if len(row)!=dimension:
                        raise InvalidResponse("Dimensoes de embedding divergentes",rid)
                    try:
                        if any(type(v) not in (int,float) or not math.isfinite(v) for v in row):
                            raise ValueError("invalid coordinate")
                        norm=math.hypot(*row)
                        if not math.isfinite(norm) or norm<=1e-12:
                            raise ValueError("invalid norm")
                        vectors.append(tuple(float(v) for v in row))
                    except (ValueError,OverflowError) as exc:
                        raise InvalidResponse("Vetor de embedding invalido",rid) from exc
                count=data.get("prompt_eval_count")
                self._check(rid,event,deadline)
                return EmbeddingResult(rid,reported,tuple(vectors),
                    count if type(count) is int and count>=0 else None)
            except (HTTPError,URLError,OSError) as exc:
                self._check(rid,event,deadline)
                self._http_error(exc,rid)
        finally:
            with self._lock:
                self._requests.pop(rid,None)

    def _complete(self, request, *, chat):
        # Close explicitly even on implementations without immediate
        # generator finalization; do not leave the request registered.
        events=self._run(request,chat,False)
        try:
            return next(events)
        finally:
            events.close()

    def generate(self, request): return self._complete(request,chat=False)
    def chat(self, request): return self._complete(request,chat=True)
    def stream(self, request, *, chat=False): return self._run(request, chat, True)
    def stream_events(self, request, *, chat=False): return self._run(request, chat, True, True)


class LlamaProcessManager:
    """Supervisao opt-in; reinicio e sempre solicitado explicitamente."""
    def __init__(self, executable: Optional[str], gguf: Optional[str], endpoint="http://127.0.0.1:8080",
                 device="cpu", max_starts=2, recovery_interval=2.0, version=None, context_size=2048,
                 gpu_layers=None, concurrency=None, load_mode=None, device_name="Vulkan0", *, expected_model_sha256=None, projector=None,
                 popen=subprocess.Popen, probe=None, port_probe=None, clock=time.monotonic):
        self.endpoint = _local_endpoint(endpoint)
        port = urlsplit(self.endpoint).port
        if port is None or port in (11434, 11435):
            raise ConfigurationError("llama-server exige porta propria, diferente de 11434 e 11435")
        if (isinstance(max_starts, bool) or not isinstance(max_starts, int) or max_starts < 1
            or isinstance(recovery_interval, bool) or not isinstance(recovery_interval, (int, float))
            or not math.isfinite(recovery_interval) or recovery_interval < 0):
            raise ConfigurationError("Politica de recuperacao invalida")
        if isinstance(context_size, bool) or not isinstance(context_size, int) or context_size < 1:
            raise ConfigurationError("context_size deve ser inteiro positivo")
        if gpu_layers is not None and (isinstance(gpu_layers, bool) or not isinstance(gpu_layers, int) or gpu_layers < 0):
            raise ConfigurationError("gpu_layers deve ser inteiro nao negativo")
        if device == 'cpu' and gpu_layers not in (None, 0):
            raise ConfigurationError("CPU nao aceita camadas GPU")
        if concurrency is not None and (isinstance(concurrency, bool) or not isinstance(concurrency, int) or concurrency < 1):
            raise ConfigurationError("concurrency deve ser inteiro positivo")
        if load_mode not in (None, 'auto', 'none', 'mmap', 'mlock', 'mmap+mlock', 'dio'):
            raise ConfigurationError("load_mode invalido")
        if not isinstance(device_name, str) or not __import__('re').fullmatch(r'Vulkan[0-9]+', device_name):
            raise ConfigurationError("dispositivo Vulkan invalido")
        self.executable, self.gguf, self.device, self.version = executable, gguf, device, version
        self.expected_model_sha256 = expected_model_sha256
        self.projector = projector
        self.context_size = context_size
        self.gpu_layers, self.concurrency, self.load_mode, self.device_name = gpu_layers, concurrency, load_mode, device_name
        self.max_starts, self.recovery_interval = max_starts, float(recovery_interval)
        self._starts, self._process = 0, None
        self._popen, self._probe, self._port_probe, self._clock = popen, probe, port_probe, clock
        self._recent, self._events = deque(maxlen=100), deque(maxlen=100)
        self._lock = threading.Lock()
        self._last_failure_at = None
        self._last_seen_process = None
        self._state = "stopped"
        self._start_time = None
        self._last_exit = None
        self._reason = None
        self._pid = None

    def _record(self, event, reason=None):
        self._events.append({"event": event, "backend": "llamacpp", "pid": self._pid,
            "model": self.gguf, "version": self.version, "device": self.device,
            "start_time": self._start_time, "timestamp": time.time(),
            "exit_code": self._last_exit, "reason": reason})
        logger.info("backend=llamacpp event=%s pid=%s model=%s version=%s device=%s start_time=%s exit_code=%s reason=%s",
                    event, self._pid, self.gguf, self.version, self.device, self._start_time, self._last_exit, reason)

    def _observe_exit(self):
        p = self._process
        if p is None:
            return
        code = p.poll()
        if code is not None and p is not self._last_seen_process:
            self._last_seen_process = p
            self._last_exit = code
            self._last_failure_at = self._clock()
            self._state = "degraded" if self._starts >= self.max_starts else "crashed"
            evidence = "\n".join(self._recent).casefold()
            self._reason = ("vulkan_error_reported" if self.device == "vulkan"
                            and "vulkan" in evidence and ("error" in evidence or "failed" in evidence)
                            else "unexpected_exit")
            self._record("process_exit", self._reason)
            self._record("PROCESS_FAILED", self._reason)

    def _drain(self, pipe):
        if pipe:
            for line in pipe:
                self._recent.append(line.rstrip()[:2000])

    def _occupied(self, host, port):
        if self._port_probe is not None:
            return bool(self._port_probe(host, port))
        try:
            with socket.create_connection((host, port), timeout=0.5):
                return True
        except (OSError, TimeoutError):
            return False

    def status(self):
        with self._lock:
            self._observe_exit()
            return {"state": self._state, "pid": self._pid, "model": self.gguf,
                    "backend": "llamacpp", "version": self.version, "device": self.device,
                    "start_time": self._start_time, "exit_code": self._last_exit,
                    "reason": self._reason, "starts": self._starts, "events": list(self._events)}

    def start(self):
        with self._lock:
            self._observe_exit()
            if self._process is not None and self._process.poll() is None:
                return "owned"
            if self._probe is not None:
                available = self._probe()
            else:
                try:
                    with local_http_opener()(Request(self.endpoint + "/health"), timeout=2) as response:
                        available = response.status == 200
                except (HTTPError, URLError, OSError):
                    available = False
            if available:
                self._process = None
                self._state, self._reason = "external", "external_server"
                self._record("external_server", self._reason)
                return "external"
            u = urlsplit(self.endpoint)
            if self._occupied(u.hostname, u.port):
                self._state, self._reason = "blocked", "port_occupied"
                self._record("start_blocked", self._reason)
                raise BackendUnavailable("Porta ocupada por processo externo; nenhum processo foi encerrado")
            if self._starts >= self.max_starts:
                self._state, self._reason = "degraded", "restart_limit"
                self._record("degraded", self._reason)
                raise ProcessFailed("Limite de inicializacoes do llama-server atingido")
            if self._last_failure_at is not None and self._clock() - self._last_failure_at < self.recovery_interval:
                self._state, self._reason = "recovery_wait", "recovery_interval"
                self._record("start_deferred", self._reason)
                raise ProcessFailed("Intervalo de recuperacao ainda nao terminou")
            if not self.executable or not Path(self.executable).is_file():
                raise ConfigurationError("Executavel llama-server nao configurado ou nao encontrado")
            install_root = Path(os.environ.get("LOCALAPPDATA", "")) / "Programs" / "Ollama"
            if Path(self.executable).resolve().is_relative_to(install_root.resolve()):
                raise ConfigurationError("Use um llama-server independente da instalacao do Ollama")
            if not self.gguf or not Path(self.gguf).is_file():
                raise ModelUnavailable("Modelo GGUF nao configurado ou nao encontrado")
            if self.projector is not None:
                validate_model_artifacts(self.gguf, self.projector, require_vision=True,
                    expected_model_sha256=self.expected_model_sha256)
            elif self.expected_model_sha256 is None:
                validate_model_artifacts(self.gguf)
            else:
                validate_model_artifacts(self.gguf, expected_model_sha256=self.expected_model_sha256)
            if self.device not in ("cpu", "vulkan"):
                raise ConfigurationError("device deve ser cpu ou vulkan")
            args = [self.executable, "--model", self.gguf, "--host", u.hostname, "--port", str(u.port),
                    "--ctx-size", str(self.context_size)]
            args += ["--device", "none", "--n-gpu-layers", "0"] if self.device == "cpu" else ["--device", self.device_name]
            if self.device == 'vulkan' and self.gpu_layers is not None:
                args += ['--n-gpu-layers', str(self.gpu_layers)]
            if self.concurrency is not None:
                args += ['--parallel', str(self.concurrency)]
            if self.projector is not None:
                # Bounded DeskForge profile for the tested independent Vulkan build.
                # A CPU projector prevents an additional large GPU allocation.
                args += ['--mmproj', self.projector, '--batch-size', '64', '--ubatch-size', '64',
                         '--flash-attn', 'on', '--jinja', '--reasoning', 'off',
                         '--image-min-tokens', '1024', '--image-max-tokens', '1024',
                         '--no-mmproj-offload', '--cache-ram', '0', '--ctx-checkpoints', '0',
                         '--cors-origins', 'localhost']
            if self.load_mode is not None:
                try:
                    check = subprocess.run([self.executable, '--help'], capture_output=True, text=True,
                        errors='replace', timeout=10, creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
                except (OSError, subprocess.TimeoutExpired) as exc:
                    raise ConfigurationError('Nao foi possivel verificar --load-mode') from exc
                if check.returncode or '--load-mode' not in check.stdout or self.load_mode not in check.stdout:
                    raise ConfigurationError('Build nao confirma suporte ao load_mode solicitado')
                args += ['--load-mode', self.load_mode]
            try:
                self._process = self._popen(args, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                                            errors="replace", creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            except OSError as exc:
                self._state, self._reason = "start_failed", "spawn_failed"
                self._record("start_failed", self._reason)
                raise ConfigurationError(f"Nao foi possivel iniciar llama-server: {exc}") from exc
            self._starts += 1
            self._pid = getattr(self._process, "pid", None)
            self._start_time = time.time()
            self._last_exit, self._reason, self._state = None, None, "starting"
            self._record("started")
            threading.Thread(target=self._drain, args=(self._process.stdout,), daemon=True).start()
            return "started"

    def raise_if_failed(self, request_id=""):
        with self._lock:
            self._observe_exit()
            if self._process is not None and self._process.poll() is not None:
                raise ProcessFailed(f"llama-server encerrou com codigo {self._last_exit}", request_id)

    def recent_logs(self): return list(self._recent)

    def stop(self, timeout=5.0):
        with self._lock:
            p = self._process
            if p is None: return False
            if p.poll() is None:
                self._record("STOP_REQUESTED", "requested_shutdown")
                p.terminate()
                try: p.wait(timeout=timeout)
                except subprocess.TimeoutExpired:
                    p.kill()
                    p.wait(timeout=timeout)
                self._last_exit = p.returncode
                self._state, self._reason = "stopped", "requested_shutdown"
                # terminate() on Windows uses TerminateProcess, never a cooperative exit.
                self._record("FORCED_TERMINATION", "terminate_api")
                self._record("stopped", self._reason)
            else:
                self._observe_exit()
            self._process = None
            return True


def create_backend(config=None):
    """Selecao explicita; padrao ollama mantem clientes existentes intactos."""
    config = dict(config or {})
    kind = config.get("backend", "ollama")
    if kind == "ollama":
        endpoint = config.get("endpoint") or os.getenv("OLLAMA_HOST", "127.0.0.1:11435")
        if not endpoint.startswith(("http://", "https://")): endpoint = "http://" + endpoint
        return HTTPInferenceBackend(endpoint, config.get("model"), "ollama")
    if kind == "llamacpp":
        endpoint = _local_endpoint(config.get("endpoint", "http://127.0.0.1:8080"))
        if urlsplit(endpoint).port in (None, 11434, 11435):
            raise ConfigurationError("llama-server exige porta propria, diferente de 11434 e 11435")
        return HTTPInferenceBackend(endpoint, config.get("model"), "llamacpp", supervisor=config.get("supervisor"))
    raise ConfigurationError("backend deve ser ollama ou llamacpp")



def supervised_conversation_backend(supervisor, endpoint, model):
    """Use the current Ollama owner if configured, without implicit failover.

    The legacy independent llama.cpp motor backend is not a conversation
    backend. Preserve the explicitly configured Ollama conversation path
    for that case, rather than silently changing models/protocols.
    """
    if supervisor is not None and getattr(supervisor,'kind',None)=='ollama':
        if _local_endpoint(supervisor.endpoint)!=_local_endpoint(endpoint):
            raise ConfigurationError('Conversation and supervisor endpoints differ')
        return supervisor.backend(model)
    return HTTPInferenceBackend(endpoint,model,'ollama')


def report_conversation_failure(supervisor,exc,budget):
    """Only forward eligible failures with sufficient existing task margin."""
    if (supervisor is None or getattr(supervisor,'kind',None)!='ollama'
            or not isinstance(exc,(BackendUnavailable,ProcessFailed))):
        return
    try:
        import time
        if budget.cancellation_event.is_set() or budget.deadline_monotonic-time.monotonic()<3.5:
            return
        supervisor.report_failure(exc)
    except Exception:
        # Keep the original inference error and completed budget receipt.
        pass


# Explicit single-turn cloud egress only. These two exact free variants came
# from review/free-teacher-recovery. Never register them in local Ollama,
# automatic conversation routing, memory extraction, or the actuator.
FREE_REMOTE_MODELS = (
    "nvidia/nemotron-3.5-super-vl:free",
    "nvidia/nemotron-3-ultra-550b-a55b:free",
)
_FREE_REMOTE_BASE = "https://openrouter.ai/api/v1"
_FREE_REMOTE_MAX_BYTES = 128 * 1024
DECIDER_MODEL='perplexity/pplx-decider-v1.3:free'


def _free_zero(value):
    from decimal import Decimal, InvalidOperation
    if type(value) not in (str, int, float):
        return False
    try:
        return Decimal(str(value)) == Decimal(0)
    except (InvalidOperation, ValueError):
        return False


def _free_remote_json(transport, req, budget, seconds):
    budget.check_active()
    remaining = budget.deadline_monotonic - time.monotonic()
    if remaining <= 0:
        budget.check_active()
    with transport(req, timeout=min(seconds, max(.001, remaining))) as response:
        raw = response.read(_FREE_REMOTE_MAX_BYTES + 1)
    budget.check_active()
    if len(raw) > _FREE_REMOTE_MAX_BYTES:
        raise ValueError("oversized response")
    value = json.loads(raw)
    if not isinstance(value, dict):
        raise ValueError("invalid response")
    return value


def _free_remote_price_check(model, transport, budget):
    from urllib.parse import quote
    if model not in FREE_REMOTE_MODELS:
        return False
    data = _free_remote_json(transport,
        Request(_FREE_REMOTE_BASE + "/model/" + quote(model, safe="/:"), method="GET"),
        budget, 5).get("data")
    if not isinstance(data, dict) or data.get("id") != model:
        return False
    pricing = data.get("pricing")
    # Require advertised prompt and completion price exactly zero. Reject any
    # advertised extra nonzero or unknown component; no paid alias substitution.
    return (isinstance(pricing, dict) and {"prompt", "completion"} <= pricing.keys()
            and all(_free_zero(v) for v in pricing.values()))


# Local API vault: Windows generic credential, same user/device only.
# No repository file, clipboard access, environment mutation, or bridge getter.
API_KEY_PROVIDERS={
    'openrouter':('BRAINNET/OpenRouter/API-key/v1','OPENROUTER_API_KEY','OpenRouter · padrão opcional'),
    'openrouter_super':('BRAINNET/OpenRouter/Nemotron-Super-VL/API-key/v1','OPENROUTER_NEMOTRON_SUPER_API_KEY','OpenRouter · Nemotron 3.5 Super VL'),
    'openrouter_ultra':('BRAINNET/OpenRouter/Nemotron-Ultra/API-key/v1','OPENROUTER_NEMOTRON_ULTRA_API_KEY','OpenRouter · Nemotron 3 Ultra'),
    'openrouter_decider':('BRAINNET/OpenRouter/Decider-V1.3/API-key/v1','OPENROUTER_DECIDER_API_KEY','OpenRouter · Decider V1.3'),
}
FREE_REMOTE_KEY_SLOTS={FREE_REMOTE_MODELS[0]:'openrouter_super',FREE_REMOTE_MODELS[1]:'openrouter_ultra'}



# Catalog metadata only, outside the checkout. Keys remain in WinCred.
_CLOUD_CATALOG_LOCK=threading.RLock()
_CLOUD_BATCH_LOCK=threading.Lock()
_CLOUD_ROLES=('thinking','action','vision','review','general')
_CLOUD_MAX_MODELS=24

def _cloud_catalog_path():
    root=os.getenv('LOCALAPPDATA')
    if not root or not Path(root).is_absolute():
        raise ValueError('LOCALAPPDATA unavailable')
    return Path(root)/'BRAINNET'/'cloud_specialists_v1.json'

def _cloud_model_id(value):
    import re
    return isinstance(value,str) and len(value)<=160 and bool(re.fullmatch(
        r'[A-Za-z0-9][A-Za-z0-9_.-]*/[A-Za-z0-9][A-Za-z0-9_.-]*(?::free)?',value))

def _cloud_slot(model):
    import hashlib
    return FREE_REMOTE_KEY_SLOTS.get(model) or 'cloud_'+hashlib.sha256(model.encode()).hexdigest()

def _cloud_public_text(value, limit):
    import re
    return (isinstance(value,str) and len(value.encode('utf-8'))<=limit
        and not re.search(r'(?i)\b(?:sk-(?:or-v1-)?[a-z0-9_-]{12,}|nvapi-[a-z0-9_-]+|bearer\s+\S+|(?:senha|password|api[_ -]?key)\s*[:=]\s*\S+)',value))

def _cloud_profile(value):
    if not isinstance(value,dict) or set(value)!= {'model','role','instructions','paid','prompt_cap','completion_cap'}:
        raise ValueError('invalid profile')
    model=value['model']
    if not _cloud_model_id(model) or value['role'] not in _CLOUD_ROLES or type(value['paid']) is not bool:
        raise ValueError('invalid model or role')
    if not _cloud_public_text(value['instructions'],2000):
        raise ValueError('invalid instructions')
    for k in ('prompt_cap','completion_cap'):
        v=value[k]
        if type(v) not in (int,float) or not math.isfinite(v) or not 0<=v<=100:
            raise ValueError('invalid rate cap')
    if not value['paid'] and (value['prompt_cap'] or value['completion_cap']):
        raise ValueError('free profile cannot set paid rates')
    if value['paid'] and not (value['prompt_cap'] or value['completion_cap']):
        raise ValueError('paid profile requires rate cap')
    if model in FREE_REMOTE_MODELS and value['paid']:
        raise ValueError('free model cannot be paid')
    return dict(value)

def _cloud_profiles():
    defaults={model:{'model':model,'role':role,'instructions':'','paid':False,'prompt_cap':0,'completion_cap':0}
              for model,role in zip(FREE_REMOTE_MODELS,('vision','thinking'))}
    with _CLOUD_CATALOG_LOCK:
        path=_cloud_catalog_path()
        if not path.exists():return defaults
        if path.stat().st_size>128*1024:raise ValueError('oversized catalog')
        value=json.loads(path.read_text(encoding='utf-8'))
        if not isinstance(value,list) or len(value)>_CLOUD_MAX_MODELS:
            raise ValueError('invalid catalog')
        seen=set()
        for row in value:
            profile=_cloud_profile(row)
            if profile['model'] in seen:raise ValueError('duplicate model')
            seen.add(profile['model'])
            defaults[profile['model']]=profile
        if len(defaults)>_CLOUD_MAX_MODELS:raise ValueError('catalog full')
        return defaults

def _api_key_spec(provider):
    if not isinstance(provider,str):return None
    fixed=API_KEY_PROVIDERS.get(provider)
    if fixed:return fixed
    if not provider.startswith('cloud_') or len(provider)!=70:return None
    try:
        for model in _cloud_profiles():
            if _cloud_slot(model)==provider:
                return ('BRAINNET/OpenRouter/Specialist/'+provider[6:]+'/v1',None,model)
    except Exception:pass
    return None

def _cloud_known_secrets(profiles):
    slots=['openrouter',*(_cloud_slot(model) for model in profiles)]
    return tuple(key for slot in slots for _,_,key in [_api_key_material(slot)] if key)

def cloud_specialist_catalog(action='list',profile=None):
    """Local metadata CRUD; never accept a credential field or perform inference."""
    try:
        with _CLOUD_CATALOG_LOCK:
            profiles=_cloud_profiles()
            if action=='save':
                item=_cloud_profile(profile)
                if any(key in item['instructions'] or key in item['model'] for key in _cloud_known_secrets(profiles)):
                    return {'ok':False,'status':'SECRET_REJECTED'}
                profiles[item['model']]=item
                if len(profiles)>_CLOUD_MAX_MODELS:return {'ok':False,'status':'CATALOG_FULL'}
                path=_cloud_catalog_path();path.parent.mkdir(parents=True,exist_ok=True)
                tmp=path.with_name(path.name+'.'+uuid.uuid4().hex+'.tmp')
                try:
                    tmp.write_text(json.dumps(list(profiles.values()),ensure_ascii=False),encoding='utf-8')
                    os.replace(tmp,path)
                finally:
                    if tmp.exists():tmp.unlink()
            elif action!='list':return {'ok':False,'status':'INVALID_ACTION'}
            rows=[]
            for model,row in profiles.items():
                slot=_cloud_slot(model)
                state=api_key_vault_status(slot)
                rows.append({**row,'slot':slot,'key_configured':state['configured'],
                             'key_stored':state['stored'],'key_source':state['source']})
            return {'ok':True,'status':'SAVED' if action=='save' else 'READY','models':rows}
    except Exception:return {'ok':False,'status':'CATALOG_UNAVAILABLE'}

def _valid_local_api_key(value):
    return isinstance(value,str) and 8<=len(value)<=512 and all(33<=ord(c)<=126 for c in value)


def _windows_vault_adapter():
    if os.name!='nt':return None
    try:
        import win32cred
        return win32cred
    except Exception:return None


def _credential_missing(exc):
    return getattr(exc,'winerror',None)==1168 or (bool(exc.args) and exc.args[0]==1168)


def _read_api_key_vault(provider,adapter=None):
    """Internal only. No exceptions, raw provider messages or secrets in receipts."""
    spec=_api_key_spec(provider)
    if spec is None:return 'PROVIDER_REJECTED',None
    cred=adapter if adapter is not None else _windows_vault_adapter()
    if cred is None:return 'VAULT_UNAVAILABLE',None
    try:
        row=cred.CredRead(spec[0],cred.CRED_TYPE_GENERIC,0)
        blob=row.get('CredentialBlob') if isinstance(row,dict) else None
        key=blob.decode('utf-16-le') if isinstance(blob,bytes) else None
        if not _valid_local_api_key(key):return 'VAULT_INVALID',None
        return 'STORED',key
    except Exception as exc:
        return ('MISSING',None) if _credential_missing(exc) else ('VAULT_UNAVAILABLE',None)


def _api_key_material(provider,adapter=None):
    state,key=_read_api_key_vault(provider,adapter)
    if key:return state,'windows_credential_manager',key
    spec=_api_key_spec(provider)
    legacy=os.getenv(spec[1],'').strip() if spec is not None and spec[1] else ''
    if _valid_local_api_key(legacy):return state,'environment',legacy
    return state,'none',None


def _free_remote_key(model):
    """Model override -> explicitly shared OpenRouter default. Never another model/provider."""
    slot=FREE_REMOTE_KEY_SLOTS.get(model)
    if not slot:return 'none',None
    _,source,key=_api_key_material(slot)
    if key:return slot+':'+source,key
    _,source,key=_api_key_material('openrouter')
    return 'openrouter:'+source if key else 'none',key


def api_key_vault_status(provider,*,adapter=None):
    state,source,key=_api_key_material(provider,adapter)
    return {'ok':state not in ('PROVIDER_REJECTED',),'provider':provider,
            'vault_state':state,'source':source,'configured':bool(key),
            'stored':state=='STORED','validity':'NOT_TESTED'}


def _store_api_key(provider,key,adapter=None):
    """Called only from native masked dialog, never a public bridge method."""
    spec=_api_key_spec(provider)
    if spec is None or not _valid_local_api_key(key):
        return {'ok':False,'status':'INVALID_KEY_OR_PROVIDER'}
    cred=adapter if adapter is not None else _windows_vault_adapter()
    if cred is None:return {'ok':False,'status':'VAULT_UNAVAILABLE'}
    try:
        cred.CredWrite({'Type':cred.CRED_TYPE_GENERIC,'TargetName':spec[0],
            'CredentialBlob':key,'Persist':cred.CRED_PERSIST_LOCAL_MACHINE,
            'UserName':'BRAINNET','Comment':'BRAINNET local API credential'},0)
        state,readback=_read_api_key_vault(provider,cred)
        import hmac
        if state!='STORED' or not hmac.compare_digest(readback,key):
            return {'ok':False,'status':'WRITE_UNCONFIRMED'}
        return {**api_key_vault_status(provider,adapter=cred),'status':'SAVED'}
    except Exception:
        return {'ok':False,'status':'VAULT_WRITE_FAILED'}


def _delete_api_key(provider,adapter=None):
    spec=_api_key_spec(provider)
    if spec is None:return {'ok':False,'status':'PROVIDER_REJECTED'}
    cred=adapter if adapter is not None else _windows_vault_adapter()
    if cred is None:return {'ok':False,'status':'VAULT_UNAVAILABLE'}
    try:cred.CredDelete(spec[0],cred.CRED_TYPE_GENERIC,0)
    except Exception as exc:
        if not _credential_missing(exc):return {'ok':False,'status':'VAULT_DELETE_FAILED'}
    result=api_key_vault_status(provider,adapter=cred)
    if result['vault_state']!='MISSING':return {'ok':False,'status':'DELETE_UNCONFIRMED'}
    return {**result,'status':'REMOVED'}


def free_remote_status(budget, *, opener=None):
    """Public price metadata only. Does not test inference or expose the key."""
    from adaptive_resource_controller import BudgetExhausted
    transport = local_http_opener() if opener is None else opener
    rows = []
    for model in FREE_REMOTE_MODELS:
        budget.check_active()
        try:
            free = _free_remote_price_check(model, transport, budget)
            state = "FREE_PRICE_CONFIRMED" if free else "FREE_PRICE_UNCONFIRMED"
        except BudgetExhausted:
            raise
        except Exception:
            state = "CATALOG_UNAVAILABLE"
        key_source,key=_free_remote_key(model)
        rows.append({"model": model, "status": state, "inference": "NOT_TESTED",
                     "key_configured":bool(key),"key_source":key_source})
    return {"models": rows, "key_configured": any(row["key_configured"] for row in rows)}


def free_remote_question(model, question, budget, *, opener=None):
    """Send only the explicitly marked public text; no history, tools or images."""
    from adaptive_resource_controller import BudgetExhausted
    if model not in FREE_REMOTE_MODELS:
        return {"status": "FREE_REMOTE_MODEL_REJECTED"}
    if not isinstance(question, str) or not question.strip() or len(question.encode("utf-8")) > 8000:
        return {"status": "FREE_REMOTE_INPUT_REJECTED"}
    # Reject some obvious leaked credentials even when marked public.
    # Not a privacy classifier; the user must still explicitly attest each prompt.
    import re
    if re.search(r"(?i)\b(?:sk-or-v1-[a-z0-9]+|bearer\s+[^\s]+|(?:senha|password|api[_ -]?key)\s*[:=]\s*\S+)", question):
        return {"status": "FREE_REMOTE_INPUT_REJECTED"}
    _,key = _free_remote_key(model)
    if not key:
        return {"status": "FREE_REMOTE_KEY_MISSING"}
    transport = local_http_opener() if opener is None else opener
    budget.check_active()
    try:
        if not _free_remote_price_check(model, transport, budget):
            return {"status": "FREE_REMOTE_PRICE_UNCONFIRMED"}
    except BudgetExhausted:
        raise
    except Exception:
        return {"status": "FREE_REMOTE_CATALOG_UNAVAILABLE"}
    budget.check_active()
    estimated = 512
    remaining = budget.deadline_monotonic - time.monotonic()
    if remaining <= 1:
        return {"status": "FREE_REMOTE_TIMEOUT"}
    operation = budget.begin_inference(estimated_tokens=estimated)
    status = "FREE_REMOTE_UNAVAILABLE"
    usage = {}
    confirmed = False
    try:
        budget.record_inference("openrouter_free_trial", model, "INFERENCE_RUNNING")
        payload = {"model": model, "messages": [
            {"role": "system", "content": "Responda à pergunta pública em português, indicando incertezas. Não execute ações."},
            {"role": "user", "content": question}],
            "max_tokens": estimated, "stream": False, "usage": {"include": True},
            "provider": {"only": ["nvidia"], "allow_fallbacks": False,
                         "max_price": {"prompt": 0, "completion": 0, "request": 0, "image": 0}}}
        req = Request(_FREE_REMOTE_BASE + "/chat/completions",
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json", "Authorization": "Bearer " + key},
            method="POST")
        data = _free_remote_json(transport, req, budget, 35)
        usage = data.get("usage")
        if not isinstance(usage, dict):
            usage = {}
        if not _free_zero(usage.get("cost")) or usage.get("is_byok") is True:
            status = "FREE_REMOTE_COST_UNCONFIRMED"
            return {"status": status}
        # OpenRouter can resolve its alias or omit the :free suffix on the
        # reported name; require either the allowlisted alias or its known,
        # versioned identity and a separate zero-cost usage receipt.
        aliases = {model, model.removesuffix(":free")}
        if model == FREE_REMOTE_MODELS[0]:
            aliases.update(("nvidia/nemotron-3.5-super-vl-20261015:free", "nvidia/nemotron-3.5-super-vl-20261015"))
        elif model == FREE_REMOTE_MODELS[1]:
            aliases.update(("nvidia/nemotron-3-ultra-550b-a55b-20260604:free", "nvidia/nemotron-3-ultra-550b-a55b-20260604"))
        if data.get("model") not in aliases:
            status = "FREE_REMOTE_MODEL_UNCONFIRMED"
            return {"status": status}
        choice = data["choices"][0]
        message = choice["message"]
        content = message.get("content")
        finish = choice.get("finish_reason")
        if finish not in ("stop", "length") or message.get("tool_calls") or not isinstance(content, str) or not content.strip() or key in content:
            status = "FREE_REMOTE_RESPONSE_UNCONFIRMED"
            return {"status": status}
        reported = usage.get("completion_tokens")
        if type(reported) is not int or not 0 <= reported <= estimated:
            status = "FREE_REMOTE_RESPONSE_UNCONFIRMED"
            return {"status": status}
        confirmed = True
        status = "FREE_REMOTE_RESPONSE" if finish == "stop" else "FREE_REMOTE_PARTIAL"
        return {"status": status, "text": content.strip(), "model": model,
                "reported_model": data["model"], "cost_usd_reported": 0,
                "prompt_tokens": usage.get("prompt_tokens"), "completion_tokens": reported}
    except BudgetExhausted:
        raise
    except HTTPError as exc:
        status = {401: "FREE_REMOTE_KEY_REJECTED", 402: "FREE_REMOTE_NO_FREE_ROUTE",
                  403: "FREE_REMOTE_ACCESS_DENIED", 429: "FREE_REMOTE_QUOTA"}.get(exc.code, "FREE_REMOTE_UNAVAILABLE")
        return {"status": status}
    except Exception:
        return {"status": status}
    finally:
        budget.finish_inference(operation, reported_tokens=usage.get("completion_tokens"),
            reported_input_tokens=usage.get("prompt_tokens"), confirmed=confirmed)
        budget.record_inference("openrouter_free_trial", model,
            "INFERENCE_FINISHED" if confirmed else "INFERENCE_FAILED")


def free_remote_command(text, budget, *, opener=None):
    """Explicit ingress. Listing never sends a prompt; every turn opts in anew."""
    output = {"logs": [], "dispatched": False, "semantic_learning_blocked": True,
              "moac_diagnostic": True, "goal_verified": False, "facts_verified": False}
    stripped = text.strip()
    if stripped.casefold() == "/modelo gratuito listar":
        receipt = free_remote_status(budget, opener=opener)
        lines = [row["model"] + " — " + row["status"] + "; "+("chave configurada" if row["key_configured"] else "chave ausente")+"; inferência não testada"
                 for row in receipt["models"]]
        return {**output, "status": "FREE_REMOTE_CATALOG", "free_remote_catalog": receipt,
                "reply": "Modelos remotos de avaliação (OpenRouter/NVIDIA):\n" + "\n".join(lines)
                         + ("\nChave local configurada para pelo menos um modelo (validade não testada)." if receipt["key_configured"]
                            else "\nAbra Configurações → Chaves API → OpenRouter. Não cole a chave no chat.")
                         + "\nCotas e retenção de dados podem se aplicar. Somente perguntas públicas."}
    import re
    match = re.fullmatch(r"/modelo gratuito enviar-publico\s+(\S+)\s*::\s*(.+)", stripped, re.I | re.S)
    if match is None:
        return {**output, "status": "FREE_REMOTE_EXPLICIT_REQUIRED",
                "reply": "Use /modelo gratuito listar ou /modelo gratuito enviar-publico <id> :: <pergunta pública>. "
                         "Somente o texto após :: será enviado para OpenRouter/NVIDIA; dados podem ser registrados. Não envie informações privadas."}
    model, question = match.groups()
    receipt = free_remote_question(model, question, budget, opener=opener)
    status = receipt["status"]
    if "text" in receipt:
        body = receipt["text"]
        detail = "\n\nFonte: " + model + " (remoto; custo USD 0 informado, conteúdo não verificado). Consulta textual sem atuador. Para agir, use /modelo operar-publico com um escopo explícito."
        if status == "FREE_REMOTE_PARTIAL":
            detail += " Resposta parcial por limite de saída."
        return {**output, "status": status, "reply": body + detail,
                "free_remote_receipt": {k:v for k,v in receipt.items() if k!="text"}}
    messages = {
        "FREE_REMOTE_KEY_MISSING": "Abra Configurações → Chaves API e salve a chave deste modelo ou a chave padrão do OpenRouter na janela nativa. Não cole a chave no chat.",
        "FREE_REMOTE_KEY_REJECTED": "A chave não foi aceita; verifique a configuração local.",
        "FREE_REMOTE_QUOTA": "Cota ou limite temporário atingido. Não repetimos a consulta.",
        "FREE_REMOTE_NO_FREE_ROUTE": "Não existe rota gratuita aceita neste momento.",
        "FREE_REMOTE_INPUT_REJECTED": "Entrada vazia, longa demais ou com possível credencial. Use somente texto público.",
        "FREE_REMOTE_PRICE_UNCONFIRMED": "O catálogo não confirmou preço zero para o ID exato; nenhuma pergunta foi enviada.",
        "FREE_REMOTE_COST_UNCONFIRMED": "O provedor não confirmou custo zero; a resposta foi descartada. Confira o painel de uso.",
        "FREE_REMOTE_CATALOG_UNAVAILABLE": "Catálogo remoto indisponível; nenhuma pergunta foi enviada.",
        "FREE_REMOTE_MODEL_REJECTED": "Modelo fora da lista explícita de variantes gratuitas.",
    }
    return {**output, "status": status, "reply": messages.get(status, "Consulta remota indisponível ou não confirmada ("+status+").")
        + " Nenhum fallback pago, ação local ou aprendizagem automática foi acionado.", "free_remote_receipt": receipt}


_CLOUD_ROLE_PROMPTS={
    'thinking':'Analise o objetivo, decomponha dependencias e proponha um plano verificavel.',
    'action':'Proponha a proxima acao concreta, seus requisitos e efeito observavel. Nao afirme que foi executada.',
    'vision':'Descreva somente o conteudo visivel da imagem fornecida; diferencie observacao e hipotese.',
    'review':'Revise riscos, lacunas, criterios de validacao e alternativas.',
    'general':'Responda a subtarefa com clareza e indique incertezas.',
}

def _cloud_image(value):
    import base64,binascii
    if value is None:return None
    if not isinstance(value,str) or len(value)>1400000:raise ValueError('image too large')
    prefix,sep,encoded=value.partition(',')
    if sep!=',' or prefix not in ('data:image/png;base64','data:image/jpeg;base64'):
        raise ValueError('invalid image')
    try:raw=base64.b64decode(encoded,validate=True)
    except (ValueError,binascii.Error):raise ValueError('invalid image') from None
    if not raw or len(raw)>1024*1024:raise ValueError('image too large')
    if prefix=='data:image/png;base64' and not raw.startswith(b'\x89PNG\r\n\x1a\n'):
        raise ValueError('invalid png')
    if prefix=='data:image/jpeg;base64' and not raw.startswith(b'\xff\xd8\xff'):
        raise ValueError('invalid jpeg')
    return value

def _cloud_price(profile, transport, budget, image):
    from decimal import Decimal
    from urllib.parse import quote
    model=profile['model']
    data=_free_remote_json(transport,Request(_FREE_REMOTE_BASE+'/model/'+quote(model,safe='/:'),
        method='GET'),budget,6).get('data')
    if not isinstance(data,dict) or data.get('id')!=model:return False
    if image:
        architecture=data.get('architecture')
        if not isinstance(architecture,dict) or 'image' not in (architecture.get('input_modalities') or []):
            return False
    pricing=data.get('pricing')
    if not isinstance(pricing,dict) or not {'prompt','completion'}<=pricing.keys():return False
    if not profile['paid']:return all(_free_zero(v) for v in pricing.values())
    # Catalog quotes USD/token; provider routing limits are USD/million tokens.
    # Other nonzero or unrecognized charges are not authorized by these caps.
    try:
        for field,v in pricing.items():
            if field not in ('prompt','completion'):
                if not _free_zero(v):return False
                continue
            if type(v) not in (str,int,float):return False
            price=Decimal(str(v))
            if not price.is_finite() or price<0 or price*1000000>Decimal(str(profile[field+'_cap'])):
                return False
        return True
    except Exception:return False

def _cloud_model_matches(model,reported):
    if not isinstance(reported,str):return False
    allowed={model}
    if model.endswith(':free'):allowed.add(model.removesuffix(':free'))
    if model==FREE_REMOTE_MODELS[0]:allowed.update(('nvidia/nemotron-3.5-super-vl-20261015:free','nvidia/nemotron-3.5-super-vl-20261015'))
    if model==FREE_REMOTE_MODELS[1]:allowed.update(('nvidia/nemotron-3-ultra-550b-a55b-20260604:free','nvidia/nemotron-3-ultra-550b-a55b-20260604'))
    return reported in allowed

def _cloud_job(profile, objective, task, image, key, budget, transport, secrets, collection_confirmed=False, *, catalog_confirmed=False):
    from adaptive_resource_controller import BudgetExhausted
    from decimal import Decimal
    model=profile['model'];role=profile['role'];started=time.monotonic()
    result={'model':model,'role':role,'status':'UNAVAILABLE','verified':False,'dispatched':False}
    operation=None;usage={};confirmed=False
    try:
        if not catalog_confirmed and not _cloud_price(profile,transport,budget,image):
            return {**result,'status':'PRICE_OR_MODALITY_UNCONFIRMED'}
        budget.check_active()
        operation=budget.begin_inference(estimated_tokens=1024)
        budget.record_inference('openrouter_specialist',model,'INFERENCE_RUNNING')
        content='Objetivo compartilhado:\n'+objective+'\n\nSua subtarefa:\n'+task
        if image:content=[{'type':'text','text':content},{'type':'image_url','image_url':{'url':image}}]
        system='Responda em português. Você é um especialista remoto, sem acesso a ferramentas locais. '+_CLOUD_ROLE_PROMPTS[role]
        if profile['instructions']:system+='\nInstruções adicionais do operador:\n'+profile['instructions']
        provider={'allow_fallbacks':False,'data_collection':'allow' if collection_confirmed is True else 'deny',
                  'max_price':{'prompt':profile['prompt_cap'],'completion':profile['completion_cap'],'request':0,'image':0}}
        if model in FREE_REMOTE_MODELS:provider['only']=['nvidia']
        payload={'model':model,'messages':[{'role':'system','content':system},{'role':'user','content':content}],
                 'max_tokens':1024,'stream':False,'usage':{'include':True},'provider':provider}
        request=Request(_FREE_REMOTE_BASE+'/chat/completions',data=json.dumps(payload).encode('utf-8'),
            headers={'Content-Type':'application/json','Authorization':'Bearer '+key},method='POST')
        data=_free_remote_json(transport,request,budget,75)
        usage=data.get('usage') if isinstance(data.get('usage'),dict) else {}
        raw_cost=usage.get('cost')
        if type(raw_cost) not in (str,int,float) or usage.get('is_byok') is True:
            return {**result,'status':'COST_UNCONFIRMED'}
        cost=Decimal(str(raw_cost))
        if not cost.is_finite() or cost<0 or cost>1000 or (not profile['paid'] and cost!=0):
            return {**result,'status':'COST_UNCONFIRMED'}
        result['cost_usd_reported']=float(cost)
        if not _cloud_model_matches(model,data.get('model')):
            return {**result,'status':'MODEL_UNCONFIRMED'}
        choice=data['choices'][0];message=choice['message'];text=message.get('content')
        finish=choice.get('finish_reason')
        if (finish not in ('stop','length') or message.get('tool_calls') or not isinstance(text,str)
                or not text.strip() or any(secret in text for secret in secrets)):
            return {**result,'status':'RESPONSE_UNCONFIRMED'}
        reported=usage.get('completion_tokens')
        if type(reported) is not int or not 0<=reported<=1024:
            return {**result,'status':'TOKEN_LIMIT_UNCONFIRMED'}
        confirmed=True
        return {**result,'status':'RESPONSE' if finish=='stop' else 'PARTIAL','text':text.strip(),
                'reported_model':data['model'],'prompt_tokens':usage.get('prompt_tokens'),
                'completion_tokens':reported,'elapsed_s':round(time.monotonic()-started,2)}
    except BudgetExhausted:return {**result,'status':'TIMEOUT_UNCONFIRMED'}
    except HTTPError as exc:return {**result,'status':_cloud_http_category(exc),'http_status':exc.code}
    except Exception:return result
    finally:
        if operation is not None:
            budget.finish_inference(operation,reported_tokens=usage.get('completion_tokens'),
                reported_input_tokens=usage.get('prompt_tokens'),confirmed=confirmed)
            budget.record_inference('openrouter_specialist',model,'INFERENCE_FINISHED' if confirmed else 'INFERENCE_FAILED')

def cloud_specialist_batch(objective, jobs, public_confirmed=False, paid_confirmed=False, collection_confirmed=False, *, opener=None):
    """One bounded parallel group. All jobs are selected by the operator.
    Explicit public text/image only. No implicit context, actions, retries or learning.
    """
    from concurrent.futures import ThreadPoolExecutor
    from adaptive_resource_controller import SharedTaskBudget,ExecutionLimits
    if public_confirmed is not True:return {'ok':False,'status':'PUBLIC_CONFIRMATION_REQUIRED'}
    if not _CLOUD_BATCH_LOCK.acquire(False):return {'ok':False,'status':'BUSY'}
    try:
        if not _cloud_public_text(objective,4000) or not objective.strip() or not isinstance(jobs,list) or not 1<=len(jobs)<=3:
            return {'ok':False,'status':'INVALID_BATCH'}
        profiles=_cloud_profiles()
        secrets=_cloud_known_secrets(profiles)
        selected=[];seen=set()
        for job in jobs:
            if not isinstance(job,dict) or set(job)!={'model','task','image'}:return {'ok':False,'status':'INVALID_JOB'}
            model=job['model'];task=job['task']
            if not isinstance(model,str) or model not in profiles or model in seen or not _cloud_public_text(task,4000) or not task.strip():
                return {'ok':False,'status':'INVALID_JOB'}
            seen.add(model);profile=profiles[model]
            if profile['paid'] and paid_confirmed is not True:return {'ok':False,'status':'PAID_CONFIRMATION_REQUIRED'}
            try:image=_cloud_image(job['image'])
            except ValueError:return {'ok':False,'status':'INVALID_IMAGE'}
            if image and profile['role']!='vision':return {'ok':False,'status':'IMAGE_REQUIRES_VISION_ROLE'}
            if any(k in objective or k in task or k in profile['instructions'] for k in secrets):
                return {'ok':False,'status':'SECRET_REJECTED'}
            _,_,key=_api_key_material(_cloud_slot(model))
            # New catalog never silently borrows another slot or the shared key.
            if not key:return {'ok':False,'status':'KEY_MISSING','model':model}
            selected.append((profile,task,image,key))
        budget=SharedTaskBudget(uuid.uuid4().hex,'BALANCED',time.monotonic()+90,threading.Event(),
            ExecutionLimits(3,len(selected),0,1024*len(selected)))
        def run(row):
            profile,task,image,key=row
            return _cloud_job(profile,objective,task,image,key,budget,
                opener if opener is not None else local_http_opener(),secrets,collection_confirmed)
        with ThreadPoolExecutor(max_workers=len(selected),thread_name_prefix='cloud-specialist') as executor:
            rows=list(executor.map(run,selected))
        return {'ok':True,'status':'COMPLETED','results':rows,'goal_verified':False,
                'semantic_learning_blocked':True,'dispatched':False}
    except Exception:return {'ok':False,'status':'BATCH_UNAVAILABLE'}
    finally:_CLOUD_BATCH_LOCK.release()


# Local tools are not arbitrary code or URLs. The explicit operator scope
# determines the exact admissible operations before the first remote request.
_CLOUD_OPERATION_SCOPES={
    'iniciar':('inspect_start_menu','open_start_menu'),
    'paint':('open_application',),
    'notepad':('open_application',),
    'calculator':('open_application',),
    'cursor':('move_own_cursor',),
    'monitor1':('observe_monitor',),
    'monitor2':('observe_monitor',),
    'teste-visao':('observe_visual_fixture',),
}
_CLOUD_TOOL_DESCRIPTIONS={
    'inspect_start_menu':'Observe se o menu Iniciar esta aberto.',
    'open_start_menu':'Abra o menu Iniciar e confirme visualizacao pelo verificador local.',
    'open_application':'Abra somente o aplicativo explicitamente autorizado no escopo; confirme a janela.',
    'move_own_cursor':'Mova apenas o cursor virtual da BrainNet, nao o mouse humano.',
    'observe_monitor':'Capture uma unica imagem do monitor explicitamente autorizado como publico.',
    'observe_visual_fixture':'Gere um quadro geometrico sintetico sem acessar a tela real.',
}
_CLOUD_DIRECTION=('left','right','up','down','any')

def _cloud_tool_specs(scope):
    tools=[]
    for name in _CLOUD_OPERATION_SCOPES[scope]:
        props={'direction':{'type':'string','enum':list(_CLOUD_DIRECTION)},
               'distance':{'type':'integer','minimum':1,'maximum':200}} if name=='move_own_cursor' else {}
        tools.append({'type':'function','function':{'name':name,'description':_CLOUD_TOOL_DESCRIPTIONS[name],
            'parameters':{'type':'object','properties':props,'required':list(props),'additionalProperties':False}}})
    return tools

def _cloud_decode_call(choice,allowed,native):
    """No regex, arbitrary command text, shell, generated code, or fuzzy parsing."""
    if not isinstance(choice,dict):raise ValueError('invalid choice')
    message=choice.get('message')
    if not isinstance(message,dict):raise ValueError('invalid message')
    calls=message.get('tool_calls')
    if calls:
        if not native or choice.get('finish_reason')!='tool_calls' or not isinstance(calls,list) or len(calls)!=1:
            raise ValueError('invalid calls')
        row=calls[0]
        if not isinstance(row,dict) or row.get('type')!='function' or not isinstance(row.get('id'),str) or not 1<=len(row['id'])<=128:
            raise ValueError('invalid call')
        f=row.get('function')
        if not isinstance(f,dict) or not isinstance(f.get('arguments'),str) or len(f['arguments'])>1024:
            raise ValueError('invalid args')
        name=f.get('name');args=json.loads(f['arguments']);cid=row['id']
    else:
        text=message.get('content')
        if choice.get('finish_reason')!='stop' or not isinstance(text,str) or len(text)>8000:
            raise ValueError('no complete response')
        if native:return 'final',{'text':text},None
        v=json.loads(text)
        if not isinstance(v,dict) or set(v)!={'tool','arguments'}:raise ValueError('invalid envelope')
        name=v['tool'];args=v['arguments'];cid=None
        if name=='final':
            if isinstance(args,dict) and set(args)=={'text'} and isinstance(args['text'],str):return name,args,cid
            raise ValueError('invalid final')
    if not isinstance(name,str) or name not in allowed or not isinstance(args,dict):
        raise ValueError('tool rejected')
    if name=='move_own_cursor':
        if set(args)!={'direction','distance'} or args['direction'] not in _CLOUD_DIRECTION or type(args['distance']) is not int or not 1<=args['distance']<=200:
            raise ValueError('invalid motion')
    elif args:raise ValueError('unexpected arguments')
    return name,args,cid

def _cloud_http_category(exc):
    code=getattr(exc,'code',None)
    if code==404:return _cloud_404_category(exc)
    if code not in (400,503):
        return {401:'KEY_REJECTED',402:'CREDIT_OR_ROUTE_UNAVAILABLE',403:'ACCESS_DENIED',429:'QUOTA'}.get(code,'UNAVAILABLE')
    try:
        data=json.loads(exc.read(8192))
        message=str((data.get('error') or {}).get('message') or '').lower()
    except Exception:message=''
    if any(x in message for x in ('data policy','data collection','privacy','retention','zdr')):return 'HTTP_'+str(code)+'_DATA_POLICY'
    if any(x in message for x in ('image input','image_url','invalid image','unsupported image','image format','image_download_failed')):
        return 'HTTP_'+str(code)+'_IMAGE_ROUTE'
    if code==503:
        if any(x in message for x in ('overload','capacity','temporarily unavailable','rate limit')):return 'HTTP_503_PROVIDER_CAPACITY'
        if any(x in message for x in ('no provider','no endpoint','no available provider')):return 'HTTP_503_NO_ELIGIBLE_ENDPOINT'
        return 'HTTP_503_PROVIDER_UNAVAILABLE'
    return 'HTTP_400_REQUEST_REJECTED'

def _cloud_404_category(exc):
    if getattr(exc,'code',None)!=404:return 'UNAVAILABLE'
    try:
        raw=exc.read(8192)
        data=json.loads(raw)
        message=str((data.get('error') or {}).get('message') or '').lower()
    except Exception:message=''
    if any(x in message for x in ('data policy','data collection','privacy','retention','zdr','training')):
        return 'HTTP_404_DATA_POLICY'
    if any(x in message for x in ('tool use','tool calling','tools','function calling','supported parameters')):
        return 'HTTP_404_TOOL_ROUTE'
    if 'max price' in message or 'price limit' in message:return 'HTTP_404_PRICE_ROUTE'
    return 'HTTP_404_NO_ENDPOINT'

def cloud_operational_command(text,budget,execute,*,opener=None):
    """Bounded public closed loop, one effectful operation max.
    execute is a local trusted bridge callback, never provider-controlled code.
    """
    from adaptive_resource_controller import BudgetExhausted
    base={'logs':[],'semantic_learning_blocked':True,'moac_diagnostic':True,
          'dispatched':False,'goal_verified':False,'operational_route':'CLOUD_TOOL_LOOP'}
    receipts=[];costs=[];local_verified=False;attempted=False;used=set();visual_observed=False
    phase='VALIDATION';protocol='NOT_SELECTED';model=None;collection=False
    def done(status,detail,conclusion=None):
        dispatched=True if any(r['dispatched'] is True for r in receipts) else None if any(r['dispatched'] is None for r in receipts) else False
        lines=[r['tool']+' → '+r['status']+(' · '+r['code'] if r.get('code') else '') for r in receipts]
        reply=detail+('\nRecibos locais: '+'; '.join(lines) if lines else '')
        if model and _cloud_model_id(model):reply+='\nRota: '+model+' · '+protocol+' · '+phase+' · respostas de custo zero: '+str(len(costs))
        if conclusion:reply+='\nConclusão do modelo (não é evidência): '+conclusion
        return {**base,'status':'EFFECT_VERIFIED' if local_verified else status,'reply':reply,'cloud_tool_receipts':receipts,
                'cloud_cost_receipts':costs,'cloud_phase':phase,'cloud_protocol':protocol,'cloud_model':model,
                'cloud_collection_allowed':collection,'dispatched':dispatched,'goal_verified':local_verified}
    head,sep,goal=text.strip().partition('::')
    words=head.split()
    if not sep or len(words)!=4 or words[0].casefold()!='/modelo' or words[1].casefold() not in ('operar-publico','operar-publico-coleta'):
        return done('CLOUD_SCOPE_REQUIRED','Use /modelo operar-publico <id> <iniciar|paint|notepad|calculator|cursor|monitor1|monitor2|teste-visao> :: <objetivo público>. A escolha do escopo autoriza somente essa capacidade; monitor envia uma captura pública à nuvem.')
    _,mode,model,scope=words;goal=goal.strip()
    collection=mode.casefold()=='operar-publico-coleta'
    if scope not in _CLOUD_OPERATION_SCOPES or not _cloud_public_text(goal,4000) or not goal:
        return done('CLOUD_SCOPE_REQUIRED','Escopo ou objetivo público inválido.')
    if not _CLOUD_BATCH_LOCK.acquire(False):return done('CLOUD_BUSY','Especialistas de nuvem ocupados.')
    try:
        profiles=_cloud_profiles()
        profile=profiles.get(model)
        if not profile or profile['paid']:return done('CLOUD_MODEL_REJECTED','Esta rota operacional aceita apenas perfil gratuito cadastrado.')
        secrets=_cloud_known_secrets(profiles)
        if any(k in goal or k in profile['instructions'] for k in secrets):
            return done('CLOUD_INPUT_REJECTED','Possível credencial no objetivo ou instruções.')
        if model in FREE_REMOTE_MODELS:_,key=_free_remote_key(model)
        else:_,_,key=_api_key_material(_cloud_slot(model))
        if not key:return done('CLOUD_KEY_MISSING','Configure a chave local do modelo.')
        transport=opener if opener is not None else local_http_opener()
        from urllib.parse import quote
        phase='CATALOG'
        data=_free_remote_json(transport,Request(_FREE_REMOTE_BASE+'/model/'+quote(model,safe='/:'),
            method='GET'),budget,6).get('data')
        if not isinstance(data,dict) or data.get('id')!=model:
            return done('CLOUD_MODEL_REJECTED','Identidade do modelo não confirmada.')
        pricing=data.get('pricing')
        if not isinstance(pricing,dict) or not {'prompt','completion'}<=pricing.keys() or not all(_free_zero(v) for v in pricing.values()):
            return done('CLOUD_PRICE_UNCONFIRMED','Preço zero não confirmado; nenhuma inferência enviada.')
        if (scope.startswith('monitor') or scope=='teste-visao') and 'image' not in ((data.get('architecture') or {}).get('input_modalities') or []):
            return done('CLOUD_MODALITY_REJECTED','Modelo não anuncia entrada de imagem.')
        if scope in ('monitor1','monitor2','teste-visao'):
            synthetic=scope=='teste-visao'
            sensor='observe_visual_fixture' if synthetic else 'observe_monitor'
            # A user-selected public monitor is an explicit, read-only sensor
            # operation, not an action plan. Capture once, then use the documented
            # text+image Chat Completions envelope in one inference.
            protocol='DIRECT_MULTIMODAL'
            phase='LOCAL_CAPTURE'
            budget.check_active()
            try:observed=execute(scope,sensor,{},budget)
            except Exception:observed={}
            if not isinstance(observed,dict):observed={}
            if observed.get('status')!='OBSERVED':
                code=observed.get('code')
                if not isinstance(code,str) or not code.isascii() or not code.replace('_','').isalnum() or len(code)>64:code='CAPTURE_UNCONFIRMED'
                receipts.append({'tool':sensor,'status':'UNAVAILABLE','code':code,'dispatched':False,'effect_verified':False})
                return done('CLOUD_CAPTURE_FAILED','A captura local não foi confirmada; nenhuma imagem enviada.')
            try:image=_cloud_image(observed.get('image'))
            except Exception:image=None
            if not image:return done('CLOUD_CAPTURE_INVALID','O sensor não produziu uma imagem válida; nenhuma imagem enviada.')
            meta=observed.get('frame_metadata')
            receipt={'tool':sensor,'status':'OBSERVED' if not synthetic else 'SYNTHETIC','code':'SYNTHETIC_FRAME_CREATED' if synthetic else 'MONITOR_FRAME_CAPTURED','dispatched':False,'effect_verified':False}
            if isinstance(meta,dict):
                safe={k:meta[k] for k in ('source_width','source_height','sent_width','sent_height','jpeg_bytes','luma_range')
                      if type(meta.get(k)) is int and 0<=meta[k]<=10000000}
                if safe:receipt['frame_metadata']=safe
            receipts.append(receipt)
            phase='IMAGE_INFERENCE'
            expected=observed.get('expected') if synthetic else None
            if synthetic and (not isinstance(expected,dict) or set(expected)!={'left','right'} or expected['left'] not in ('red','green','blue','yellow') or expected['right'] not in ('red','green','blue','yellow') or expected['left']==expected['right']):
                return done('CLOUD_CAPTURE_INVALID','Gabarito do quadro sintético inválido.')
            row=_cloud_job({**profile,'role':'vision',**({'instructions':''} if synthetic else {})},
                           'Teste público de percepção visual.' if synthetic else goal,
                           'Identifique as duas cores dominantes à esquerda e à direita da imagem. Responda apenas JSON com as chaves left e right e valores em inglês entre red, green, blue, yellow.' if synthetic else 'Interprete o quadro atual do monitor; descreva elementos e funções observáveis. Não invente detalhes.',
                           image,key,budget,transport,secrets,collection,catalog_confirmed=True)
            if row.get('cost_usd_reported')==0:costs.append(0)
            image=None
            status=row.get('status','UNAVAILABLE')
            dimensions=receipt.get('frame_metadata',{})
            detail='Quadro sintético criado; não acessei o monitor.' if synthetic else 'Captura local confirmada.'
            if dimensions.get('sent_width') and dimensions.get('sent_height'):
                detail+=' Quadro preparado para envio: '+str(dimensions['sent_width'])+' × '+str(dimensions['sent_height'])+' px, '+str(dimensions.get('jpeg_bytes',0))+' bytes JPEG.'
            if status in ('RESPONSE','PARTIAL') and row.get('text'):
                if synthetic:
                    try:answer=json.loads(row['text']);match=status=='RESPONSE' and answer==expected
                    except Exception:match=False
                    return {**done('CLOUD_VISUAL_FIXTURE_VERIFIED' if match else 'CLOUD_VISUAL_FIXTURE_UNCONFIRMED',
                                  detail+' Gabarito local: '+json.dumps(expected)+'. '+('Acertou ambas as cores.' if match else 'Não confirmou ambas as cores no formato pedido.'),row['text']),
                            'synthetic_fixture_match':match}
                return done('OBSERVED' if status=='RESPONSE' else 'CLOUD_VISUAL_PARTIAL',
                            detail+' Resposta multimodal recebida; conteúdo ainda não verificado independentemente.',row['text'])
            http=row.get('http_status')
            return done('CLOUD_VISUAL_REMOTE_UNCONFIRMED',detail+' A resposta visual remota não chegou ('+status+
                        (', HTTP '+str(http) if type(http) is int else '')+'). Isso não comprova falha do sensor. Não repeti a captura nem o envio.')
        # This public trial uses the known working chat transport without the
        # native tool-routing requirement; strict JSON is decoded locally.
        native='tools' in (data.get('supported_parameters') or []) and not (collection and model in FREE_REMOTE_MODELS)
        protocol='NATIVE_TOOLS' if native else 'STRICT_JSON'
        tools=_cloud_tool_specs(scope)
        all_tools=tools
        allowed=set(_CLOUD_OPERATION_SCOPES[scope])
        system=('Voce e o controlador remoto de uma BrainNet executando no Windows. A ponte BrainNet recebe sua chamada de ferramenta, valida, executa no computador local e devolve o recibo do sensor/atuador. Isso e acesso operacional real delimitado, nao uma conversa de ajuda. '
                'Escolha a ferramenta efetiva, nao explique ao usuario como agir. Escopo autorizado: '+scope+
                '. O resultado do atuador/sensor e a unica evidencia de efeito. Nunca invente sucesso. '
                'Use no maximo uma acao e uma observacao. Depois do recibo, conclua em portugues.')
        example_tool='open_start_menu' if scope=='iniciar' else tools[0]['function']['name']
        example_args={'direction':'right','distance':50} if scope=='cursor' else {}
        if not native:system+=(' Responda APENAS JSON valido sem markdown, com exatamente {"tool":"nome","arguments":{}}. '
            'Ferramentas: '+json.dumps(tools,ensure_ascii=False)+
            '. Antes da primeira conclusao, escolha uma ferramenta permitida se for necessaria para cumprir o objetivo. Exemplo de chamada: '+json.dumps({'tool':example_tool,'arguments':example_args})+'. Para concluir: {"tool":"final","arguments":{"text":"conclusao baseada em recibo"}}.')
        if profile['instructions']:system+='\nInstrucoes individuais do operador:\n'+profile['instructions']
        if not native and scope=='cursor':system+=' Para move_own_cursor, arguments deve conter direction (left/right/up/down/any) e distance inteiro de 1 a 200; argumentos vazios sao invalidos.'
        messages=[{'role':'system','content':system},{'role':'user','content':goal}]
        for turn in range(3):
            phase='INFERENCE_AFTER_RECEIPT' if receipts else 'INFERENCE_BEFORE_TOOL'
            budget.check_active()
            op=budget.begin_inference(estimated_tokens=512);usage={};confirmed=False
            budget.record_inference('openrouter_tool_loop',model,'INFERENCE_RUNNING')
            try:
                payload={'model':model,'messages':messages,'max_tokens':512,'stream':False,'usage':{'include':True},
                         'provider':{'allow_fallbacks':False,'data_collection':'allow' if collection else 'deny',
                                     'max_price':{'prompt':0,'completion':0,'request':0,'image':0}}}
                if model in FREE_REMOTE_MODELS:payload['provider']['only']=['nvidia']
                if native:payload.update(tools=all_tools,tool_choice='auto' if tools else 'none',parallel_tool_calls=False)
                req=Request(_FREE_REMOTE_BASE+'/chat/completions',data=json.dumps(payload).encode(),
                            headers={'Content-Type':'application/json','Authorization':'Bearer '+key},method='POST')
                data=_free_remote_json(transport,req,budget,38)
                usage=data.get('usage') if isinstance(data.get('usage'),dict) else {}
                if not _free_zero(usage.get('cost')) or usage.get('is_byok') is True:
                    return done('CLOUD_COST_UNCONFIRMED','Custo zero não confirmado; nenhuma nova ação autorizada.')
                costs.append(0)
                if not _cloud_model_matches(model,data.get('model')):
                    return done('CLOUD_MODEL_UNCONFIRMED','Modelo retornado diferente do autorizado.')
                if type(usage.get('completion_tokens')) is not int or not 0<=usage['completion_tokens']<=512:
                    return done('CLOUD_TOKEN_UNCONFIRMED','Limite de saída não confirmado.')
                choice=data['choices'][0]
                raw=choice.get('message') or {}
                if any(k in json.dumps(raw,ensure_ascii=False) for k in secrets):
                    return done('CLOUD_SECRET_REJECTED','Resposta descartada por possível credencial.')
                name,args,cid=_cloud_decode_call(choice,allowed,native)
                confirmed=True
            except (ValueError,TypeError,KeyError,IndexError):
                return done('CLOUD_TOOL_CONTRACT_INVALID','Modelo não devolveu uma chamada de ferramenta válida. Nenhuma nova ação executada.')
            finally:
                budget.finish_inference(op,reported_tokens=usage.get('completion_tokens'),
                                        reported_input_tokens=usage.get('prompt_tokens'),confirmed=confirmed)
                budget.record_inference('openrouter_tool_loop',model,'INFERENCE_FINISHED' if confirmed else 'INFERENCE_FAILED')
            if name=='final':
                if local_verified:return done('EFFECT_VERIFIED','Efeito da ferramenta confirmado de forma independente.',args['text'])
                if visual_observed:return done('OBSERVED','Imagem observada localmente e enviada ao modelo; interpretação não verificada.',args['text'])
                return done('CLOUD_GOAL_UNVERIFIED','O modelo concluiu sem efeito local verificado.',args['text'])
            if turn>=2 or name in used or (attempted and name not in ('inspect_start_menu','observe_monitor')):
                return done('CLOUD_STEP_LIMIT','Limite de ferramentas atingido. Não repeti nenhuma ação.')
            used.add(name)
            if name in ('open_start_menu','open_application','move_own_cursor'):attempted=True
            budget.check_active()
            try:result=execute(scope,name,args,budget)
            except Exception:result={'status':'GOAL_UNVERIFIED','dispatched':None}
            if not isinstance(result,dict):result={'status':'GOAL_UNVERIFIED','dispatched':None}
            # Only fixed codes, booleans and explicitly authorized image may cross.
            status=result.get('status')
            if not isinstance(status,str) or not status.isascii() or not status.replace('_','').isalnum() or len(status)>64:status='GOAL_UNVERIFIED'
            code=result.get('code')
            if not isinstance(code,str) or not code.isascii() or not code.replace('_','').isalnum() or len(code)>64:code=None
            receipt={'tool':name,'status':status,'code':code,'dispatched':result.get('dispatched') if type(result.get('dispatched')) is bool else None,
                     'effect_verified':result.get('goal_verified') is True and status=='EFFECT_VERIFIED'}
            if type(result.get('start_open')) is bool and name=='inspect_start_menu':receipt['start_open']=result['start_open']
            receipts.append(receipt)
            local_verified=local_verified or receipt['effect_verified']
            image=None
            if name=='observe_monitor' and status=='OBSERVED':
                image=_cloud_image(result.get('image'))
                visual_observed=bool(image)
            if native:
                messages.append({'role':'assistant','content':None,'tool_calls':[{'id':cid,'type':'function','function':{'name':name,'arguments':json.dumps(args)}}]})
                messages.append({'role':'tool','tool_call_id':cid,'content':json.dumps(receipt)})
            else:
                messages.append({'role':'assistant','content':json.dumps({'tool':name,'arguments':args})})
                messages.append({'role':'user','content':'Recibo independente da BrainNet: '+json.dumps(receipt)})
            if image:
                messages.append({'role':'user','content':[{'type':'text','text':'Quadro público observado agora. Descreva-o e conclua.'},
                    {'type':'image_url','image_url':{'url':image}}]})
            # After any effectful attempt or visual observation, give the model
            # the receipt once, but never permit another effectful call.
            if attempted or image:
                allowed=set()
                tools=[]
                if native:
                    # No tools on the final inference; the local receipt remains.
                    native='final-native'
        return done('EFFECT_VERIFIED' if local_verified else 'CLOUD_GOAL_UNVERIFIED','Encerrado pelo limite de inferências.')
    except BudgetExhausted:
        return done('EFFECT_VERIFIED' if local_verified else 'CLOUD_TIMEOUT','Prazo encerrado; recibos existentes preservados. Não repeti ação.')
    except HTTPError as exc:
        category=_cloud_404_category(exc) if exc.code==404 else 'CLOUD_UNAVAILABLE'
        detail='Retorno remoto interrompido (HTTP '+str(exc.code)+', '+category+'); nenhuma nova tentativa.'
        if exc.code==404 and not collection and model in FREE_REMOTE_MODELS and phase.startswith('INFERENCE'):
            detail+=' O endpoint NVIDIA gratuito informa coleta de dados. Se aceitar somente dados públicos sujeitos a coleta, use /modelo operar-publico-coleta com o mesmo escopo; a privacidade não será relaxada automaticamente.'
        return done('EFFECT_VERIFIED' if local_verified else category,detail)
    except Exception:
        return done('EFFECT_VERIFIED' if local_verified else 'CLOUD_UNAVAILABLE','Retorno remoto não confirmado; nenhuma nova tentativa.')
    finally:_CLOUD_BATCH_LOCK.release()


# Decisions API is not chat completions. Only the explicit public turn
# reaches this adapter; no screenshots, chat context, files, or tools.
_DECIDER_CATALOG_OK_UNTIL=0.0

# Key-scoped volatile backoff. Never keep or print the API key.
_DECIDER_THROTTLE={}
_DECIDER_THROTTLE_LOCK=threading.Lock()

def _decider_key_fingerprint(key):
    import hashlib
    return hashlib.sha256(key.encode('utf-8')).hexdigest()

def decider_retry_info(headers,*,now=None):
    """Sanitize the documented rate-limit headers, not provider error text."""
    from datetime import datetime,timezone
    from email.utils import parsedate_to_datetime
    now=time.time() if now is None else now
    headers=headers or {}
    def integer(name):
        try:
            value=int(headers.get(name,''))
            return value if 0<=value<=10**7 else None
        except (TypeError,ValueError):return None
    retry=None;reset=None
    raw=headers.get('Retry-After')
    try:retry=float(raw)
    except (TypeError,ValueError):
        try:retry=parsedate_to_datetime(raw).timestamp()-now
        except Exception:pass
    try:
        reset=float(headers.get('X-RateLimit-Reset',''))
        if reset>10**11:reset/=1000
        if not math.isfinite(reset) or not now<reset<=now+172800:reset=None
    except (TypeError,ValueError):reset=None
    if retry is not None and (not math.isfinite(retry) or retry<0 or retry>172800):retry=None
    delays=[v for v in (retry,reset-now if reset is not None else None) if v is not None]
    out={'retry_after_seconds':max(1,math.ceil(max(delays))) if delays else 60,
         'retry_source':'PROVIDER_HEADER' if delays else 'LOCAL_BACKOFF',
         'rate_limit_remaining':integer('X-RateLimit-Remaining'),'rate_limit_limit':integer('X-RateLimit-Limit')}
    if reset is not None:out['reset_utc']=datetime.fromtimestamp(reset,timezone.utc).isoformat()
    return out

def decider_quota_status(budget,*,opener=None):
    """Read only daily free request counters. No inference or user prompt."""
    from adaptive_resource_controller import BudgetExhausted
    _,_,key=_api_key_material('openrouter_decider')
    if not key:_,_,key=_api_key_material('openrouter')
    if not key:return {'status':'UNAVAILABLE','code':'DECIDER_KEY_MISSING'}
    try:
        request=Request(_FREE_REMOTE_BASE+'/key',headers={'Authorization':'Bearer '+key},method='GET')
        result=_free_remote_json(local_http_opener() if opener is None else opener,request,budget,6)
        row=result.get('data',{}).get('free_model_daily_requests')
        if not isinstance(row,dict) or any(type(row.get(k)) is not int or not 0<=row[k]<=10**7 for k in ('used','limit','remaining')):
            return {'status':'UNAVAILABLE','code':'QUOTA_COUNTER_UNCONFIRMED'}
        data={k:row[k] for k in ('used','limit','remaining')}
        with _DECIDER_THROTTLE_LOCK:
            fingerprint=_decider_key_fingerprint(key)
            current=time.time()
            until=_DECIDER_THROTTLE.get(fingerprint,0)
            if opener is None and until>current and data['remaining']==0:
                # A real 429 plus exhausted daily counter; preserve the free
                # allowance until the next UTC day, not a blind polling loop.
                until=max(until,(int(current//86400)+1)*86400)
                _DECIDER_THROTTLE[fingerprint]=until
            retry=max(0,math.ceil(until-current))
        return {'status':'OBSERVED','code':'DECIDER_QUOTA_OBSERVED','free_requests':data,'local_backoff_seconds':retry}
    except BudgetExhausted:raise
    except HTTPError as exc:return {'status':'UNAVAILABLE','code':_cloud_http_category(exc),'http_status':exc.code}
    except Exception:return {'status':'UNAVAILABLE','code':'QUOTA_COUNTER_UNCONFIRMED'}


def decider_public_request(text,budget,questions,*,opener=None):
    global _DECIDER_CATALOG_OK_UNTIL
    from adaptive_resource_controller import BudgetExhausted
    from decimal import Decimal
    started=time.monotonic()
    result={'status':'UNAVAILABLE','model':DECIDER_MODEL,'code':'DECIDER_UNAVAILABLE'}
    if not _cloud_public_text(text,1800) or not text.strip():
        return {**result,'code':'DECIDER_INPUT_REJECTED'}
    _,_,key=_api_key_material('openrouter_decider')
    if not key:_,_,key=_api_key_material('openrouter')
    if not key:return {**result,'code':'DECIDER_KEY_MISSING'}
    secrets=[key]
    for slot in API_KEY_PROVIDERS:
        _,_,value=_api_key_material(slot)
        if value:secrets.append(value)
    try:
        secrets.extend(_cloud_known_secrets(_cloud_profiles()))
    except Exception:
        return {**result,'code':'DECIDER_VAULT_UNCONFIRMED'}
    if any(value in text for value in secrets):return {**result,'code':'DECIDER_INPUT_REJECTED'}
    fingerprint=_decider_key_fingerprint(key)
    if opener is None:
        with _DECIDER_THROTTLE_LOCK:
            until=_DECIDER_THROTTLE.get(fingerprint,0)
        if until>time.time():return {**result,'code':'QUOTA_COOLDOWN','retry_after_seconds':math.ceil(until-time.time()),'retry_source':'LOCAL_BACKOFF'}
    transport=local_http_opener() if opener is None else opener
    operation=None;usage={};confirmed=False
    try:
        # Official modality-filtered model catalog. Check exact ID and
        # every advertised charge; no alias or alternate paid model.
        if opener is not None or time.monotonic()>=_DECIDER_CATALOG_OK_UNTIL:
            rows=_free_remote_json(transport,Request(_FREE_REMOTE_BASE+'/models?output_modalities=decisions',method='GET'),budget,6).get('data')
            if not isinstance(rows,list):return {**result,'code':'DECIDER_CATALOG_UNCONFIRMED'}
            matches=[r for r in rows if isinstance(r,dict) and r.get('id')==DECIDER_MODEL]
            if len(matches)!=1:return {**result,'code':'DECIDER_MODEL_UNCONFIRMED'}
            pricing=matches[0].get('pricing')
            if not isinstance(pricing,dict) or not {'prompt','completion'}<=pricing.keys() or not all(_free_zero(v) for v in pricing.values()):
                return {**result,'code':'DECIDER_PRICE_UNCONFIRMED'}
            if opener is None:_DECIDER_CATALOG_OK_UNTIL=time.monotonic()+60.0
        operation=budget.begin_inference(estimated_tokens=512)
        budget.record_inference('openrouter_decisions',DECIDER_MODEL,'INFERENCE_RUNNING')
        payload={'model':DECIDER_MODEL,'state':text,'questions':questions,
                 'provider':{'only':['perplexity'],'allow_fallbacks':False,'data_collection':'deny',
                             'max_price':{'prompt':0,'completion':0,'request':0,'image':0}}}
        req=Request(_FREE_REMOTE_BASE+'/decisions',data=json.dumps(payload,ensure_ascii=False).encode('utf-8'),
                    headers={'Authorization':'Bearer '+key,'Content-Type':'application/json'},method='POST')
        data=_free_remote_json(transport,req,budget,35)
        usage=data.get('usage') if isinstance(data.get('usage'),dict) else {}
        if usage.get('is_byok') is True or not _free_zero(usage.get('cost')):
            return {**result,'code':'DECIDER_COST_UNCONFIRMED'}
        allowed={DECIDER_MODEL,DECIDER_MODEL.removesuffix(':free'),'perplexity/pplx-decider-v1.3-20261112',
                 'perplexity/pplx-decider-v1.3-20261112:free'}
        if data.get('model') not in allowed or str(data.get('provider','')).casefold()!='perplexity':
            return {**result,'code':'DECIDER_MODEL_UNCONFIRMED'}
        if not isinstance(data.get('answers'),dict) or data.get('truncated') is True:return {**result,'code':'DECIDER_RESPONSE_UNCONFIRMED'}
        if any(value in json.dumps(data['answers'],ensure_ascii=False) for value in secrets):
            return {**result,'code':'DECIDER_RESPONSE_UNCONFIRMED'}
        if any(type(usage.get(k)) is not int or not 0<=usage[k]<=32768 for k in ('input_tokens','output_tokens')):
            return {**result,'code':'DECIDER_TOKEN_RECEIPT_UNCONFIRMED'}
        confirmed=True
        return {'status':'RESPONSE','code':'DECIDER_RESPONSE','model':DECIDER_MODEL,
                'reported_model':data['model'],'answers':data['answers'],'cost_usd_reported':0,
                'input_tokens':usage.get('input_tokens'),'output_tokens':usage.get('output_tokens'),
                'elapsed_ms':round((time.monotonic()-started)*1000)}
    except BudgetExhausted:raise
    except HTTPError as exc:
        info=decider_retry_info(getattr(exc,'headers',None)) if exc.code==429 else {}
        if info and opener is None:
            with _DECIDER_THROTTLE_LOCK:
                _DECIDER_THROTTLE[fingerprint]=time.time()+info['retry_after_seconds']
                if len(_DECIDER_THROTTLE)>32:
                    for k in sorted(_DECIDER_THROTTLE,key=_DECIDER_THROTTLE.get)[:-32]:_DECIDER_THROTTLE.pop(k,None)
        return {**result,'code':_cloud_http_category(exc),'http_status':exc.code,**info}
    except Exception:return result
    finally:
        if operation is not None:
            budget.finish_inference(operation,reported_tokens=usage.get('output_tokens') if type(usage.get('output_tokens')) is int and 0<=usage['output_tokens']<=32768 else None,
                reported_input_tokens=usage.get('input_tokens') if type(usage.get('input_tokens')) is int and 0<=usage['input_tokens']<=32768 else None,confirmed=confirmed)
            budget.record_inference('openrouter_decisions',DECIDER_MODEL,'INFERENCE_FINISHED' if confirmed else 'INFERENCE_FAILED')
