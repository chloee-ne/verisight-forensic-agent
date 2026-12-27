"""Quality-check independent VeriSight annotations and report inter-rater agreement.

This is an offline annotation QA utility. It does not evaluate live model accuracy,
validate source truth, or certify legal/forensic conclusions.
"""
from __future__ import annotations

import argparse
import csv
import json
import re
import sys
from collections import Counter
from pathlib import Path
from typing import Any

REQUIRED_COLUMNS = (
    "study_id",
    "matter_id",
    "document_id",
    "document_sha256",
    "document_version",
    "evaluation_unit_id",
    "evaluation_unit_type",
    "page_number",
    "annotator_1_id",
    "annotator_2_id",
    "annotation_version",
)

# Each pair is compared independently. The adjudicated field is mandatory when
# the two annotators disagree or only one annotator supplies a value.
FIELD_MAP = {
    "page_inventory_complete": "adjudicated_page_inventory_complete",
    "page_legible": "adjudicated_page_legible",
    "ground_truth_text": "adjudicated_text",
    "critical_field_type": "adjudicated_critical_field_type",
    "ground_truth_value": "adjudicated_value",
    "quote": "adjudicated_quote",
    "claim_support": "adjudicated_claim_support",
    "contradiction_ids": "adjudicated_contradiction_ids",
    "exculpatory_present": "adjudicated_exculpatory_present",
    "privilege_status": "adjudicated_privilege_status",
    "restricted_exposure": "adjudicated_restricted_exposure",
    "signature_reference_provenance": "adjudicated_signature_reference_provenance",
    "signer_attribution_status": "adjudicated_signer_attribution_status",
    "signature_visual_comparison_result": "adjudicated_signature_visual_comparison_result",
}
CATEGORICAL_FIELDS = {
    "page_inventory_complete",
    "page_legible",
    "critical_field_type",
    "claim_support",
    "exculpatory_present",
    "privilege_status",
    "restricted_exposure",
    "signature_reference_provenance",
    "signer_attribution_status",
    "signature_visual_comparison_result",
}
CLAIM_SUPPORT_LABELS = {
    "supports",
    "contradicts",
    "insufficient_evidence",
}
EVALUATION_UNIT_TYPES = {
    "page_inventory",
    "transcription",
    "critical_field",
    "citation",
    "claim_support",
    "contradiction",
    "privilege",
    "financial",
    "signature",
    "exculpatory",
    "other",
}
REQUIRED_FIELDS_BY_UNIT_TYPE = {
    "page_inventory": ("page_inventory_complete", "page_legible"),
    "transcription": ("ground_truth_text",),
    "critical_field": ("critical_field_type", "ground_truth_value"),
    "citation": ("quote",),
    "claim_support": ("claim_support",),
    "contradiction": ("contradiction_ids",),
    "privilege": ("privilege_status", "restricted_exposure"),
    "financial": ("critical_field_type", "ground_truth_value"),
    "signature": (
        "signature_reference_provenance",
        "signer_attribution_status",
        "signature_visual_comparison_result",
    ),
    "exculpatory": ("exculpatory_present",),
    "other": (),
}
POSITIVE_EXPOSURE_VALUES = {"yes", "true", "1"}
BOOLEAN_FIELDS = {
    "page_inventory_complete",
    "page_legible",
    "exculpatory_present",
    "restricted_exposure",
}
# "unknown" prevents unavailable evidence from being silently coded as "no".
BOOLEAN_VALUES = {"yes", "no", "true", "false", "1", "0", "unknown"}
CONTROLLED_LABELS = {
    "claim_support": CLAIM_SUPPORT_LABELS,
    "privilege_status": {
        "privileged", "not_privileged", "potentially_privileged", "unknown"
    },
    "signature_reference_provenance": {
        "known_originating_copy", "certified_copy", "ordinary_copy", "unknown"
    },
    "signer_attribution_status": {
        "independently_corroborated",
        "not_independently_established",
        "disputed",
        "unknown",
    },
    "signature_visual_comparison_result": {
        "similar", "different", "inconclusive", "not_assessed"
    },
}
SHA256_RE = re.compile(r"^[0-9a-fA-F]{64}$")


def _clean(value: Any) -> str:
    """Normalize categorical values by case and whitespace."""
    if value is None:
        return ""
    return " ".join(str(value).strip().casefold().split())


