"""R01 bounded synthetic mixed-claim report; no model or network."""
import json
from pathlib import Path
from semantic_vehicle_retrieval import compare_proposition_units


def run():
    path = Path(__file__).resolve().parents[1] / "docs/fixtures/R01_PROPOSITION_MIXED_SYNTHETIC.json"
    corpus = json.loads(path.read_text(encoding="utf-8"))
    if len(corpus["cases"]) != 12:
        raise ValueError("UNEXPECTED_CORPUS_SIZE")
    rows = []
    for row in corpus["cases"]:
        for k in (1, 2):
            result = compare_proposition_units(row["case"], top_k=k,
                objectives=row["objectives"], optional_claims=row["optional_claims"])
            methods = {}
            for method, arms in result["methods"].items():
                methods[method] = {"budget":arms["matched_claim_budget"],
                    "block":arms["block"]["audit"],
                    "claim":arms["claim"]["audit"],
                    "claim_status":arms["claim"]["status"]}
            rows.append({"id":row["id"],"kind":row["kind"],"k":k,"methods":methods})
    summary = {}
    for k in (1,2):
        summary[str(k)] = {}
        for method in ("lexical","bm25","trigram_cosine"):
            summary[str(k)][method] = {}
            for unit in ("block","claim"):
                counts = dict(cases=0, positive_cases=0, negative_cases=0,
                    blocked=0, required=0, covered=0, emitted=0, outside=0,
                    positive_complete=0, acceptable_complete=0,
                    negative_false_accepts=0)
                for row in rows:
                    if row["k"] != k:
                        continue
                    counts["cases"] += 1
                    positive = row["kind"] != "negative"
                    counts["positive_cases" if positive else "negative_cases"] += 1
                    arms = row["methods"][method]
                    audit = arms[unit]
                    # A blocked claim selection emitted nothing; preserve its
                    # missing requirements without claiming semantic abstention.
                    counts["required"] += arms["block"]["required_claims"]
                    if audit is None:
                        counts["blocked"] += 1
                        continue
                    counts["covered"] += audit["covered_required"]
                    counts["emitted"] += audit["emitted_claims"]
                    counts["outside"] += len(audit["outside_oracle_claims"])
                    counts["positive_complete"] += bool(positive and audit["all_objectives_complete"])
                    counts["acceptable_complete"] += bool(positive and audit["acceptable_complete_selection"])
                    counts["negative_false_accepts"] += audit["negative_false_accept"] is True
                counts["required_recall"] = counts["covered"]/counts["required"] if counts["required"] else None
                counts["annotated_relevance_precision"] = (
                    (counts["emitted"]-counts["outside"])/counts["emitted"] if counts["emitted"] else None)
                summary[str(k)][method][unit] = counts
    return {"schema":"brainnet.r01.proposition_mixed_report.v1",
            "summary":summary,"rows":rows,"synthetic":True,
            "fixed_k":True,"calibrated_abstention":False,
            "independent_test_verified":False,"facts_verified":False,
            "automatic_promotion":False,"action_authorized":False}


if __name__ == "__main__":
    report = run()
    # CI logs need only aggregates; the function retains per-case receipts.
    print(json.dumps({k:v for k,v in report.items() if k != "rows"}, allow_nan=False))
