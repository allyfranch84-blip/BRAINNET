"""S02: offline encoder comparison over the existing S01 block contract.

Read-only laboratory; no persistent index, model download, Ollama, or authority.
Encoder ranking is a candidate selection diagnostic, not semantic verification.
"""
import argparse
import json
import math
import time
from pathlib import Path

from memory_recall import _words, _grams
from semantic_vehicle_expansion import (prepare_case, assemble, assemble_propositions,
                                        evaluate_proposition_coverage)
from moac_vehicle import VERBS


def lexical_scores(question, descriptions):
    terms = _words(question)
    return [len(terms & _words(d)) / max(1, len(terms)) for d in descriptions]



def classical_control_scores(question, descriptions):
    """Opt-in, candidate-local BM25 and character trigram cosine.

    Keep the existing lexical baseline unchanged. These controls do not
    retrieve additional records, learn parameters or establish meaning.
    """
    from collections import Counter
    import math
    import unicodedata

    def tokens(value):
        folded = ''.join(c for c in unicodedata.normalize('NFKD', str(value).casefold())
                         if not unicodedata.combining(c))
        return ''.join(c if c.isalnum() else ' ' for c in folded).split()

    terms = _words(question)
    query_grams = _grams(terms)
    counts = [Counter(tokens(d)) for d in descriptions]
    n = len(counts)
    if not n:
        return {"bm25": [], "trigram_cosine": []}
    lengths = [sum(c.values()) for c in counts]
    avg_length = max(1., sum(lengths) / n)
    idf = {}
    for term in sorted(terms):
        df = sum(term in c for c in counts)
        idf[term] = math.log1p((n - df + .5) / (df + .5))
    bm25, trigrams = [], []
    for d, c, length in zip(descriptions, counts, lengths):
        denom = 1.2 * (.25 + .75 * length / avg_length)
        bm25.append(sum(idf[t] * c[t] * 2.2 / (c[t] + denom)
                        for t in idf if c[t]))
        dg = _grams(_words(d))
        trigrams.append(len(query_grams & dg) /
                        max(1., math.sqrt(len(query_grams) * len(dg))))
    return {"bm25": bm25, "trigram_cosine": trigrams}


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


def _select_ranked(ranked, top_k, floor):
    eligible = [row for row in ranked if row["score"] >= floor]
    selected = [row["id"] for row in eligible[:top_k]]
    if (len(eligible) > top_k and
            abs(eligible[top_k-1]["score"] - eligible[top_k]["score"]) <= 1e-12):
        return [], "ABSTAIN_BOUNDARY_TIE"
    return selected, "CANDIDATES" if selected else "ABSTAIN_BELOW_FLOOR"


def calibrate_classical_pilot(rows, *, top_k=2):
    """Preserve the classical-only comparison contract."""
    return calibrate_retrieval_pilot(rows, top_k=top_k)