def _normalize_field(field: str, value: Any) -> str:
    """Normalize whitespace; preserve case for source text, quotes and critical values."""
    if value is None:
        return ""
    if field in BOOLEAN_FIELDS:
        # Treat the accepted boolean spellings as the same semantic value.
        # Otherwise, e.g. "yes" vs "true" would create a false disagreement.
        boolean_aliases = {
            "yes": "yes", "true": "yes", "1": "yes",
            "no": "no", "false": "no", "0": "no",
            "unknown": "unknown",
        }
        normalized_boolean = _clean(value)
        return boolean_aliases.get(normalized_boolean, normalized_boolean)
    normalized = " ".join(str(value).strip().split())
    return normalized.casefold() if field in CATEGORICAL_FIELDS else normalized


def _cohen_kappa(pairs: list[tuple[str, str]]) -> float | None:
    """Return unweighted Cohen's kappa for two annotators, or None if undefined."""
    if not pairs:
        return None
    total = len(pairs)
    observed = sum(left == right for left, right in pairs) / total
    left_counts = Counter(left for left, _ in pairs)
    right_counts = Counter(right for _, right in pairs)
    labels = set(left_counts) | set(right_counts)
    expected = sum(
        (left_counts[label] / total) * (right_counts[label] / total)
        for label in labels
    )
    if expected == 1:
        # Expected agreement of 1 leaves the kappa denominator at zero.
        # Report it as undefined even when raw agreement is perfect.
        return None
    return round((observed - expected) / (1 - expected), 4)


def _field_agreement(pairs: list[tuple[str, str]], categorical: bool) -> dict[str, Any]:
    agreements = sum(left == right for left, right in pairs)
    total = len(pairs)
    result: dict[str, Any] = {
        "paired_annotations": total,
        "exact_agreements": agreements,
        "exact_agreement_rate": round(agreements / total, 4) if total else None,
    }
    if categorical:
        result["cohen_kappa"] = _cohen_kappa(pairs)
    return result


