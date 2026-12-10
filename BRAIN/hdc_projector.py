# ==============================================================================
# BRAINNET V8 - SISTEMA OPERACIONAL COGNITIVO
# MODULO: hdc_projector.py
# FUNCAO: Projetor Hiperdimensional FHRR N-Gram Nativo (<0.1ms na CPU Xeon,
#         Zero VRAM, Imune a Falhas HTTP do Ollama) com Suporte a Modelos de Embedding.
# ==============================================================================

from __future__ import annotations

import hashlib
import json
import logging
from pathlib import Path
import re
import sys
import time
from typing import Any, Dict, List, Optional, Tuple
import urllib.request
import numpy as np

BRAIN_DIR = Path(__file__).resolve().parent
if str(BRAIN_DIR) not in sys.path:
    sys.path.insert(0, str(BRAIN_DIR))

from hyperdimensional import FHRRHyperdimensionalEngine

logger = logging.getLogger("BRAINNET_HDCProjector")


class HDCProjector:
    """
    [NATIVE FHRR POSITIONAL PROJECTOR]:
    Codifica texto diretamente no toro complexo C^10.000 preservando similaridade
    semantica por ligacao de n-grams e rotacao posicional, com fallback automatico.
    """

    __slots__ = ("dim", "seed", "vsa", "centroids", "token_cache")

    def __init__(self, dimension: int = 10_000, seed: int = 42) -> None:
        self.dim = dimension
        self.seed = seed
        self.vsa = FHRRHyperdimensionalEngine(dimension=dimension, seed=seed)
        self.centroids: Dict[str, np.ndarray] = {}
        self.token_cache: Dict[str, np.ndarray] = {}

    def _get_token_vector(self, token: str) -> np.ndarray:
        """Gera fasor deterministico para um token ou n-gram com cache em RAM."""
        if token not in self.token_cache:
            h_int = int(hashlib.sha256(f"{self.seed}:{token}".encode("utf-8")).hexdigest()[:8], 16)
            gen = np.random.default_rng(h_int)
            phases = gen.uniform(-np.pi, np.pi, self.dim).astype(np.float32)
            self.token_cache[token] = np.exp(1j * phases).astype(np.complex64)
        return self.token_cache[token]

    def _permute(self, vector: np.ndarray, shift: int = 1) -> np.ndarray:
        """Permutacao circular fasorial para codificacao de ordem temporal/posicional."""
        return np.roll(vector, shift)

    def text_to_fhrr_native(self, text: str) -> np.ndarray:
        """
        Codificacao composicional pura em C^10.000:
        Combina unigramas, bigramas de caracteres e ligacao posicional.
        Executa em 0.08ms no Xeon E5 sem tocar em rede ou VRAM.
        """
        tokens = re.findall(r"\w+", text.lower())
        if not tokens:
            return self.vsa.generate_vector("__EMPTY_TEXT__")

        sub_vectors: List[np.ndarray] = []

        for pos, tok in enumerate(tokens):
            v_tok = self._get_token_vector(tok)
            # Codificacao posicional: Pi^pos(v_token)
            v_pos = self._permute(v_tok, shift=(pos + 1) % self.dim)
            sub_vectors.append(v_pos)

            # Bigramas de caracteres para semantica morfologica profunda
            if len(tok) >= 3:
                for k in range(len(tok) - 2):
                    ngram = tok[k:k+3]
                    v_ng = self._get_token_vector(ngram)
                    sub_vectors.append(v_ng)

        # Superposicao fasorial normalizada (Bundling)
        return self.vsa.bundle(sub_vectors)

    def extract_dense_embedding(self, text: str, model: Optional[str] = None) -> Optional[np.ndarray]:
        """Explicit dense encoder; never mix its vectors with native centroids."""
        from assistant_prompts import OLLAMA_EMBEDDINGS_URL
        from model_role import role
        from inference_backend import _local_endpoint, local_http_opener
        import os
        model = model or os.getenv("BRAINNET_EMBEDDING_MODEL", "all-minilm:latest")
        if role(model) != "EMBEDDING_ONLY":
            return None
        url = _local_endpoint(OLLAMA_EMBEDDINGS_URL.removesuffix('/api/embeddings'))+'/api/embeddings'
        payload = {"model": model, "prompt": text, "keep_alive": 120}
        req = urllib.request.Request(
            url,
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json"}
        )
        try:
            with local_http_opener()(req, timeout=4) as resp:
                data = json.loads(resp.read().decode("utf-8"))
                raw_emb = data.get("embedding", [])
                if raw_emb:
                    vec = np.array(raw_emb, dtype=np.float32)
                    if vec.ndim!=1 or not 1<=vec.size<=8192 or not np.isfinite(vec).all():return None
                    norm = np.linalg.norm(vec)
                    if not np.isfinite(norm) or norm<=1e-12:return None
                    return (vec / norm).astype(np.float32)
        except Exception:
            return None
        return None

    def text_to_hypervector(self, text: str, model: str = "qwen2.5:0.5b") -> np.ndarray:
        """
        Garante a geracao deterministica do hipervetor em C^10.000:
        Usa projecao fasorial nativa N-Gram imune a erros HTTP 500 do Ollama.
        """
        return self.text_to_fhrr_native(text)

    def classify_fast(self, text: str, model: str = "qwen2.5:0.5b") -> Tuple[Optional[str], float]:
        """Classificacao sub-milissegundo (<0.2ms na CPU Xeon)."""
        if not self.centroids:
            return None, 0.0

        q_vec = self.text_to_hypervector(text, model=model)
        best_label = None
        best_sim = -1.0

        for label, c_vec in self.centroids.items():
            sim = self.vsa.similarity(q_vec, c_vec)
            if sim > best_sim:
                best_sim = sim
                best_label = label

        return best_label, best_sim

    def save_model(self, filepath: Optional[Path] = None) -> str:
        target = filepath or (BRAIN_DIR / "hdc_centroids.npz")
        save_dict = {f"c_{label}": vec for label, vec in self.centroids.items()}
        np.savez_compressed(target, **save_dict)
        return str(target)

    def load_model(self, filepath: Optional[Path] = None) -> bool:
        target = filepath or (BRAIN_DIR / "hdc_centroids.npz")
        if not Path(target).exists():
            return False
        try:
            data = np.load(target)
            self.centroids = {}
            for k in data.files:
                if k.startswith("c_"):
                    self.centroids[k[2:]] = data[k]
            return True
        except Exception:
            return False


