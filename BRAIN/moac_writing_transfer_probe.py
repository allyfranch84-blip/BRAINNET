"""Real H-MEM/realizer probe, optionally real local Ollama comparisons.

No Kernel/UI startup, model download, operational memory or external calls.
Teacher assertions are experimental proposals, not independent truth labels.
"""
import argparse
import json
from pathlib import Path
import time

from moac_taught_relations import teach, compose, lab_index, question_topic
from moac_vehicle import literal_coverage, measure


def row(s, surface, predicate, obj, evidence, link=None, number="singular"):
    return {"subject": s, "subject_surface": surface, "number": number,
            "predicate": predicate, "object_surface": obj,
            "link": link, "evidence": evidence}


def lesson():
    return [
        row("neurônio", "O neurônio", "is_a", "uma célula especializada na comunicação",
            "Neurônios são células especializadas na recepção, integração e transmissão de sinais."),
        row("neurônio", "O neurônio", "has_part", "um corpo celular",
            "O corpo celular contém o núcleo e mantém funções metabólicas da célula.", "corpo celular"),
        row("neurônio", "O neurônio", "has_part", "dendritos",
            "Dendritos são prolongamentos que recebem grande parte dos sinais sinápticos.", "dendritos"),
        row("neurônio", "O neurônio", "has_part", "um axônio",
            "O axônio conduz sinais elétricos em direção a regiões de comunicação com outras células.", "axônio"),
        row("neurônio", "O neurônio", "has_function", "integrar sinais recebidos de outras células",
            "A integração de sinais excitatórios e inibitórios influencia o disparo neuronal."),
        row("corpo celular", "O corpo celular", "has_part", "o núcleo",
            "O corpo celular contém o núcleo e organelas necessárias à manutenção celular."),
        row("corpo celular", "O corpo celular", "contributes_to", "a integração dos sinais recebidos",
            "Sinais provenientes de diferentes regiões contribuem para a integração elétrica neuronal."),
        row("dendritos", "Os dendritos", "has_function", "receber sinais sinápticos",
            "Muitas sinapses terminam nos dendritos, que recebem e processam sinais.", number="plural"),
        row("dendritos", "Os dendritos", "contributes_to", "a integração de sinais no neurônio",
            "A atividade dendrítica influencia como diferentes sinais se combinam.", number="plural"),
        row("axônio", "O axônio", "is_a", "um prolongamento neuronal",
            "O axônio é um prolongamento de um neurônio."),
        row("axônio", "O axônio", "has_function", "conduzir potenciais de ação",
            "Potenciais de ação propagam-se ao longo do axônio por alterações da condutância iônica."),
        row("axônio", "O axônio", "enables", "a transmissão de sinais a regiões distantes",
            "A propagação axonal permite levar sinais elétricos a regiões distantes do corpo celular."),
        row("axônio", "O axônio", "depends_on", "gradientes iônicos e canais de membrana para a propagação do sinal",
            "A propagação de potenciais de ação depende de gradientes iônicos e canais da membrana."),
    ]


def direct(backend, model, question, plan, evidence=None):
    from inference_backend import InferenceError, InferenceRequest
    prompt = "Responda em português brasileiro, em texto claro e coerente, sem inventar fatos. " + question
    if evidence is not None:
        prompt += "\nUse apenas as seguintes proposições do professor como conteúdo:\n" + "\n".join(evidence)
    start = time.perf_counter()
    try:
        answer = backend.generate(InferenceRequest(prompt=prompt, model=model,
            max_tokens=384, context_tokens=4096, timeout=90))
        elapsed = time.perf_counter() - start
        return {"status": "MODEL_RESPONSE", "model": answer.model, "seconds": elapsed,
                "input_tokens": answer.input_tokens, "output_tokens": answer.output_tokens,
                "finish_reason": answer.finish_reason, "inference_calls": 1,
                "words": measure(answer.text, max(elapsed, 1e-9))["words"],
                "literal_coverage": literal_coverage(plan, answer.text), "text": answer.text}
    except InferenceError as exc:
        return {"status": "MODEL_UNAVAILABLE_OR_FAILED", "reason": exc.code,
                "seconds": time.perf_counter() - start, "inference_attempts": 1}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--db", required=True)
    parser.add_argument("--with-model", action="store_true")
    parser.add_argument("--model", default="qwen2.5:1.5b")
    args = parser.parse_args()
    index = lab_index(args.db, create=True)
    before = compose(index, "neurônio")
    start = time.perf_counter()
    acquired = teach(index, "neuron-lesson-v1", lesson())
    teaching_s = time.perf_counter() - start
    # New connection/index instance, not a retained response or plan.
    fresh = lab_index(args.db)
    backend = None
    if args.with_model:
        from inference_backend import HTTPInferenceBackend
        backend = HTTPInferenceBackend("http://127.0.0.1:11435", args.model, "ollama")
    report = {"status": "EXPERIMENT", "before_has_memory": before is not None,
              "teaching_seconds": teaching_s, "acquisition": acquired,
              "memory_reopened": True, "model_comparison_requested": args.with_model,
              "cases": [], "quality_judged": False, "facts_verified": False}
    for i, question in enumerate(("Explique como funciona um neurônio.", "O que é axônio?")):
        topic, _ = question_topic(question)
        start = time.perf_counter()
        result = compose(fresh, topic)
        elapsed = time.perf_counter() - start
        if result is None:
            report["cases"].append({"question": question, "status": "NO_MEMORY"})
            continue
        case = {"question": question, "memory": {
            "seconds": elapsed, "inference_calls": 0, "input_tokens": 0, "output_tokens": 0,
            "text": result["body"], "claims": result["claims"], "concepts": result["concepts"],
            "words": result["words"], "surface_verified": result["surface_verified"],
            "missing_concepts": result["missing_concepts"],
            "planning_s": result["planning_s"], "realization_s": result["realization_s"],
            "verification_s": result["verification_s"],
            "literal_coverage": literal_coverage(result["plan"], result["body"])}}
        if backend:
            evidence = [r["evidence"] for r in result["references"]]
            order = ("direct", "direct_with_same_evidence") if i % 2 == 0 else ("direct_with_same_evidence", "direct")
            case["model_order"] = order
            for condition in order:
                case[condition] = direct(backend, args.model, question, result["plan"],
                    evidence if condition == "direct_with_same_evidence" else None)
        report["cases"].append(case)
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