def evaluate_rows(rows: list[dict[str, str]]) -> dict[str, Any]:
    """Validate annotation completeness and calculate field-level agreement."""
    if not rows:
        raise ValueError("annotation CSV contains no data rows")

    study_ids: set[str] = set()
    annotation_versions: set[str] = set()
    unit_ids: set[str] = set()
    document_hashes: dict[tuple[str, str], str] = {}
    pairs_by_field: dict[str, list[tuple[str, str]]] = {
        field: [] for field in FIELD_MAP
    }
    one_sided_by_field: Counter[str] = Counter()
    disagreement_count = 0
    adjudication_rows = 0
    exposure_units: set[str] = set()
    annotator_pairs: set[tuple[str, str]] = set()

    for row_number, row in enumerate(rows, start=2):
        def required(name: str) -> str:
            value = str(row.get(name) or "").strip()
            if not value:
                raise ValueError(f"row {row_number}: missing required field {name}")
            return value

        study_id = required("study_id")
        matter_id = required("matter_id")
        document_id = required("document_id")
        document_version = required("document_version")
        unit_id = required("evaluation_unit_id")
        unit_type = required("evaluation_unit_type").casefold()
        digest = required("document_sha256").lower()
        page_text = required("page_number")
        annotator_1 = required("annotator_1_id")
        annotator_2 = required("annotator_2_id")
        annotation_version = required("annotation_version")
        annotation_versions.add(annotation_version)
        if len(annotation_versions) > 1:
            raise ValueError("one CSV must use a single annotation_version")

        if not SHA256_RE.fullmatch(digest):
            raise ValueError(f"row {row_number}: document_sha256 must be 64 hexadecimal characters")
        try:
            page_number = int(page_text)
        except ValueError as error:
            raise ValueError(f"row {row_number}: page_number must be a positive integer") from error
        if page_number < 1:
            raise ValueError(f"row {row_number}: page_number must be a positive integer")
        if unit_type not in EVALUATION_UNIT_TYPES:
            allowed = ", ".join(sorted(EVALUATION_UNIT_TYPES))
            raise ValueError(f"row {row_number}: invalid evaluation_unit_type; expected one of {allowed}")
        for field in REQUIRED_FIELDS_BY_UNIT_TYPE[unit_type]:
            for annotator_number in (1, 2):
                column = f"annotator_{annotator_number}_{field}"
                if not str(row.get(column) or "").strip():
                    raise ValueError(
                        f"row {row_number}: {unit_type} units require {column}"
                    )
        if annotator_1 == annotator_2:
            raise ValueError(f"row {row_number}: annotator_1_id and annotator_2_id must identify different people")

        study_ids.add(study_id)
        if len(study_ids) > 1:
            raise ValueError("one CSV may contain annotations for only one study_id")
        if unit_id in unit_ids:
            raise ValueError(f"row {row_number}: duplicate evaluation_unit_id {unit_id!r}")
        unit_ids.add(unit_id)

        hash_key = (matter_id, document_id, document_version)
        previous_hash = document_hashes.setdefault(hash_key, digest)
        if previous_hash != digest:
            raise ValueError(
                f"row {row_number}: document_sha256 changed for matter {matter_id!r}, document {document_id!r}, version {document_version!r}"
            )

        # Keep annotator positions stable; swapping columns between rows changes
        # which human's labels are being compared.
        annotator_pairs.add((annotator_1, annotator_2))
        if len(annotator_pairs) > 1:
            raise ValueError(
                "one CSV must use the same two annotators for every evaluation unit; "
                "split the study by annotator pair"
            )
        adjudicator = str(row.get("adjudicator_id") or "").strip()
        rationale = str(row.get("adjudication_rationale") or "").strip()
        row_has_adjudicated_value = any(
            str(row.get(adjudicated_column) or "").strip()
            for adjudicated_column in FIELD_MAP.values()
        )
        row_has_difference = False

        for field, adjudicated_column in FIELD_MAP.items():
            left = _normalize_field(field, row.get(f"annotator_1_{field}"))
            right = _normalize_field(field, row.get(f"annotator_2_{field}"))
            left_raw = str(row.get(f"annotator_1_{field}") or "").strip()
            right_raw = str(row.get(f"annotator_2_{field}") or "").strip()

            if field in CONTROLLED_LABELS:
                for number, value in (
                    (1, row.get(f"annotator_1_{field}")),
                    (2, row.get(f"annotator_2_{field}")),
                    ("adjudicated", row.get(adjudicated_column)),
                ):
                    label = _clean(value)
                    if label and label not in CONTROLLED_LABELS[field]:
                        raise ValueError(
                            f"row {row_number}: invalid {field} label for {number}: {label!r}"
                        )
            if field in BOOLEAN_FIELDS:
                for number, value in ((1, left_raw), (2, right_raw)):
                    normalized_value = _clean(value)
                    if normalized_value and normalized_value not in BOOLEAN_VALUES:
                        raise ValueError(
                            f"row {row_number}: invalid {field} value for annotator_{number}: {value!r}"
                        )
                adjudicated_value = _clean(row.get(adjudicated_column))
                if adjudicated_value and adjudicated_value not in BOOLEAN_VALUES:
                    raise ValueError(
                        f"row {row_number}: invalid adjudicated {field} value {adjudicated_value!r}"
                    )

            if left_raw and right_raw:
                pairs_by_field[field].append((left, right))
            if bool(left_raw) != bool(right_raw):
                one_sided_by_field[field] += 1
                row_has_difference = True
            elif left_raw and right_raw and left != right:
                row_has_difference = True

        exposure_values = (
            _clean(row.get("annotator_1_restricted_exposure")),
            _clean(row.get("annotator_2_restricted_exposure")),
            _clean(row.get("adjudicated_restricted_exposure")),
        )
        if any(value in POSITIVE_EXPOSURE_VALUES for value in exposure_values):
            exposure_units.add(unit_id)

        if row_has_difference:
            disagreement_count += 1
            if not adjudicator:
                raise ValueError(
                    f"row {row_number}: disagreements require adjudicator_id"
                )
            if adjudicator in (annotator_1, annotator_2):
                raise ValueError(
                    f"row {row_number}: adjudicator_id must be different from both annotators"
                )
            if not rationale:
                raise ValueError(
                    f"row {row_number}: disagreements require adjudication_rationale"
                )
            for field, adjudicated_column in FIELD_MAP.items():
                left_raw = str(row.get(f"annotator_1_{field}") or "").strip()
                right_raw = str(row.get(f"annotator_2_{field}") or "").strip()
                differs = bool(left_raw) != bool(right_raw) or (
                    left_raw and right_raw
                    and _normalize_field(field, left_raw) != _normalize_field(field, right_raw)
                )
                if differs and not str(row.get(adjudicated_column) or "").strip():
                    raise ValueError(
                        f"row {row_number}: disagreement for {field} requires {adjudicated_column}"
                    )

        if adjudicator or rationale or row_has_adjudicated_value:
            if not adjudicator or not rationale:
                raise ValueError(
                    f"row {row_number}: adjudication fields require both adjudicator_id and adjudication_rationale"
                )
            if adjudicator in (annotator_1, annotator_2):
                raise ValueError(
                    f"row {row_number}: adjudicator_id must be different from both annotators"
                )
            adjudication_rows += 1

    field_metrics = {
        field: _field_agreement(pairs, field in CATEGORICAL_FIELDS)
        for field, pairs in pairs_by_field.items()
    }
    field_metrics_with_coverage = {}
    for field, metrics in field_metrics.items():
        field_metrics_with_coverage[field] = {
            **metrics,
            "one_sided_rows": one_sided_by_field[field],
        }

    return {
        "scope": "independent_annotation_quality_control",
        "warning": (
            "This report checks annotation structure and inter-annotator agreement only. "
            "It does not establish ground-truth correctness, live-model accuracy, "
            "source authenticity, semantic support, or legal/forensic validity."
        ),
        "study_id": next(iter(study_ids)),
        "annotation_units": len(rows),
        "document_versions": len(document_hashes),
        "independent_annotator_pairs": [
            {"annotator_1_id": pair[0], "annotator_2_id": pair[1]}
            for pair in sorted(annotator_pairs)
        ],
        "fields": field_metrics_with_coverage,
        "rows_requiring_adjudication": disagreement_count,
        "rows_with_adjudication_record": adjudication_rows,
        "restricted_exposure_flagged_units": len(exposure_units),
        "restricted_exposure_unit_ids": sorted(exposure_units),
    }