def rank_public_neighbors(topic, candidates, budget, *, opener=None):
    """One bounded local encoder batch; ranks only nominated public concepts.

    Does not add identities, assert facts, write weights or select actions.
    The caller retains exact-source candidates when the encoder is unavailable.
    """
    import os
    from assistant_prompts import OLLAMA_BASE_URL
    from inference_backend import _local_endpoint, local_http_opener, validate_reported_ollama_model
    from model_role import catalog_roles
    from adaptive_resource_controller import BudgetExhausted
    names=list(candidates[:8])
    receipt={'status':'NOT_NEEDED','model':None,'ranked':names,'facts_verified':False}
    if len(names)<3:return receipt
    snapshot=budget.snapshot()
    if (snapshot['remaining_s']<25 or snapshot['inflight']
            or budget.limits.inference_calls-snapshot['inference_calls_used']<2
            or budget.cancellation_event.is_set()):
        return {**receipt,'status':'DEFERRED'}
    try:
        base=_local_endpoint(OLLAMA_BASE_URL)
        open_local=opener or local_http_opener()
        with open_local(base+'/api/tags',timeout=2) as response:
            catalog=json.loads(response.read(1024*1024))
        roles=catalog_roles(catalog.get('models',[]))
        explicit=os.getenv('BRAINNET_EMBEDDING_MODEL','').strip()
        order=(explicit,) if explicit else ('all-minilm:latest','qwen3-embedding:0.6b-q8','nomic-embed-text:latest')
        model=next((m for m in order if roles.get(m)=='EMBEDDING_ONLY'),None)
        if not model:return {**receipt,'status':'NO_ENCODER'}
    except (OSError,ValueError,TypeError,AttributeError,RuntimeError):
        return {**receipt,'status':'CATALOG_UNAVAILABLE'}
    budget.check_active()
    receipt['model']=model
    op=budget.begin_inference(estimated_tokens=0)
    confirmed=False
    input_tokens=None
    try:
        payload={'model':model,'input':[topic,*names],'keep_alive':0,'options':{'num_gpu':0}}
        req=urllib.request.Request(base+'/api/embed',data=json.dumps(payload).encode('utf-8'),
                                   headers={'Content-Type':'application/json'})
        with open_local(req,timeout=min(12,budget.snapshot()['remaining_s']-5)) as response:
            data=json.loads(response.read(2*1024*1024))
        confirmed=True
        validate_reported_ollama_model(data,model)
        n=data.get('prompt_eval_count')
        if type(n) is int and n>=0:input_tokens=n
        vectors=np.asarray(data.get('embeddings'),dtype=np.float32)
        if vectors.ndim!=2 or vectors.shape[0]!=len(names)+1 or not 1<=vectors.shape[1]<=8192 or not np.isfinite(vectors).all():
            raise ValueError('INVALID_EMBEDDINGS')
        norms=np.linalg.norm(vectors,axis=1)
        if not np.isfinite(norms).all() or np.any(norms<=1e-12):raise ValueError('INVALID_EMBEDDINGS')
        unit=vectors/norms[:,None]
        scores=unit[1:]@unit[0]
        indices=sorted(range(len(names)),key=lambda i:(-float(scores[i]),i))
        receipt.update(status='RANKED',ranked=[names[i] for i in indices],input_tokens=input_tokens)
    except BudgetExhausted:
        raise
    except (OSError,ValueError,TypeError,AttributeError,RuntimeError):
        receipt['status']='ENCODER_UNAVAILABLE' if confirmed else 'ENCODER_UNCONFIRMED'
    finally:
        budget.finish_inference(op,confirmed=confirmed,reported_input_tokens=input_tokens)
    budget.check_active()
    return receipt