def calibrate_retrieval_pilot(rows, *, top_k=2, encode=None, encoder_id=None):
    """Bounded laboratory; fit score floors on validation, never test.

    Source group separation is a caller-supplied property, not proof of
    independence. A floor is not confidence or semantic verification.
    """
    if not isinstance(rows, list) or not 2 <= len(rows) <= 64:
        raise ValueError("INVALID_CALIBRATION_ROWS")
    methods = ("lexical", "bm25", "trigram_cosine")
    if encode is not None:
        if not callable(encode) or not isinstance(encoder_id, str) or not encoder_id.strip():
            raise ValueError("INVALID_CALIBRATION_ENCODER")
        methods += ("neural",)
    elif encoder_id is not None:
        raise ValueError("INVALID_CALIBRATION_ENCODER")
    seen, groups = set(), {}
    splits = {"validation": [], "test": []}
    for row in rows:
        if not isinstance(row, dict) or set(row) != {"id", "split", "source_group", "case"}:
            raise ValueError("INVALID_CALIBRATION_ROW")
        i, split, group = row["id"], row["split"], row["source_group"]
        if (not isinstance(i, str) or not i.strip() or len(i) > 128 or i in seen
                or not isinstance(split, str) or split not in splits
                or not isinstance(group, str) or not group.strip() or len(group) > 128
                or (group in groups and groups[group] != split)):
            raise ValueError("CALIBRATION_SPLIT_OVERLAP_OR_INVALID_ID")
        seen.add(i)
        groups[group] = split
        _, blocks, required = prepare_case(row["case"], allow_empty_required=True)
        if type(top_k) is not int or not 1 <= top_k <= len(blocks):
            raise ValueError("INVALID_TOP_K")
        splits[split].append((row, required))
    for values in splits.values():
        if not any(req for _, req in values) or not any(not req for _, req in values):
            raise ValueError("POSITIVE_AND_NEGATIVE_CASES_REQUIRED")

    def score(values):
        scored = []
        for row, required in values:
            receipt = compare(row["case"], top_k=top_k, classical_controls=True,
                              allow_unanswerable=True, encode=encode, encoder_id=encoder_id)
            ranks = {"lexical": receipt["lexical"]["ranked"]}
            ranks.update({name: receipt["classical_controls"][name]["ranked"]
                          for name in ("bm25", "trigram_cosine")})
            if encode is not None:
                if receipt["status"] != "COMPARISON_AVAILABLE" or receipt["neural"] is None:
                    raise ValueError("CALIBRATION_ENCODER_UNAVAILABLE")
                ranks["neural"] = receipt["neural"]["ranked"]
            scored.append((row["id"], required, ranks))
        return scored

    def measure(scored, method, floor, *, reject_all=False):
        details = []
        for i, required, ranks in scored:
            if reject_all:
                selected, status = [], "REJECT_ALL_CONTROL"
            elif floor is None:
                selected = [r["id"] for r in ranks[method][:top_k]]
                status = "FIXED_K"
            else:
                selected, status = _select_ranked(ranks[method], top_k, floor)
            chosen = set(selected)
            details.append({"id": i, "positive": bool(required), "selected_ids": selected,
                            "status": status, "exact": chosen == required,
                            "tp": len(chosen & required), "fp": len(chosen - required),
                            "fn": len(required - chosen)})
        positives = [d for d in details if d["positive"]]
        negatives = [d for d in details if not d["positive"]]
        accepted = sum(bool(d["selected_ids"]) for d in details)
        tp, fp, fn = (sum(d[k] for d in details) for k in ("tp", "fp", "fn"))
        return {"cases": len(details), "exact": sum(d["exact"] for d in details),
                "positive_count": len(positives), "positive_exact": sum(d["exact"] for d in positives),
                "positive_abstentions": sum(not d["selected_ids"] for d in positives),
                "negative_count": len(negatives),
                "negative_false_accepts": sum(bool(d["selected_ids"]) for d in negatives),
                "accepted": accepted, "coverage": accepted / len(details),
                "tp": tp, "fp": fp, "fn": fn, "details": details}

    validation = score(splits["validation"])
    frozen = {}
    for method in methods:
        values = sorted({r["score"] for _, _, ranks in validation for r in ranks[method]})
        # Include a floor above all VALIDATION scores. It does not imply
        # reject-all on unseen data. The true reject-all control is separate.
        candidates = values + [math.nextafter(values[-1], math.inf)]
        trials = [(floor, measure(validation, method, floor)) for floor in candidates]
        # Predeclared objective: exact set match incl. empty negatives; break ties
        # by fewer negative false accepts, then more exact positives, then floor.
        floor, metrics = max(trials, key=lambda p: (p[1]["exact"],
                             -p[1]["negative_false_accepts"], p[1]["positive_exact"], p[0]))
        frozen[method] = {"floor": floor, "validation": metrics,
                          "validation_candidate_count": len(candidates),
                          "fixed_k_validation": measure(validation, method, None)}
    # Score held-out cases only AFTER all floors have been chosen.
    test = score(splits["test"])
    for method, record in frozen.items():
        record["test"] = measure(test, method, record["floor"])
        record["fixed_k_test"] = measure(test, method, None)

    reject_all = {"validation": measure(validation, "lexical", None, reject_all=True),
                  "test": measure(test, "lexical", None, reject_all=True)}
    for record in frozen.values():
        for split in ("validation", "test"):
            record[split + "_exact_delta_vs_reject_all"] = (
                record[split]["exact"] - reject_all[split]["exact"])
    return {"schema": ("brainnet.selective_retrieval_calibration.v1" if encode is not None
                       else "brainnet.selective_classical_calibration.v1"),
            "encoder_id": encoder_id,
            "top_k": top_k, "fit_split": "validation", "evaluation_split": "test",
            "selection_objective": "exact_count_then_fewer_negative_false_accepts_then_positive_exact_then_higher_floor",
            "source_group_disjoint": True, "methods": frozen,
            "reject_all_control": reject_all,
            "independent_test_verified": False, "calibration_generalizes": False,
            "facts_verified": False, "automatic_promotion": False, "action_authorized": False}


