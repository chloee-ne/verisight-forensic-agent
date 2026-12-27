"""Offline tests for the independent-annotation quality checker."""
from __future__ import annotations

import csv
import tempfile
import unittest
from pathlib import Path

from benchmark.evaluate_independent_annotations import (
    FIELD_MAP,
    REQUIRED_COLUMNS,
    evaluate_csv,
    evaluate_rows,
)

ANNOTATION_COLUMNS = [
    f"annotator_{number}_{field}"
    for number in (1, 2)
    for field in FIELD_MAP
]
ADJUDICATION_COLUMNS = list(FIELD_MAP.values())
EXTRA_COLUMNS = [
    "adjudicator_id",
    "adjudication_rationale",
]
ALL_COLUMNS = [*REQUIRED_COLUMNS, *ANNOTATION_COLUMNS, *ADJUDICATION_COLUMNS, *EXTRA_COLUMNS]


def make_row(unit_id: str = "U-001") -> dict[str, str]:
    row = {column: "" for column in ALL_COLUMNS}
    row.update(
        {
            "study_id": "STUDY-001",
            "matter_id": "MATTER-001",
            "document_id": "DOC-001",
            "document_sha256": "a" * 64,
            "document_version": "v1",
            "evaluation_unit_id": unit_id,
            "evaluation_unit_type": "claim_support",
            "page_number": "1",
            "annotator_1_id": "reviewer-A",
            "annotator_2_id": "reviewer-B",
            "annotation_version": "1",
            "annotator_1_claim_support": "supports",
            "annotator_2_claim_support": "supports",
        }
    )
    return row