def evaluate_csv(path: Path) -> dict[str, Any]:
    """Read and evaluate a UTF-8 CSV annotation file."""
    try:
        with path.open("r", encoding="utf-8-sig", newline="") as handle:
            reader = csv.DictReader(handle)
            if reader.fieldnames is None:
                raise ValueError("annotation CSV has no header")
            duplicate_headers = sorted(
                name for name, count in Counter(reader.fieldnames).items() if count > 1
            )
            if duplicate_headers:
                raise ValueError(
                    "annotation CSV has duplicate header names: "
                    + ", ".join(duplicate_headers)
                )
            missing_columns = sorted(set(REQUIRED_COLUMNS) - set(reader.fieldnames))
            required_annotation_columns = {
                f"annotator_{number}_{field}"
                for number in (1, 2)
                for field in FIELD_MAP
            }
            required_annotation_columns.update(FIELD_MAP.values())
            required_annotation_columns.update({"adjudicator_id", "adjudication_rationale"})
            missing_columns.extend(sorted(required_annotation_columns - set(reader.fieldnames)))
            if missing_columns:
                raise ValueError(
                    "annotation CSV is missing required columns: "
                    + ", ".join(sorted(set(missing_columns)))
                )
            rows = list(reader)
            for row_number, row in enumerate(rows, start=2):
                if None in row:
                    raise ValueError(
                        f"row {row_number}: contains more values than the CSV header"
                    )
                missing_values = [name for name, value in row.items() if value is None]
                if missing_values:
                    raise ValueError(
                        f"row {row_number}: has fewer values than the CSV header for: "
                        + ", ".join(missing_values)
                    )
    except OSError as error:
        raise ValueError(f"cannot read annotation CSV: {error}") from error
    return evaluate_rows(rows)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description=(
            "Validate two-person VeriSight annotations and calculate field-level "
            "agreement. No model/API calls are made."
        )
    )
    parser.add_argument("annotation_csv", type=Path)
    args = parser.parse_args(argv)
    try:
        report = evaluate_csv(args.annotation_csv)
    except (OSError, csv.Error, ValueError) as error:
        print(json.dumps({"valid": False, "error": str(error)}, indent=2), file=sys.stderr)
        return 2
    print(json.dumps({"valid": True, **report}, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