def compare(case, *, top_k, encode=None, encoder_id=None, classical_controls=False,
            allow_unanswerable=False, selective_floors=None):
    """encode(question, descriptions)->query vector followed by document vectors.
    top_k is fixed by the caller, never inferred from the evaluation oracle.
    No neural failure is silently converted into a neural success.
    Empty oracles are permitted only in explicit negative-case experiments.
    Selective floors are caller-provided, uncalibrated laboratory controls,
    never confidence estimates or authority. The oracle is evaluation only.
    """
    if type(allow_unanswerable) is not bool:
        raise ValueError("INVALID_NEGATIVE_CASE_MODE")
    q, blocks, required = prepare_case(case, allow_empty_required=allow_unanswerable)
    if selective_floors is not None:
        permitted = {"lexical"}
        if classical_controls:
            permitted.update(("bm25", "trigram_cosine"))
        if encode is not None:
            permitted.add("neural")
        if (not isinstance(selective_floors, dict) or not selective_floors
                or not set(selective_floors) <= permitted):
            raise ValueError("INVALID_SELECTIVE_FLOORS")
        for value in selective_floors.values():
            if type(value) not in (float, int) or not math.isfinite(value):
                raise ValueError("INVALID_SELECTIVE_FLOORS")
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
                "recall": hits / len(required) if required else None, "ranking_seconds": elapsed,
                "text": text, "evidence_refs": refs, "structural_verified": True}
    started = time.perf_counter()
    lexical = lexical_scores(q, descriptions)
    baseline = evaluate(lexical, "LEXICAL", time.perf_counter()-started)
    controls = None
    if classical_controls:
        started = time.perf_counter()
        scores_by_method = classical_control_scores(q, descriptions)
        scoring_seconds = time.perf_counter() - started
        controls = {name: evaluate(scores, name.upper(), None)
                    for name, scores in scores_by_method.items()}
        controls["joint_scoring_seconds"] = scoring_seconds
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
    selective = None
    if selective_floors is not None:
        available = {"lexical": baseline, "neural": neural}
        if controls is not None:
            available.update({name: controls[name] for name in ("bm25", "trigram_cosine")})
        selective = {}
        for name, floor in selective_floors.items():
            arm = available[name]
            if arm is None:
                selective[name] = {"status": "METHOD_UNAVAILABLE", "selected_ids": None,
                                   "false_accept": None, "exact_selection": None,
                                   "text": None, "structural_verified": False}
                continue
            selected, state = _select_ranked(arm["ranked"], top_k, floor)
            hits = len(set(selected) & required)
            rendered, refs = assemble(selected, blocks) if selected else (None, [])
            selective[name] = {
                "status": state, "score_floor": floor, "selected_ids": selected,
                "precision": hits / len(selected) if selected else None,
                "recall": hits / len(required) if required else None,
                "exact_selection": set(selected) == required,
                "false_accept": bool(selected) if not required else None,
                "missed_required": len(required) - hits,
                "text": rendered, "evidence_refs": refs,
                "structural_verified": bool(selected),
                "calibration_verified": False, "semantic_verified": False,
                "action_authorized": False}
    return {"schema": "brainnet.semantic_retrieval_experiment.v1",
            "status": status, "encoder_id": encoder_id, "encoder_failure": failure,
            "top_k": top_k, "candidate_count": len(ids), "lexical": baseline,
            "neural": neural, "classical_controls": controls,
            "oracle_has_relevant_blocks": bool(required), "selective": selective,
            "facts_verified": False, "quality_verified": False,
            "automatic_promotion": False, "action_authorized": False}


