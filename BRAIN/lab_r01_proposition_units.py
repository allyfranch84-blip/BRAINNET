"""R01 bounded synthetic mixed-claim report; no model or network."""
import argparse
import json
from pathlib import Path
from semantic_vehicle_retrieval import compare_proposition_units


METHODS = ("lexical", "bm25", "trigram_cosine")
# Predeclared in the previous contract tests: exclude zero scores only.
# This is a diagnostic floor, not a calibrated relevance threshold.
DIAGNOSTIC_FLOOR = 1e-12


def run(*, selective=False, source_backed=False):
    filename = ("R01_PROPOSITION_SOURCE_DIAGNOSTIC.json" if source_backed
                else "R01_PROPOSITION_MIXED_SYNTHETIC.json")
    path = Path(__file__).resolve().parents[1] / "docs/fixtures" / filename
    corpus = json.loads(path.read_text(encoding="utf-8"))
    if len(corpus["cases"]) != (16 if source_backed else 12):
        raise ValueError("UNEXPECTED_CORPUS_SIZE")
    rows = []
    floors = dict.fromkeys(METHODS, DIAGNOSTIC_FLOOR) if selective else None
    for row in corpus["cases"]:
        for k in (1, 2):
            result = compare_proposition_units(row["case"], top_k=k,
                objectives=row["objectives"], optional_claims=row["optional_claims"],
                selective_claim_floors=floors)
            methods = {}
            for method, arms in result["methods"].items():
                methods[method] = {"budget":arms["matched_claim_budget"],
                    "block":arms["block"]["audit"],
                    "claim":arms["claim"]["audit"],
                    "claim_status":arms["claim"]["status"]}
                if selective:
                    chosen = arms["selective_claim"]
                    methods[method]["selective_claim"] = chosen["audit"]
                    methods[method]["selection_status"] = chosen["status"]
                    methods[method]["unused_budget"] = chosen["unused_budget"]
                    methods[method]["context_only_claims"] = chosen["context_only_claims"]
            rows.append({"id":row["id"],"kind":row["kind"],"k":k,"methods":methods})
    summary = {}
    for k in (1,2):
        summary[str(k)] = {}
        for method in METHODS:
            summary[str(k)][method] = {}
            for unit in (("block","claim","selective_claim") if selective else ("block","claim")):
                counts = dict(cases=0, positive_cases=0, negative_cases=0,
                    blocked=0, required=0, covered=0, emitted=0, outside=0,
                    positive_complete=0, acceptable_complete=0,
                    negative_false_accepts=0)
                if unit == "selective_claim":
                    counts.update(budget=0, unused_budget=0, context_only=0,
                        context_outside_oracle=0, positive_empty=0, negative_empty=0,
                        statuses={})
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
                    if unit == "selective_claim":
                        counts["budget"] += arms["budget"]
                        counts["unused_budget"] += arms["unused_budget"]
                        context = {tuple(ref) for ref in arms["context_only_claims"]}
                        counts["context_only"] += len(context)
                        counts["context_outside_oracle"] += len(context & {
                            tuple(ref) for ref in audit["outside_oracle_claims"]})
                        status = arms["selection_status"]
                        counts["statuses"][status] = counts["statuses"].get(status, 0) + 1
                        counts["positive_empty" if positive else "negative_empty"] += audit["emitted_claims"] == 0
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
    receipt = {"schema":"brainnet.r01.proposition_mixed_report.v1",
            "summary":summary,"rows":rows,"synthetic":True,
            "fixed_k":True,"calibrated_abstention":False,
            "independent_test_verified":False,"facts_verified":False,
            "automatic_promotion":False,"action_authorized":False}
    if selective:
        receipt.update(schema="brainnet.r01.proposition_mixed_selective_report.v1",
            fixed_k=False, diagnostic_floors=floors, paired_budgets=True,
            no_calibration=True, test_reused=True)
        for methods in summary.values():
            for arms in methods.values():
                chosen, fixed = arms["selective_claim"], arms["claim"]
                chosen["delta_vs_fixed_claim"] = {key:chosen[key]-fixed[key]
                    for key in ("covered","emitted","outside","positive_complete",
                                "acceptable_complete","negative_false_accepts")}
    if source_backed:
        receipt.update(schema="brainnet.r01.proposition_source_diagnostic.v1",
            synthetic=False, source_backed=True, test_reused=False,
            independent_test_verified=False, facts_verified=False,
            source_groups=sorted({r["source_group"] for r in corpus["cases"]}))
    return receipt


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--selective", action="store_true")
    parser.add_argument("--source-backed", action="store_true")
    args = parser.parse_args()
    report = run(selective=args.selective, source_backed=args.source_backed)
    # CI logs need only aggregates; the function retains per-case receipts.
    print(json.dumps({k:v for k,v in report.items() if k != "rows"}, allow_nan=False))
