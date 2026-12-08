"""S02: offline encoder comparison over the existing S01 block contract.

Read-only laboratory; no persistent index, model download, Ollama, or authority.
Encoder ranking is a candidate selection diagnostic, not semantic verification.
"""
import argparse
import json
import time
from pathlib import Path

from memory_recall import _words
from semantic_vehicle_expansion import prepare_case, assemble


def lexical_scores(question, descriptions):
    terms = _words(question)
    return [len(terms & _words(d)) / max(1, len(terms)) for d in descriptions]


def cosine_scores(vectors, count):
    import numpy as np
    a = np.asarray(vectors, dtype=np.float64)
    if a.ndim != 2 or a.shape[0] != count + 1 or not 1 <= a.shape[1] <= 2048 or not np.isfinite(a).all():
        raise ValueError("INVALID_EMBEDDING_SHAPE")
    norms = np.linalg.norm(a, axis=1)
    if not np.isfinite(norms).all() or (norms <= 1e-12).any():
        raise ValueError("INVALID_EMBEDDING_NORM")
    unit = a / norms[:, None]
    return np.clip(unit[1:] @ unit[0], -1., 1.).tolist()


def compare(case, *, top_k, encode=None, encoder_id=None):
    """encode(question, descriptions)->query vector followed by document vectors.
    top_k is fixed by the caller, never inferred from the evaluation oracle.
    No neural failure is silently converted into a neural success.
    """
    q, blocks, required = prepare_case(case)
    if type(top_k) is not int or not 1 <= top_k <= len(blocks):
        raise ValueError("INVALID_TOP_K")
    ids = list(blocks)
    descriptions = [blocks[i][0] for i in ids]
    def evaluate(scores, method, elapsed):
        ranked = sorted(zip(ids, scores), key=lambda row: (-row[1], row[0]))
        selected = [i for i, _ in ranked[:top_k]]
        hits = len(set(selected) & required)
        text, refs = assemble(selected, blocks)
        return {"method": method, "ranked": [{"id": i, "score": s} for i,s in ranked],
                "selected_ids": selected, "precision": hits / top_k,
                "recall": hits / len(required), "ranking_seconds": elapsed,
                "text": text, "evidence_refs": refs, "structural_verified": True}
    started = time.perf_counter()
    lexical = lexical_scores(q, descriptions)
    baseline = evaluate(lexical, "LEXICAL", time.perf_counter()-started)
    neural = None
    status = "ENCODER_NOT_REQUESTED"
    failure = None
    if encode is not None:
        started = time.perf_counter()
        try:
            scores = cosine_scores(encode(q, descriptions), len(ids))
            elapsed = time.perf_counter()-started
        except Exception as exc:
            status = "ENCODER_UNAVAILABLE"
            failure = type(exc).__name__
        else:
            neural = evaluate(scores, "ENCODER_COSINE", elapsed)
            status = "COMPARISON_AVAILABLE"
    return {"schema": "brainnet.semantic_retrieval_experiment.v1",
            "status": status, "encoder_id": encoder_id, "encoder_failure": failure,
            "top_k": top_k, "candidate_count": len(ids), "lexical": baseline,
            "neural": neural, "facts_verified": False, "quality_verified": False,
            "automatic_promotion": False, "action_authorized": False}


class LocalMeanEncoder:
    """CPU-only mean pooling of trusted local safetensors weights.
    Two explicit preprocessing conventions; compare them separately.
    """
    def __init__(self, path, *, convention):
        if convention not in ("minilm", "e5"):
            raise ValueError("INVALID_ENCODER_CONVENTION")
        path = Path(path).resolve(strict=True)
        if not path.is_dir():
            raise ValueError("LOCAL_MODEL_DIRECTORY_REQUIRED")
        import torch
        from transformers import AutoModel, AutoTokenizer
        self.torch = torch
        self.convention = convention
        self.tokenizer = AutoTokenizer.from_pretrained(
            str(path), local_files_only=True, trust_remote_code=False)
        self.model = AutoModel.from_pretrained(
            str(path), local_files_only=True, trust_remote_code=False,
            use_safetensors=True).to("cpu").eval()

    def __call__(self, question, descriptions):
        if self.convention == "e5":
            values = ["query: " + question] + ["passage: " + d for d in descriptions]
        else:
            values = [question] + descriptions
        tokens = self.tokenizer(values, padding=True, truncation=False, return_tensors="pt")
        limit = min(512, int(getattr(self.model.config, "max_position_embeddings", 512)))
        if tokens["input_ids"].shape[1] > limit:
            raise ValueError("ENCODER_INPUT_TOO_LONG")
        with self.torch.inference_mode():
            hidden = self.model(**tokens).last_hidden_state
            mask = tokens["attention_mask"].unsqueeze(-1).to(hidden.dtype)
            vectors = (hidden * mask).sum(1) / mask.sum(1).clamp(min=1)
        return vectors.cpu().numpy()


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--case", required=True)
    ap.add_argument("--top-k", required=True, type=int)
    ap.add_argument("--encoder-dir")
    ap.add_argument("--convention", choices=("minilm", "e5"), default="e5")
    ap.add_argument("--run-local", action="store_true")
    args = ap.parse_args()
    if not args.run_local:
        ap.error("explicit --run-local required")
    path = Path(args.case)
    if path.stat().st_size > 512_000:
        ap.error("case exceeds size limit")
    case = json.loads(path.read_text(encoding="utf-8"))
    prepare_case(case)
    encoder = None
    setup_s = None
    setup_failure = None
    if args.encoder_dir:
        started = time.perf_counter()
        try:
            encoder = LocalMeanEncoder(args.encoder_dir, convention=args.convention)
        except Exception as exc:
            setup_failure = type(exc).__name__
        setup_s = time.perf_counter()-started
    result = compare(case, top_k=args.top_k, encode=encoder,
                     encoder_id=args.convention if args.encoder_dir else None)
    result["encoder_setup_seconds"] = setup_s
    if setup_failure:
        result.update(status="ENCODER_UNAVAILABLE", encoder_failure=setup_failure)
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