def _select_claim_context(ranked, blocks, budget, floor):
    """Opt-in lab selection: explicit connector closure within the same budget.

    Equal-score groups are indivisible (no arbitrary ID selection at a tie).
    Stop at the first group that cannot fit; do not replace it with a lower
    ranked group. Context-only claims consume budget even below the floor.
    This is syntactic continuity, not semantic sufficiency or confidence.
    """
    predecessor = {}
    invalid = set()
    for i, (_, plan, _) in blocks.items():
        flat = 0
        for _, claims in plan.sections:
            for j, claim in enumerate(claims):
                ref = (i, flat)
                if claim.connector != "none":
                    if j == 0:
                        invalid.add(ref)
                    else:
                        predecessor[ref] = (i, flat - 1)
                flat += 1

    eligible = [(tuple(ref), float(score)) for ref, score in ranked
                if score >= floor]
    chosen, roots = set(), set()
    stopped = None
    pos = 0
    while pos < len(eligible):
        end = pos + 1
        while end < len(eligible) and abs(eligible[end][1]-eligible[pos][1]) <= 1e-12:
            end += 1
        group = {ref for ref, _ in eligible[pos:end]}
        closure = set(group)
        pending = list(group)
        while pending:
            ref = pending.pop()
            if ref in invalid:
                stopped = "INVALID_EXPLICIT_CONTEXT"
                break
            parent = predecessor.get(ref)
            if parent is not None and parent not in closure:
                closure.add(parent)
                pending.append(parent)
        if stopped is not None:
            break
        if len(chosen | closure) > budget:
            stopped = "BUDGET_OR_TIE"
            break
        chosen.update(closure)
        roots.update(group)
        pos = end

    if not chosen:
        status = "ABSTAIN_" + (stopped or "BELOW_FLOOR")
    else:
        status = "PARTIAL_" + stopped if stopped else "CANDIDATES"
    return {"status":status, "floor":floor, "claim_budget":budget,
            "selected_claims":[list(ref) for ref in sorted(chosen)],
            "ranked_root_claims":[list(ref) for ref in sorted(roots)],
            "context_only_claims":[list(ref) for ref in sorted(chosen-roots)],
            "unused_budget":budget-len(chosen), "stopped_reason":stopped,
            "semantic_dependencies_verified":False,
            "calibration_verified":False, "action_authorized":False}


def compare_proposition_units(case, *, top_k, objectives, optional_claims=None,
                              selective_claim_floors=None):
    """Compare classical block retrieval and claim retrieval at equal claim count.

    Exploratory laboratory only. Each method's top-k block arm supplies the
    claim budget, not the oracle. Both rank the entire available catalog.
    Source order is preserved by the existing MOAC subset realizer.
    No training, threshold fitting, new memory or automatic promotion.
    """
    question, blocks, _ = prepare_case(case, allow_empty_required=True)
    if type(top_k) is not int or not 1 <= top_k <= len(blocks):
        raise ValueError("INVALID_TOP_K")
    refs, surfaces = [], []
    for i, (_, plan, _) in blocks.items():
        j = 0
        for _, claims in plan.sections:
            for claim in claims:
                refs.append([i, j])
                surfaces.append(claim.subject + " " +
                                VERBS[claim.predicate][claim.number == "plural"] +
                                " " + claim.object)
                j += 1
    if len(refs) > 128:
        raise ValueError("PROPOSITION_CATALOG_CAPACITY")
    if selective_claim_floors is not None:
        if (not isinstance(selective_claim_floors, dict) or not selective_claim_floors
                or set(selective_claim_floors) - {"lexical", "bm25", "trigram_cosine"}
                or any(type(v) not in (int, float) or not math.isfinite(v) or v <= 0
                       for v in selective_claim_floors.values())):
            raise ValueError("INVALID_SELECTIVE_CLAIM_FLOORS")
    started = time.perf_counter()
    block_result = compare(case, top_k=top_k, classical_controls=True,
                           allow_unanswerable=True)
    block_seconds = time.perf_counter() - started
    started = time.perf_counter()
    claim_scores = {"lexical": lexical_scores(question, surfaces),
                    **classical_control_scores(question, surfaces)}
    scoring_seconds = time.perf_counter() - started
    selections = {}
    # All rankings and budgets are determined before reading annotations.
    for name, scores in claim_scores.items():
        arm = (block_result["lexical"] if name == "lexical"
               else block_result["classical_controls"][name])
        ids = arm["selected_ids"]
        budget = sum(ref[0] in ids for ref in refs)
        ranked = sorted(zip(refs, scores), key=lambda row: (-row[1], tuple(row[0])))
        selective = None
        if selective_claim_floors is not None and name in selective_claim_floors:
            selective = _select_claim_context(ranked, blocks, budget, selective_claim_floors[name])
        selections[name] = (ids, budget, [ref for ref, _ in ranked[:budget]], selective)
    methods = {}
    for name, (ids, budget, selected, selective) in selections.items():
        block_audit = evaluate_proposition_coverage(case, ids, objectives=objectives,
                                                   optional_claims=optional_claims)
        try:
            rendered = assemble_propositions(selected, blocks)
        except ValueError as exc:
            if str(exc) != "PROPOSITION_CONTEXT_REQUIRED":
                raise
            # Do not repair a failed selection or silently refill its budget.
            claim_arm = {"status":"PROPOSITION_CONTEXT_REQUIRED",
                         "proposed_claims":selected, "realization":None, "audit":None}
        else:
            audit = evaluate_proposition_coverage(case, selected_claims=selected,
                objectives=objectives, optional_claims=optional_claims)
            claim_arm = {"status":"REALIZED", "proposed_claims":selected,
                         "realization":rendered, "audit":audit}
        methods[name] = {"matched_claim_budget":budget,
                         "block":{"selected_ids":ids,"audit":block_audit},
                         "claim":claim_arm}
        if selective is not None:
            refs_selected = selective["selected_claims"]
            selective["realization"] = assemble_propositions(refs_selected, blocks)
            selective["audit"] = evaluate_proposition_coverage(case, selected_claims=refs_selected,
                objectives=objectives, optional_claims=optional_claims)
            methods[name]["selective_claim"] = selective
    return {"schema":"brainnet.proposition_unit_comparison.v1",
            "top_k_blocks":top_k,"candidate_blocks":len(blocks),
            "candidate_claims":len(refs),"methods":methods,
            "block_control_seconds":block_seconds,
            "claim_scoring_seconds":scoring_seconds,
            "timing_comparable_end_to_end":False,
            "oracle_used_for_ranking":False,"independent_test_verified":False,
            "facts_verified":False,"quality_verified":False,
            "automatic_promotion":False,"action_authorized":False}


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


