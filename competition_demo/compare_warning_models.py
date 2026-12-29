"""Compare keyword and model-assisted warnings on the same synthetic cases.

This command makes one model call per case and saves raw replies plus checked
predictions for audit. It refuses datasets not explicitly marked synthetic.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import platform
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable

from .ai_run import WARNING_RULES, ask_nebius, load_env
from .evaluate_warnings import CHALLENGE_DATASET, _ratio, _scores, load_cases
from .warn import build_warning_prompt, keyword_warnings, validate_model_warning_reply


def _score_predictions(dataset: dict, predictions: dict[str, list[dict]]) -> dict:
    kinds = list(dataset.get("warning_kinds", []))
    counts = {kind: {"tp": 0, "fp": 0, "fn": 0} for kind in kinds}
    exact_matches = 0
    false_positives = []
    missed_warnings = []
    case_results = []

    for case in dataset["cases"]:
        expected = set(case["expected_warnings"])
        predicted = {item["kind"] for item in predictions.get(case["id"], [])}
        if not predicted <= set(kinds):
            raise ValueError(f"Case {case['id']} produced an unknown warning kind.")
        exact = expected == predicted
        exact_matches += int(exact)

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
            "exact_match": exact,
        })

    by_kind = {kind: _scores(**counts[kind]) for kind in kinds}
    totals = {
        metric: sum(counts[kind][metric] for kind in kinds)
        for metric in ("tp", "fp", "fn")
    }
    micro = _scores(**totals)
    f1_values = [value["f1"] for value in by_kind.values() if value["f1"] is not None]
    return {
        "case_count": len(dataset["cases"]),
        "exact_case_matches": exact_matches,
        "exact_case_match_rate": _ratio(exact_matches, len(dataset["cases"])),
        "micro": micro,
        "macro_f1": round(sum(f1_values) / len(f1_values), 4) if f1_values else None,
        "by_kind": by_kind,
        "false_positives": false_positives,
        "missed_warnings": missed_warnings,
        "cases": case_results,
    }


def _git_commit() -> str | None:
    try:
        result = subprocess.run(
            ["git", "rev-parse", "HEAD"],
            check=True,
            capture_output=True,
            text=True,
            timeout=5,
        )
        return result.stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return None


def compare(
    dataset_path: str | Path = CHALLENGE_DATASET,
    ask: Callable[[str], str] = ask_nebius,
    model_name: str | None = None,
) -> dict:
    dataset_path = Path(dataset_path)
    dataset = load_cases(dataset_path)
    status = str(dataset.get("dataset_status", ""))
    if "synthetic" not in status.lower():
        raise ValueError(
            "Refusing to send this dataset to an external model: "
            "dataset_status must explicitly identify synthetic data."
        )

    keyword_predictions = {}
    model_predictions = {}
    case_records = []

    for case in dataset["cases"]:
        case_id = case["id"]
        pages = case["pages"]
        row = case["row"]
        keyword = keyword_warnings(pages, row)
        raw_prompt = build_warning_prompt(pages, row)
        raw_reply = ask(raw_prompt)
        checked, validation = validate_model_warning_reply(raw_reply, pages)
        # A reply that cannot be parsed is scored as an abstention and explicitly
        # identified in validation diagnostics rather than silently discarded.
        checked = checked or []
        keyword_predictions[case_id] = keyword
        model_predictions[case_id] = checked
        case_records.append({
            "id": case_id,
            "expected_warnings": sorted(case["expected_warnings"]),
            "prompt": raw_prompt,
            "keyword_warnings": keyword,
            "model_raw_response": raw_reply,
            "model_warnings_after_quote_validation": checked,
            "model_validation": validation,
        })

    return {
        "report_schema_version": 1,
        "report_type": "synthetic_keyword_vs_model_warning_comparison",
        "created_at_utc": datetime.now(timezone.utc).isoformat(),
        "dataset": {
            "name": dataset.get("dataset_name"),
            "status": status,
            "path": str(dataset_path),
            "sha256": hashlib.sha256(dataset_path.read_bytes()).hexdigest(),
            "baseline_commit": dataset.get("baseline_commit"),
            "case_count": len(dataset["cases"]),
        },
        "runtime": {
            "git_commit": _git_commit(),
            "python_version": platform.python_version(),
            "model": model_name or os.environ.get("NEBIUS_MODEL"),
            "temperature": 0,
            "system_rules": WARNING_RULES,
        },
        "summary": {
            "keyword_baseline": _score_predictions(dataset, keyword_predictions),
            "model_assisted": _score_predictions(dataset, model_predictions),
            "model_parse_failures": sum(
                not item["model_validation"]["parse_succeeded"] for item in case_records
            ),
            "model_quote_checked_warnings": sum(
                len(item["model_warnings_after_quote_validation"]) for item in case_records
            ),
        },
        "cases": case_records,
        "limitations": [
            "All cases and labels are synthetic author annotations, not independent adjudication.",
            "The model is evaluated only on this small internal challenge set.",
            "A quote match verifies text occurrence on the stated page, not semantic support or legal effect.",
            "Model parse failures are scored as abstentions and counted separately.",
            "These results are not legal, forensic, or production accuracy claims.",
        ],
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dataset", type=Path, default=CHALLENGE_DATASET)
    parser.add_argument(
        "--output",
        type=Path,
        required=True,
        help="Path for the JSON report; choose a new filename for each run.",
    )
    args = parser.parse_args()

    load_env()
    if not os.environ.get("NEBIUS_API_KEY") or not os.environ.get("NEBIUS_MODEL"):
        raise SystemExit(
            "Set NEBIUS_API_KEY and NEBIUS_MODEL in .env or the environment first."
        )

    def ask_warning(prompt: str) -> str:
        return ask_nebius(prompt, system_rules=WARNING_RULES)

    result = compare(
        dataset_path=args.dataset,
        ask=ask_warning,
        model_name=os.environ["NEBIUS_MODEL"],
    )
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    print("VeriSight keyword vs. model-assisted warning comparison")
    print(f"Dataset: {result['dataset']['name']} ({result['dataset']['case_count']} cases)")
    print(f"Model: {result['runtime']['model']}")
    print(f"Keyword micro F1: {result['summary']['keyword_baseline']['micro']['f1']}")
    print(f"Model micro F1:   {result['summary']['model_assisted']['micro']['f1']}")
    print(f"Model parse failures: {result['summary']['model_parse_failures']}")
    print(f"Saved raw responses and checked predictions to: {args.output}")
    print("Synthetic internal evaluation only; not independent or legal/forensic accuracy.")


if __name__ == "__main__":
    main()
