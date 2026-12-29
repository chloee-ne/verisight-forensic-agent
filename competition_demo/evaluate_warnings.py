"""Evaluate deterministic citation warnings on a labelled synthetic development set.

Run from the repository root:
    python -m competition_demo.evaluate_warnings
This evaluates the keyword baseline only. It makes no model calls.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from .warn import KINDS, keyword_warnings

DATASET = Path(__file__).parent / "evaluation" / "warning_cases_v1.json"
CHALLENGE_DATASET = Path(__file__).parent / "evaluation" / "warning_challenge_v1.json"


def _ratio(numerator: int, denominator: int) -> float | None:
    return round(numerator / denominator, 4) if denominator else None


def _scores(tp: int, fp: int, fn: int) -> dict:
    precision = _ratio(tp, tp + fp)
    recall = _ratio(tp, tp + fn)
    f1_denominator = 2 * tp + fp + fn
    # A supported class with no predictions has F1=0, not None.
    f1 = round(2 * tp / f1_denominator, 4) if f1_denominator else None
    return {
        "tp": tp,
        "fp": fp,
        "fn": fn,
        "support": tp + fn,
        "predicted": tp + fp,
        "precision": precision,
        "recall": recall,
        "f1": f1,
    }


def load_cases(path: str | Path = DATASET) -> dict:
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    if data.get("schema_version") != 1 or not isinstance(data.get("cases"), list):
        raise ValueError("Unsupported warning evaluation dataset schema.")
    seen = set()
    valid_kinds = set(KINDS)
    for index, case in enumerate(data["cases"], start=1):
        case_id = case.get("id")
        if not isinstance(case_id, str) or not case_id or case_id in seen:
            raise ValueError(f"Case {index} has a missing or duplicate id.")
        seen.add(case_id)
        if not isinstance(case.get("pages"), list) or not case["pages"]:
            raise ValueError(f"Case {case_id} must contain at least one page.")
        if any(not isinstance(page, str) for page in case["pages"]):
            raise ValueError(f"Case {case_id} pages must all be strings.")
        row = case.get("row")
        if not isinstance(row, dict) or type(row.get("page_number")) is not int:
            raise ValueError(f"Case {case_id} has an invalid citation row.")
        if not 1 <= row["page_number"] <= len(case["pages"]):
            raise ValueError(f"Case {case_id} cites a page outside the fixture.")
        expected = case.get("expected_warnings")
        if not isinstance(expected, list) or not set(expected) <= valid_kinds:
            raise ValueError(f"Case {case_id} has invalid expected warning labels.")
    return data


def evaluate(path: str | Path = DATASET) -> dict:
    dataset = load_cases(path)
    kinds = list(dataset.get("warning_kinds", KINDS.keys()))
    counts = {kind: {"tp": 0, "fp": 0, "fn": 0} for kind in kinds}
    exact_cases = 0
    false_positives = []
    missed_warnings = []
    case_results = []

    for case in dataset["cases"]:
        expected = set(case["expected_warnings"])
        predicted_warnings = keyword_warnings(case["pages"], case["row"])
        predicted = {warning["kind"] for warning in predicted_warnings}
        if not predicted <= set(kinds):
            raise ValueError(f"Case {case['id']} produced an unknown warning kind.")
        if expected == predicted:
            exact_cases += 1

        for kind in kinds:
            if kind in expected and kind in predicted:
                counts[kind]["tp"] += 1
            elif kind in predicted:
                counts[kind]["fp"] += 1
            elif kind in expected:
                counts[kind]["fn"] += 1

        extra = sorted(predicted - expected)
        missing = sorted(expected - predicted)
        if extra:
            false_positives.append({"id": case["id"], "unexpected": extra})
        if missing:
            missed_warnings.append({"id": case["id"], "missed": missing})
        case_results.append({
            "id": case["id"],
            "expected": sorted(expected),
            "predicted": sorted(predicted),
            "exact_match": expected == predicted,
        })

    by_kind = {kind: _scores(**counts[kind]) for kind in kinds}
    totals = {
        metric: sum(counts[kind][metric] for kind in kinds)
        for metric in ("tp", "fp", "fn")
    }
    micro = _scores(**totals)
    f1_values = [value["f1"] for value in by_kind.values() if value["f1"] is not None]
    return {
        "dataset_name": dataset.get("dataset_name", "Unnamed dataset"),
        "dataset_status": dataset.get("dataset_status", "unspecified"),
        "case_count": len(dataset["cases"]),
        "exact_case_matches": exact_cases,
        "exact_case_match_rate": _ratio(exact_cases, len(dataset["cases"])),
        "micro": micro,
        "macro_f1": round(sum(f1_values) / len(f1_values), 4) if f1_values else None,
        "by_kind": by_kind,
        "false_positives": false_positives,
        "missed_warnings": missed_warnings,
        "cases": case_results,
        "interpretation": (
            "Synthetic development-set results for the deterministic keyword baseline only. "
            "Not an independent holdout, live-model evaluation, or measure of legal/forensic accuracy."
        ),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dataset", type=Path, default=DATASET)
    parser.add_argument("--json", action="store_true", help="Print the complete result as JSON.")
    args = parser.parse_args()
    result = evaluate(args.dataset)

    if args.json:
        print(json.dumps(result, indent=2))
        return

    print(result["dataset_name"])
    print(f"Status: {result['dataset_status']}")
    print(f"Cases: {result['case_count']}")
    print(
        f"Exact case matches: {result['exact_case_matches']}/{result['case_count']} "
        f"({result['exact_case_match_rate']})"
    )
    print(
        "Micro  "
        f"precision={result['micro']['precision']}  "
        f"recall={result['micro']['recall']}  "
        f"F1={result['micro']['f1']}"
    )
    print(f"Macro F1: {result['macro_f1']}")
    print()
    print("Per warning type:")
    for kind, score in result["by_kind"].items():
        print(
            f"  {kind:10} P={score['precision']}  R={score['recall']}  "
            f"F1={score['f1']}  TP={score['tp']} FP={score['fp']} FN={score['fn']}"
        )
    if result["false_positives"]:
        print()
        print("False positives:")
        for item in result["false_positives"]:
            print(f"  {item['id']}: {', '.join(item['unexpected'])}")
    if result["missed_warnings"]:
        print()
        print("Missed warnings:")
        for item in result["missed_warnings"]:
            print(f"  {item['id']}: {', '.join(item['missed'])}")
    print()
    print(result["interpretation"])


if __name__ == "__main__":
    main()