class OllamaBatchEncoder:
    """Opt-in S02 consumer of the existing backend; no persistent index."""
    def __init__(self, backend, model, *, convention):
        from model_role import role
        if convention not in ("minilm","e5","qwen3") or role(model)!="EMBEDDING_ONLY":
            raise ValueError("INVALID_ENCODER_CONFIGURATION")
        is_qwen3 = model.casefold().rsplit("/",1)[-1].split(":",1)[0] == "qwen3-embedding"
        if is_qwen3 != (convention == "qwen3"):
            raise ValueError("ENCODER_CONVENTION_MISMATCH")
        self.backend,self.model,self.convention=backend,model,convention
        self.last_receipt=None

    def __call__(self, question, descriptions):
        from inference_backend import EmbeddingRequest
        self.last_receipt=None
        if self.convention == "qwen3":
            query = "Instruct: Retrieve Portuguese passages relevant to the query.\nQuery:" + question
            values = [query, *descriptions]
        elif self.convention == "e5":
            values = ["query: " + question, *("passage: " + d for d in descriptions)]
        else:
            values = [question, *descriptions]
        result=self.backend.embed(EmbeddingRequest(tuple(values),model=self.model))
        self.last_receipt={"model":result.model,"input_tokens":result.input_tokens,
                           "dimension":len(result.vectors[0]),"vectors":len(result.vectors),
                           "generation_calls":0,"model_digest_verified":False}
        return result.vectors


