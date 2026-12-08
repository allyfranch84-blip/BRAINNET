"""Bounded S01 same-model comparison on public cases, hosted CPU only."""
import hashlib
import json
import os
from pathlib import Path
import resource
import sys
import time
from types import SimpleNamespace

from semantic_vehicle_expansion import assemble, prepare_case, run_case

MODEL = "Qwen/Qwen2.5-0.5B-Instruct"
REVISION = "eaa56b503cc0a8a4d15de1dd8bd2a7e95a716be2"
WEIGHT_SHA = "fdf756fa7fcbe7404d5c60e26bff1a0c8b8aa1f72ced49e7dd0210fe288fb7fe"
FILES = ("config.json", "generation_config.json", "model.safetensors",
         "tokenizer.json", "tokenizer_config.json", "vocab.json", "merges.txt")
CONTEXT = 8192
CASES = ("hash-01", "combined-01")


def digest(path):
    sha = hashlib.sha256()
    with path.open("rb") as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            sha.update(chunk)
    return sha.hexdigest()


def main():
    if os.environ.get("RUNNER_OS") != "Linux" or len(sys.argv) != 2:
        raise SystemExit("Hosted Linux lab only; output path required")
    import torch
    import transformers
    from huggingface_hub import snapshot_download
    from transformers import AutoModelForCausalLM, AutoTokenizer
    torch.set_num_threads(2)
    torch.set_num_interop_threads(1)
    started = time.perf_counter()
    path = Path(snapshot_download(repo_id=MODEL, revision=REVISION,
        allow_patterns=list(FILES), token=False, max_workers=2))
    hashes = {name: digest(path / name) for name in FILES}
    if hashes["model.safetensors"] != WEIGHT_SHA:
        raise ValueError("MODEL_HASH_MISMATCH")
    download_s = time.perf_counter() - started
    started = time.perf_counter()
    tokenizer = AutoTokenizer.from_pretrained(str(path), local_files_only=True,
                                               trust_remote_code=False)
    tokenizer_s = time.perf_counter() - started
    count = lambda value: len(tokenizer.encode(value, add_special_tokens=False))
    fixture = Path(__file__).resolve().parents[1] / "docs/fixtures/R01_S01_SOURCE_PILOT.json"
    cases = json.loads(fixture.read_text(encoding="utf-8"))["cases"]
    if len(cases) != 12 or len({row["id"] for row in cases}) != 12:
        raise ValueError("INVALID_PILOT_SIZE")
    preflight = []
    for row in cases:
        case = row["case"]
        _, blocks, required = prepare_case(case)
        surface, refs = assemble(case["required_ids"], blocks)
        preflight.append({"id":row["id"], "oracle_output_tokens":count(surface),
                          "required_block_count":len(required), "claim_refs":len(refs)})
    started = time.perf_counter()
    model = AutoModelForCausalLM.from_pretrained(str(path), local_files_only=True,
        trust_remote_code=False, use_safetensors=True, torch_dtype=torch.float32).to("cpu").eval()
    setup_s = time.perf_counter() - started
    eos = model.generation_config.eos_token_id
    eos_ids = {eos} if isinstance(eos, int) else set(eos or [])
    if not eos_ids:
        raise ValueError("EOS_NOT_DEFINED")
    rows = []
    for row in cases:
        if row["id"] not in CASES:
            continue
        calls = []
        def generate(model_name, prompt, cap, structured):
            if model_name != MODEL:
                raise ValueError("MODEL_NOT_SELECTED")
            # Lower output caps bound this short CPU diagnostic; a truncated
            # response is recorded, not accepted as a complete comparison.
            actual_cap = min(cap, 96 if structured else 192)
            tokens = tokenizer.apply_chat_template(
                [{"role":"user","content":prompt}], tokenize=True,
                add_generation_prompt=True, return_dict=True, return_tensors="pt")
            n = int(tokens["input_ids"].shape[-1])
            if n + actual_cap > CONTEXT:
                raise ValueError("ACTUAL_CONTEXT_BUDGET_EXCEEDED")
            t = time.perf_counter()
            with torch.inference_mode():
                result = model.generate(**tokens, do_sample=False,
                    max_new_tokens=actual_cap, pad_token_id=tokenizer.eos_token_id)
            elapsed = time.perf_counter() - t
            generated = result[0, n:].tolist()
            ended = bool(generated and generated[-1] in eos_ids)
            reason = "stop" if ended else "length" if len(generated) == actual_cap else "unknown"
            response = tokenizer.decode(generated, skip_special_tokens=True)
            calls.append({"arm":"planner" if structured else "direct", "input_tokens":n,
                          "output_tokens_including_eos":len(generated), "cap":actual_cap,
                          "finish_reason":reason, "seconds":elapsed, "text":response})
            return SimpleNamespace(text=response, input_tokens=n, output_tokens=len(generated),
                                   finish_reason=reason)
        try:
            result = run_case(row["case"], generate=generate, count_tokens=count,
                planner_model=MODEL, baseline_model=MODEL, context_tokens=CONTEXT,
                diagnostic_baseline_on_selection_failure=True)
        except ValueError as exc:
            # Preserve failed planner outputs; do not repair JSON, retry or
            # substitute an oracle. Report the paired run as incomplete.
            rows.append({"id":row["id"],"status":"INCOMPLETE","error":str(exc),"calls":calls})
        else:
            rows.append({"id":row["id"],"status":result["status"],"result":result,"calls":calls})
    if len(rows) != len(CASES):
        raise ValueError("MISSING_SELECTED_CASE")
    report = {"schema":"brainnet.r01.s01_hosted_short.v2","commit":os.environ.get("GITHUB_SHA"),
              "model":MODEL,"revision":REVISION,"artifact_hashes":hashes,
              "fixture_sha256":digest(fixture),"device":"cpu","threads":2,"dtype":"float32",
              "torch":torch.__version__,"transformers":transformers.__version__,
              "download_and_hash_seconds":download_s,"tokenizer_setup_seconds":tokenizer_s,
              "model_setup_seconds":setup_s,"peak_process_rss_bytes":resource.getrusage(resource.RUSAGE_SELF).ru_maxrss*1024,
              "oracle_preflight":preflight,"cases":rows,
              "same_model_comparison":True,"baseline_on_selection_failure":True,"json_grammar_enforced":False,
              "independent_test":False,"facts_verified":False,"quality_verified":False,
              "speedup_verified":False,"automatic_promotion":False,"action_authorized":False}
    Path(sys.argv[1]).write_text(json.dumps(report,ensure_ascii=False,indent=2,allow_nan=False),encoding="utf-8")
    print(json.dumps(report,ensure_ascii=False,allow_nan=False))


if __name__ == "__main__":
    main()
