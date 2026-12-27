"""Offline benchmark for cross-document contradictions and critical fact extraction.

The evaluator scores agreement with supplied reference annotations only. It does
not infer contradictions from raw documents or establish legal/factual truth.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any

DIMENSIONS = ("date", "amount", "scope", "status", "responsibility")
LABELS = ("contradiction", "not_contradiction", "insufficient_evidence")
PREDICTION_LABELS = (*LABELS, "abstain")
_SPACE = re.compile(r"\s+")


def normalize_exact(value: str) -> str:
    """Normalize only case and whitespace; preserve units, punctuation and digits."""
    return _SPACE.sub(" ", value).strip().casefold()


def _require_nonempty_string(value: Any, field: str, context: str) -> None:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{context} must contain a non-empty string {field!r}")


def _validate(data: Any) -> None:
    if not isinstance(data, dict):
        raise ValueError("benchmark input must be a JSON object")
    if data.get("schema_version") != 1:
        raise ValueError("'schema_version' must be 1")
    if data.get("scope") != "cross_document_conflict_detection":
        raise ValueError("'scope' must be 'cross_document_conflict_detection'")
    if data.get("annotation_status") not in ("synthetic_demo", "independently_adjudicated"):
        raise ValueError(
            "'annotation_status' must identify synthetic or independently adjudicated labels"
        )

    examples = data.get("examples")
    fact_checks = data.get("fact_checks")
    if not isinstance(examples, list):
        raise ValueError("'examples' must be a list")
    if not isinstance(fact_checks, list):
        raise ValueError("'fact_checks' must be a list")

    seen_ids: set[str] = set()
    for index, example in enumerate(examples, start=1):
        if not isinstance(example, dict):
            raise ValueError(f"example {index} must be an object")
        example_id = example.get("id")
        _require_nonempty_string(example_id, "id", f"example {index}")
        if example_id in seen_ids:
            raise ValueError(f"duplicate benchmark id: {example_id}")
        seen_ids.add(example_id)

        if example.get("dimension") not in DIMENSIONS:
            raise ValueError(f"example {example_id!r} has an invalid dimension")
        if example.get("reference_label") not in LABELS:
            raise ValueError(f"example {example_id!r} has an invalid reference_label")
        if example.get("system_label") not in PREDICTION_LABELS:
            raise ValueError(f"example {example_id!r} has an invalid system_label")
        _require_nonempty_string(
            example.get("system_rationale"), "system_rationale", f"example {example_id!r}"
        )

        sources = example.get("sources")
        if not isinstance(sources, list) or len(sources) < 2:
            raise ValueError(f"example {example_id!r} must contain at least two source facts")
        document_ids: set[str] = set()
        source_ids: set[str] = set()
        for source_index, source in enumerate(sources, start=1):
            if not isinstance(source, dict):
                raise ValueError(f"example {example_id!r} source {source_index} must be an object")
            for field in ("source_id", "document_id", "quote", "fact_value"):
                _require_nonempty_string(
                    source.get(field), field, f"example {example_id!r} source {source_index}"
                )
            if source["source_id"] in source_ids:
                raise ValueError(f"example {example_id!r} has duplicate source_id")
            source_ids.add(source["source_id"])
            document_ids.add(source["document_id"])
        if len(document_ids) < 2:
            raise ValueError(f"example {example_id!r} must cite at least two distinct documents")

    for index, check in enumerate(fact_checks, start=1):
        if not isinstance(check, dict):
            raise ValueError(f"fact_check {index} must be an object")
        check_id = check.get("id")
        _require_nonempty_string(check_id, "id", f"fact_check {index}")
        if check_id in seen_ids:
            raise ValueError(f"duplicate benchmark id: {check_id}")
        seen_ids.add(check_id)
        if check.get("dimension") not in DIMENSIONS:
            raise ValueError(f"fact_check {check_id!r} has an invalid dimension")
        for field in ("field", "expected_value", "system_value"):
            _require_nonempty_string(
                check.get(field), field, f"fact_check {check_id!r}"
            )


def _classification_metrics(
    rows: list[dict[str, Any]],
) -> dict[str, Any]:
    matrix = {
        reference: {prediction: 0 for prediction in PREDICTION_LABELS}
        for reference in LABELS
    }
    for row in rows:
        matrix[row["reference_label"]][row["system_label"]] += 1

    total = len(rows)
    answered = sum(
        count
        for reference in LABELS
        for prediction, count in matrix[reference].items()
        if prediction != "abstain"
    )
    correct = sum(matrix[label][label] for label in LABELS)
    per_class: dict[str, dict[str, Any]] = {}
    f1_values: list[float] = []

    for label in LABELS:
        tp = matrix[label][label]
        fp = sum(matrix[other][label] for other in LABELS if other != label)
        fn = sum(matrix[label][other] for other in PREDICTION_LABELS if other != label)
        precision = tp / (tp + fp) if tp + fp else None
        recall = tp / (tp + fn) if tp + fn else None
        denominator = 2 * tp + fp + fn
        f1 = 2 * tp / denominator if denominator else None
        per_class[label] = {
            "support": sum(matrix[label].values()),
            "precision": round(precision, 4) if precision is not None else None,
            "recall": round(recall, 4) if recall is not None else None,
            "f1": round(f1, 4) if f1 is not None else None,
        }
        if f1 is not None:
            f1_values.append(f1)

    contradiction = per_class["contradiction"]
    return {
        "examples_total": total,
        "examples_answered": answered,
        "coverage": round(answered / total, 4) if total else None,
        "correct_labels": correct,
        "accuracy_including_abstentions_as_incorrect": (
            round(correct / total, 4) if total else None
        ),
        "selective_accuracy_on_answered": (
            round(correct / answered, 4) if answered else None
        ),
        "contradiction_precision": contradiction["precision"],
        "contradiction_recall": contradiction["recall"],
        "contradiction_f1": contradiction["f1"],
        "macro_f1_over_observed_classes": (
            round(sum(f1_values) / len(f1_values), 4) if f1_values else None
        ),
        "per_class": per_class,
        "confusion_matrix_reference_rows_system_columns": matrix,
    }


def evaluate(data: dict[str, Any]) -> dict[str, Any]:
    """Score conflict labels and exact critical-field extraction independently."""
    _validate(data)
    examples = data["examples"]
    fact_checks = data["fact_checks"]

    classification = _classification_metrics(examples)
    dimension_metrics: dict[str, dict[str, Any]] = {}
    for dimension in DIMENSIONS:
        subset = [item for item in examples if item["dimension"] == dimension]
        metrics = _classification_metrics(subset)
        dimension_metrics[dimension] = {
            "examples_total": metrics["examples_total"],
            "accuracy_including_abstentions_as_incorrect": (
                metrics["accuracy_including_abstentions_as_incorrect"]
            ),
            "contradiction_precision": metrics["contradiction_precision"],
            "contradiction_recall": metrics["contradiction_recall"],
        }

    scored_examples = [
        {
            "id": item["id"],
            "dimension": item["dimension"],
            "reference_label": item["reference_label"],
            "system_label": item["system_label"],
            "correct": item["reference_label"] == item["system_label"],
        }
        for item in examples
    ]

    scored_facts = []
    for item in fact_checks:
        exact_match = normalize_exact(item["expected_value"]) == normalize_exact(
            item["system_value"]
        )
        scored_facts.append(
            {
                "id": item["id"],
                "dimension": item["dimension"],
                "field": item["field"],
                "exact_match": exact_match,
            }
        )

    fact_total = len(scored_facts)
    fact_matches = sum(item["exact_match"] for item in scored_facts)
    return {
        "scope": "cross_document_conflict_detection_and_exact_field_extraction",
        "annotation_status": data["annotation_status"],
        "warning": (
            "Scores measure agreement with supplied reference annotations and exact field "
            "matching only. They do not establish source authenticity, semantic support, "
            "legal correctness, or overall forensic accuracy. Synthetic demo outputs are "
            "not actual model performance."
        ),
        "conflict_detection": classification,
        "by_dimension": dimension_metrics,
        "fact_extraction": {
            "fields_total": fact_total,
            "fields_exact_match": fact_matches,
            "fields_mismatch": fact_total - fact_matches,
            "exact_match_rate": (
                round(fact_matches / fact_total, 4) if fact_total else None
            ),
            "comparison_rule": (
                "Case-insensitive comparison after trimming and collapsing whitespace; "
                "punctuation, digits, dates, currency symbols and units are preserved."
            ),
        },
        "examples": scored_examples,
        "fact_checks": scored_facts,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description=(
            "Evaluate annotated cross-document contradiction decisions and critical "
            "fact extraction in a VeriSight benchmark case."
        )
    )
    parser.add_argument("case_file", type=Path)
    args = parser.parse_args(argv)
    try:
        data = json.loads(args.case_file.read_text(encoding="utf-8"))
        result = evaluate(data)
    except (OSError, json.JSONDecodeError, ValueError) as error:
        print(f"Benchmark input error: {error}", file=sys.stderr)
        return 2
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
