"""One bounded CPU retrieval pilot for the public R01 fixture. Not production."""
import hashlib
import json
import os
from pathlib import Path
import resource
import sys
import time

from semantic_vehicle_expansion import prepare_case
from semantic_vehicle_retrieval import LocalMeanEncoder, compare

MODEL = "intfloat/multilingual-e5-small"
REVISION = "614241f622f53c4eeff9890bdc4f31cfecc418b3"
WEIGHT_SHA256 = "1a55775f53449dac10a2bcbc312469fac40b96d53198c407081a831f81c98477"
FILES = ("config.json", "model.safetensors", "tokenizer.json",
         "tokenizer_config.json", "special_tokens_map.json", "sentencepiece.bpe.model")


def sha256(path):
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def main():
    if len(sys.argv) != 2 or os.environ.get("RUNNER_OS") != "Linux":
        raise SystemExit("Hosted Linux lab only: provide output JSON path")
    import torch
    import transformers
    import numpy as np
    from huggingface_hub import snapshot_download
    torch.set_num_threads(2)
    torch.set_num_interop_threads(1)
    start = time.perf_counter()
    model_dir = Path(snapshot_download(repo_id=MODEL, revision=REVISION,
        allow_patterns=list(FILES), token=False, max_workers=2))
    hashes = {name: sha256(model_dir / name) for name in FILES}
    if hashes["model.safetensors"] != WEIGHT_SHA256:
        raise ValueError("MODEL_HASH_MISMATCH")
    download_hash_s = time.perf_counter() - start
    root = Path(__file__).resolve().parents[1]
    fixture = root / "docs/fixtures/R01_S01_SOURCE_PILOT.json"
    cases = json.loads(fixture.read_text(encoding="utf-8"))["cases"]
    if len(cases) != 12:
        raise ValueError("INVALID_PILOT_SIZE")
    start = time.perf_counter()
    encoder = LocalMeanEncoder(model_dir, convention="e5")
    setup_s = time.perf_counter() - start
    rows = []
    for entry in cases:
        case = entry["case"]
        q, blocks, _ = prepare_case(case)
        descriptions = [b[0] for b in blocks.values()]
        start = time.perf_counter()
        vectors = encoder(q, descriptions)
        elapsed = time.perf_counter() - start
        if vectors.shape != (len(descriptions)+1,384) or not np.isfinite(vectors).all():
            raise ValueError("UNEXPECTED_ENCODER_OUTPUT")
        if np.any(np.linalg.norm(vectors, axis=1) <= 1e-12):
            raise ValueError("ZERO_ENCODER_OUTPUT")
        def cached(question, docs):
            if question != q or docs != descriptions:
                raise ValueError("CACHED_INPUT_MISMATCH")
            return vectors
        arms = []
        for k in (1,2,3):
            r = compare(case, top_k=k, encode=cached,
                        encoder_id=MODEL+"@"+REVISION, classical_controls=True)
            if r["status"] != "COMPARISON_AVAILABLE":
                raise ValueError("ENCODER_COMPARISON_FAILED")
            methods = {"lexical": r["lexical"], "e5": r["neural"],
                       "bm25": r["classical_controls"]["bm25"],
                       "trigram_cosine": r["classical_controls"]["trigram_cosine"]}
            arms.append({"k":k, "methods":{name:{
                "precision":v["precision"],"recall":v["recall"],
                "selected_ids":v["selected_ids"],"ranked":v["ranked"],
                "structural_verified":v["structural_verified"]}
                for name,v in methods.items()}})
        rows.append({"id":entry["id"], "extraction_seconds":elapsed, "arms":arms})
    summary = {}
    for name in ("lexical","bm25","trigram_cosine","e5"):
        summary[name] = []
        for i,k in enumerate((1,2,3)):
            values = [r["arms"][i]["methods"][name] for r in rows]
            summary[name].append({"k":k,"macro_precision":sum(v["precision"] for v in values)/len(values),
                "macro_recall":sum(v["recall"] for v in values)/len(values),
                "complete":sum(v["recall"] == 1 for v in values)})
    report = {"schema":"brainnet.r01.hosted_s02_pilot.v1","commit":os.environ.get("GITHUB_SHA"),
        "model":MODEL,"revision":REVISION,"artifact_hashes":hashes,
        "fixture_sha256":sha256(fixture),"device":"cpu","threads":2,
        "torch":torch.__version__,"transformers":transformers.__version__,"numpy":np.__version__,
        "embedding_dim":384,"download_and_hash_seconds":download_hash_s,
        "setup_seconds":setup_s,"extraction_seconds":sum(r["extraction_seconds"] for r in rows),
        "process_peak_rss_bytes":resource.getrusage(resource.RUSAGE_SELF).ru_maxrss * 1024,
        "cases":rows,"summary":summary,"independent_test":False,
        "facts_verified":False,"quality_verified":False,"automatic_promotion":False,
        "action_authorized":False}
    output = Path(sys.argv[1])
    output.write_text(json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False), encoding="utf-8")
    print(json.dumps({k:v for k,v in report.items() if k != "cases"},ensure_ascii=False,allow_nan=False))


if __name__ == "__main__":
    main()