def run_ollama_pilot(rows, *, encoder, top_k=2):
    """Reuse S02's frozen split evaluator; measure every requested encoder batch."""
    if not isinstance(encoder,OllamaBatchEncoder):
        raise ValueError("OLLAMA_BATCH_ENCODER_REQUIRED")
    receipts=[]
    def encode(question,descriptions):
        started=time.perf_counter()
        vectors=encoder(question,descriptions)
        receipt=encoder.last_receipt
        if not isinstance(receipt,dict):
            raise ValueError("EMBEDDING_RECEIPT_MISSING")
        receipts.append({**receipt,"seconds":time.perf_counter()-started})
        return vectors
    started=time.perf_counter()
    calibration=calibrate_retrieval_pilot(rows,top_k=top_k,encode=encode,
                                          encoder_id=encoder.model)
    if len(receipts)!=len(rows):
        raise ValueError("UNEXPECTED_ENCODER_CALL_COUNT")
    # Do not aggregate partial token counts into a misleading total.
    known=[r["input_tokens"] for r in receipts if type(r["input_tokens"]) is int]
    dims={r["dimension"] for r in receipts}
    models={r["model"] for r in receipts}
    if len(dims)!=1 or len(models)!=1:
        raise ValueError("INCONSISTENT_ENCODER_RECEIPTS")
    return {"schema":"brainnet.s02.local_ollama_pilot.v1",
            "calibration":calibration,"convention":encoder.convention,
            "encoder_batches":len(receipts),"embedding_dimension":next(iter(dims)),
            "reported_model":next(iter(models)),
            "input_tokens":sum(known) if len(known)==len(receipts) else None,
            "token_counted_batches":len(known),"generation_calls":0,
            "encoder_seconds":sum(r["seconds"] for r in receipts),
            "evaluation_seconds":time.perf_counter()-started,
            "batch_receipts":receipts,
            "model_digest_verified":False,"placement_verified":False,
            "independent_test_verified":False,"automatic_promotion":False,
            "facts_verified":False,"action_authorized":False}


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    inputs=ap.add_mutually_exclusive_group(required=True)
    inputs.add_argument("--case")
    inputs.add_argument("--pilot",help="existing frozen S02 fixture, explicit Ollama comparison")
    ap.add_argument("--top-k", required=True, type=int)
    encoders=ap.add_mutually_exclusive_group()
    encoders.add_argument("--encoder-dir")
    encoders.add_argument("--ollama-encoder",help="already installed local encoder, no download")
    ap.add_argument("--endpoint",default="http://127.0.0.1:11435")
    ap.add_argument("--classical-controls", action="store_true")
    ap.add_argument("--convention", choices=("minilm", "e5", "qwen3"))
    ap.add_argument("--run-local", action="store_true")
    args = ap.parse_args()
    if not args.run_local:
        ap.error("explicit --run-local required")
    if args.ollama_encoder and args.convention is None:
        ap.error("--ollama-encoder requires explicit --convention")
    if args.pilot and not args.ollama_encoder:
        ap.error("--pilot requires --ollama-encoder")
    convention=args.convention or "e5"
    path = Path(args.case or args.pilot)
    if path.stat().st_size > 512_000:
        ap.error("case exceeds size limit")
    case = json.loads(path.read_text(encoding="utf-8"))
    if not args.pilot:
        prepare_case(case)
    encoder = None
    setup_s = None
    setup_failure = None
    if args.encoder_dir:
        started = time.perf_counter()
        try:
            encoder = LocalMeanEncoder(args.encoder_dir, convention=convention)
        except Exception as exc:
            setup_failure = type(exc).__name__
        setup_s = time.perf_counter()-started
    elif args.ollama_encoder:
        from inference_backend import HTTPInferenceBackend
        started=time.perf_counter()
        try:
            backend=HTTPInferenceBackend(args.endpoint,args.ollama_encoder,"ollama")
            encoder=OllamaBatchEncoder(backend,args.ollama_encoder,convention=convention)
        except Exception as exc:
            setup_failure=type(exc).__name__
        setup_s=time.perf_counter()-started
    if args.pilot:
        import hashlib
        if setup_failure:
            print(json.dumps({"status":"ENCODER_UNAVAILABLE","encoder_failure":setup_failure,
                              "automatic_promotion":False}))
            raise SystemExit(2)
        try:
            report=run_ollama_pilot(case["cases"],encoder=encoder,top_k=args.top_k)
        except (ValueError,KeyError,TypeError) as exc:
            print(json.dumps({"status":"PILOT_INCOMPLETE","error":str(exc),
                              "automatic_promotion":False}))
            raise SystemExit(2)
        report["fixture_sha256"]=hashlib.sha256(path.read_bytes()).hexdigest()
        report["encoder_setup_seconds"]=setup_s
        print(json.dumps(report,ensure_ascii=False,indent=2,allow_nan=False))
        return
    result = compare(case, top_k=args.top_k, encode=encoder,
                     encoder_id=args.ollama_encoder or (convention if args.encoder_dir else None),
                     classical_controls=args.classical_controls)
    result["encoder_setup_seconds"] = setup_s
    if isinstance(encoder,OllamaBatchEncoder):
        result["encoder_receipt"]=encoder.last_receipt
    if setup_failure:
        result.update(status="ENCODER_UNAVAILABLE", encoder_failure=setup_failure)
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