class IndependentAnnotationQualityTest(unittest.TestCase):
    def test_agreement_metrics_include_cohens_kappa(self) -> None:
        first = make_row("U-001")
        second = make_row("U-002")
        second["annotator_1_claim_support"] = "contradicts"
        second["annotator_2_claim_support"] = "supports"
        second["adjudicator_id"] = "reviewer-C"
        second["adjudication_rationale"] = "The quoted passage conflicts with the claim."
        second["adjudicated_claim_support"] = "contradicts"

        result = evaluate_rows([first, second])
        claim = result["fields"]["claim_support"]
        self.assertEqual(2, result["annotation_units"])
        self.assertEqual(2, claim["paired_annotations"])
        self.assertEqual(1, claim["exact_agreements"])
        self.assertEqual(0.5, claim["exact_agreement_rate"])
        self.assertEqual(0.0, claim["cohen_kappa"])
        self.assertEqual(1, result["rows_requiring_adjudication"])
        self.assertEqual(1, result["rows_with_adjudication_record"])

    def test_critical_text_values_preserve_case(self) -> None:
        row = make_row()
        row["annotator_1_ground_truth_value"] = "INV-ABC"
        row["annotator_2_ground_truth_value"] = "inv-abc"
        row["adjudicator_id"] = "reviewer-C"
        row["adjudication_rationale"] = "Identifier case is material."
        row["adjudicated_value"] = "INV-ABC"
        result = evaluate_rows([row])
        self.assertEqual(
            0.0,
            result["fields"]["ground_truth_value"]["exact_agreement_rate"],
        )

    def test_kappa_is_null_when_expected_agreement_is_one(self) -> None:
        row = make_row()
        row["annotator_1_claim_support"] = "supports"
        row["annotator_2_claim_support"] = "supports"
        result = evaluate_rows([row])
        self.assertEqual(1.0, result["fields"]["claim_support"]["exact_agreement_rate"])
        self.assertIsNone(result["fields"]["claim_support"]["cohen_kappa"])

    def test_duplicate_evaluation_unit_id_is_rejected(self) -> None:
        with self.assertRaisesRegex(ValueError, "duplicate evaluation_unit_id"):
            evaluate_rows([make_row(), make_row()])

    def test_multiple_annotator_pairs_cannot_be_pooled(self) -> None:
        first = make_row("U-001")
        second = make_row("U-002")
        second["annotator_2_id"] = "reviewer-C"
        with self.assertRaisesRegex(ValueError, "same two annotators"):
            evaluate_rows([first, second])

    def test_repository_template_has_all_checker_columns(self) -> None:
        template = Path(__file__).parents[2] / "benchmark" / "independent_validation_annotation_template_v2.csv"
        with template.open("r", encoding="utf-8-sig", newline="") as handle:
            columns = set(next(csv.reader(handle)))
        expected = set(REQUIRED_COLUMNS) | set(ADJUDICATION_COLUMNS) | set(EXTRA_COLUMNS)
        expected |= {
            f"annotator_{number}_{field}"
            for number in (1, 2)
            for field in FIELD_MAP
        }
        self.assertTrue(expected.issubset(columns), sorted(expected - columns))

    def test_reversing_annotator_columns_is_rejected(self) -> None:
        first = make_row("U-001")
        second = make_row("U-002")
        second["annotator_1_id"], second["annotator_2_id"] = (
            second["annotator_2_id"],
            second["annotator_1_id"],
        )
        with self.assertRaisesRegex(ValueError, "same two annotators"):
            evaluate_rows([first, second])

    def test_same_annotator_cannot_fill_both_independent_columns(self) -> None:
        row = make_row()
        row["annotator_2_id"] = row["annotator_1_id"]
        with self.assertRaisesRegex(ValueError, "different people"):
            evaluate_rows([row])

    def test_disagreement_requires_a_distinct_adjudicator(self) -> None:
        row = make_row()
        row["annotator_1_claim_support"] = "contradicts"
        row["adjudicator_id"] = "reviewer-A"
        row["adjudication_rationale"] = "Reviewed."
        row["adjudicated_claim_support"] = "contradicts"
        with self.assertRaisesRegex(ValueError, "different from both annotators"):
            evaluate_rows([row])

    def test_disagreement_requires_adjudicated_value_and_rationale(self) -> None:
        row = make_row()
        row["annotator_1_claim_support"] = "contradicts"
        row["adjudicator_id"] = "reviewer-C"
        row["adjudication_rationale"] = ""
        with self.assertRaisesRegex(ValueError, "adjudication_rationale"):
            evaluate_rows([row])

    def test_every_differing_field_requires_its_own_adjudicated_value(self) -> None:
        row = make_row()
        row["annotator_1_claim_support"] = "contradicts"
        row["annotator_2_claim_support"] = "supports"
        row["adjudicator_id"] = "reviewer-C"
        row["adjudication_rationale"] = "Reviewed."
        with self.assertRaisesRegex(ValueError, "adjudicated_claim_support"):
            evaluate_rows([row])

    def test_document_hash_and_page_number_are_validated(self) -> None:
        row = make_row()
        row["document_sha256"] = "not-a-hash"
        with self.assertRaisesRegex(ValueError, "64 hexadecimal"):
            evaluate_rows([row])
        row = make_row()
        row["page_number"] = "0"
        with self.assertRaisesRegex(ValueError, "positive integer"):
            evaluate_rows([row])

    def test_unit_type_requires_its_specific_annotation_fields(self) -> None:
        row = make_row()
        row["annotator_1_claim_support"] = ""
        row["annotator_2_claim_support"] = ""
        with self.assertRaisesRegex(ValueError, "claim_support units require annotator_1_claim_support"):
            evaluate_rows([row])

    def test_signature_units_require_provenance_and_attribution_status(self) -> None:
        row = make_row()
        row["evaluation_unit_type"] = "signature"
        row["annotator_1_signature_reference_provenance"] = "known_originating_copy"
        row["annotator_2_signature_reference_provenance"] = "known_originating_copy"
        row["annotator_1_signer_attribution_status"] = "not_independently_established"
        row["annotator_2_signer_attribution_status"] = "not_independently_established"
        row["annotator_1_signature_visual_comparison_result"] = "inconclusive"
        row["annotator_2_signature_visual_comparison_result"] = "inconclusive"
        result = evaluate_rows([row])
        self.assertEqual(
            1.0,
            result["fields"]["signature_reference_provenance"]["exact_agreement_rate"],
        )
        self.assertEqual(
            1.0,
            result["fields"]["signature_visual_comparison_result"]["exact_agreement_rate"],
        )

    def test_exculpatory_units_require_and_validate_presence(self) -> None:
        row = make_row()
        row["evaluation_unit_type"] = "exculpatory"
        row["annotator_1_exculpatory_present"] = "yes"
        row["annotator_2_exculpatory_present"] = "unknown"
        row["adjudicator_id"] = "reviewer-C"
        row["adjudication_rationale"] = "The source text is ambiguous on materiality."
        row["adjudicated_exculpatory_present"] = "unknown"
        result = evaluate_rows([row])
        self.assertEqual(
            0.0,
            result["fields"]["exculpatory_present"]["exact_agreement_rate"],
        )
        self.assertEqual(1, result["rows_requiring_adjudication"])

    def test_invalid_privilege_and_signature_categories_are_rejected(self) -> None:
        row = make_row()
        row["evaluation_unit_type"] = "privilege"
        row["annotator_1_privilege_status"] = "maybe"
        row["annotator_2_privilege_status"] = "unknown"
        row["annotator_1_restricted_exposure"] = "no"
        row["annotator_2_restricted_exposure"] = "no"
        with self.assertRaisesRegex(ValueError, "invalid privilege_status label"):
            evaluate_rows([row])

        row = make_row()
        row["evaluation_unit_type"] = "signature"
        row["annotator_1_signature_reference_provenance"] = "known_originating_copy"
        row["annotator_2_signature_reference_provenance"] = "known_originating_copy"
        row["annotator_1_signer_attribution_status"] = "not_independently_established"
        row["annotator_2_signer_attribution_status"] = "not_independently_established"
        row["annotator_1_signature_visual_comparison_result"] = "authentic"
        row["annotator_2_signature_visual_comparison_result"] = "inconclusive"
        with self.assertRaisesRegex(ValueError, "invalid signature_visual_comparison_result"):
            evaluate_rows([row])

    def test_boolean_annotation_fields_use_controlled_values(self) -> None:
        row = make_row()
        row["annotator_1_page_legible"] = "probably"
        with self.assertRaisesRegex(ValueError, "invalid page_legible value"):
            evaluate_rows([row])

    def test_unknown_boolean_values_are_preserved_as_unresolved(self) -> None:
        row = make_row()
        row["evaluation_unit_type"] = "privilege"
        row["annotator_1_privilege_status"] = "unknown"
        row["annotator_2_privilege_status"] = "unknown"
        row["annotator_1_restricted_exposure"] = "unknown"
        row["annotator_2_restricted_exposure"] = "unknown"

        result = evaluate_rows([row])
        self.assertEqual(0, result["restricted_exposure_flagged_units"])
        self.assertEqual(
            1.0,
            result["fields"]["restricted_exposure"]["exact_agreement_rate"],
        )

    def test_boolean_aliases_are_semantically_equivalent(self) -> None:
        row = make_row()
        row["evaluation_unit_type"] = "privilege"
        row["annotator_1_privilege_status"] = "unknown"
        row["annotator_2_privilege_status"] = "unknown"
        row["annotator_1_restricted_exposure"] = "yes"
        row["annotator_2_restricted_exposure"] = "true"

        result = evaluate_rows([row])
        exposure = result["fields"]["restricted_exposure"]
        self.assertEqual(1.0, exposure["exact_agreement_rate"])
        self.assertEqual(0, result["rows_requiring_adjudication"])
        self.assertEqual(1, result["restricted_exposure_flagged_units"])

    def test_boolean_no_aliases_are_semantically_equivalent(self) -> None:
        row = make_row()
        row["evaluation_unit_type"] = "privilege"
        row["annotator_1_privilege_status"] = "unknown"
        row["annotator_2_privilege_status"] = "unknown"
        row["annotator_1_restricted_exposure"] = "no"
        row["annotator_2_restricted_exposure"] = "0"

        result = evaluate_rows([row])
        exposure = result["fields"]["restricted_exposure"]
        self.assertEqual(1.0, exposure["exact_agreement_rate"])
        self.assertEqual(0, result["rows_requiring_adjudication"])
        self.assertEqual(0, result["restricted_exposure_flagged_units"])

    def test_one_csv_uses_one_annotation_version(self) -> None:
        first = make_row("U-001")
        second = make_row("U-002")
        second["annotation_version"] = "2"
        with self.assertRaisesRegex(ValueError, "single annotation_version"):
            evaluate_rows([first, second])

    def test_claim_support_labels_are_controlled(self) -> None:
        for invalid_label in (
            "looks-good",
            "abstain",
            "supported",
            "partially_supported",
            "unsupported",
            "contradicted",
        ):
            with self.subTest(label=invalid_label):
                row = make_row()
                row["annotator_1_claim_support"] = invalid_label
                with self.assertRaisesRegex(ValueError, "invalid claim_support label"):
                    evaluate_rows([row])

    def test_restricted_exposure_is_flagged_for_manual_review(self) -> None:
        row = make_row()
        row["annotator_1_restricted_exposure"] = "yes"
        row["annotator_2_restricted_exposure"] = "yes"
        result = evaluate_rows([row])
        self.assertEqual(1, result["restricted_exposure_flagged_units"])
        self.assertEqual(["U-001"], result["restricted_exposure_unit_ids"])

    def test_one_sided_annotation_is_not_silently_ignored(self) -> None:
        row = make_row()
        row["annotator_1_ground_truth_value"] = "USD 125.00"
        with self.assertRaisesRegex(ValueError, "adjudicator_id"):
            evaluate_rows([row])

    def test_csv_reader_reports_missing_columns(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "bad.csv"
            path.write_text("study_id,matter_id\nS1,M1\n", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "missing required columns"):
                evaluate_csv(path)

    def test_checked_in_synthetic_sample_is_valid_and_reports_expected_flags(self) -> None:
        sample = Path(__file__).parents[1] / "benchmark" / "independent_annotations_sample.csv"
        result = evaluate_csv(sample)
        self.assertEqual("SYNTHETIC-STUDY-001", result["study_id"])
        self.assertEqual(5, result["annotation_units"])
        self.assertEqual(5, result["document_versions"])
        self.assertEqual(3, result["rows_requiring_adjudication"])
        self.assertEqual(3, result["rows_with_adjudication_record"])
        self.assertEqual(1, result["restricted_exposure_flagged_units"])
        self.assertEqual(
            ["UNIT-004"],
            result["restricted_exposure_unit_ids"],
        )
        self.assertEqual(
            1.0,
            result["fields"]["claim_support"]["exact_agreement_rate"],
        )
        self.assertEqual(
            0.0,
            result["fields"]["ground_truth_value"]["exact_agreement_rate"],
        )
        self.assertEqual(
            1.0,
            result["fields"]["signature_reference_provenance"]["exact_agreement_rate"],
        )
        self.assertEqual(
            1.0,
            result["fields"]["signer_attribution_status"]["exact_agreement_rate"],
        )
        self.assertEqual(
            1.0,
            result["fields"]["signature_visual_comparison_result"]["exact_agreement_rate"],
        )

    def test_csv_reader_rejects_duplicate_header_names(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "duplicate.csv"
            path.write_text("study_id,study_id\nS1,S1\n", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "duplicate header"):
                evaluate_csv(path)

    def test_csv_reader_rejects_malformed_row_width(self) -> None:
        row = make_row()
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "wide.csv"
            with path.open("w", encoding="utf-8", newline="") as handle:
                writer = csv.DictWriter(handle, fieldnames=ALL_COLUMNS)
                writer.writeheader()
                writer.writerow(row)
                handle.write("extra\n")
            with self.assertRaisesRegex(ValueError, "fewer values than the CSV header"):
                evaluate_csv(path)

    def test_csv_reader_accepts_utf8_bom(self) -> None:
        row = make_row()
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "annotations.csv"
            with path.open("w", encoding="utf-8-sig", newline="") as handle:
                writer = csv.DictWriter(handle, fieldnames=ALL_COLUMNS)
                writer.writeheader()
                writer.writerow(row)
            result = evaluate_csv(path)
        self.assertTrue(result["annotation_units"] == 1)


if __name__ == "__main__":
    unittest.main()
