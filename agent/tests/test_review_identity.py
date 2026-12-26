from __future__ import annotations

import argparse
import os
import unittest
from unittest.mock import patch

from agent_kit.identity import VerifiedIdentity
from scripts import review


def args(**values):
    base = {
        "answer": None,
        "accept_preparation": False,
        "confirm_privileged": None,
        "reject_privileged": None,
        "retry_privileged_cleanup": None,
        "delete_provider_file": None,
        "review_provider_retention": None,
        "review_signature_reference": None,
        "approve": False,
        "reject": False,
        "reviewer": "typed-name-is-not-an-identity",
    }
    base.update(values)
    return argparse.Namespace(**base)


class ReviewerAuthorizationTests(unittest.TestCase):
    def setUp(self):
        self.parser = argparse.ArgumentParser()
        self.identity = VerifiedIdentity(
            issuer="https://id.example.test",
            subject="subject-456",
            display_name="Verified Reviewer",
            email="verified@example.test",
            roles=frozenset({"reviewer", "case-admin", "privacy-officer", "legal-counsel", "attorney"}),
        )

    def test_authenticated_reviewer_uses_issuer_and_subject_not_typed_label(self):
        with patch.dict(os.environ, {"REVIEWER_AUTH_REQUIRED": "on"}):
            with patch("scripts.review.authenticate_interactive", return_value=self.identity) as login:
                principal = review._reviewer_id(args(reviewer="forged-name"), self.parser)
        self.assertEqual("https://id.example.test#subject-456", principal)
        login.assert_called_once_with({"case-admin", "legal-counsel", "attorney"})

    def test_answer_request_requires_reviewer_role(self):
        self.assertEqual(
            {"reviewer", "attorney", "case-admin"},
            review._required_roles(args(answer="R1")),
        )

    def test_privilege_decision_requires_privilege_authority(self):
        self.assertEqual(
            {"case-admin", "legal-counsel", "privacy-officer"},
            review._required_roles(args(confirm_privileged="DOC-1")),
        )

    def test_provider_deletion_requires_case_admin_or_privacy_officer(self):
        self.assertEqual(
            {"case-admin", "privacy-officer"},
            review._required_roles(args(delete_provider_file="DOC-1")),
        )

    def test_signature_provenance_review_requires_legal_authority(self):
        self.assertEqual(
            {"case-admin", "legal-counsel"},
            review._required_roles(args(review_signature_reference="REF-1")),
        )

    def test_memo_signoff_requires_legal_authority(self):
        self.assertEqual(
            {"case-admin", "legal-counsel", "attorney"},
            review._required_roles(args(approve=True)),
        )

    def test_preparation_acknowledgement_requires_case_admin_or_attorney(self):
        self.assertEqual(
            {"case-admin", "attorney"},
            review._required_roles(args(accept_preparation=True)),
        )

    def test_typed_reviewer_is_only_accepted_in_explicit_development_mode(self):
        with patch.dict(os.environ, {"REVIEWER_AUTH_REQUIRED": "off"}):
            principal = review._reviewer_id(args(reviewer="local-test-reviewer"), self.parser)
        self.assertEqual("local-development:local-test-reviewer", principal)

    def test_development_mode_without_label_is_rejected(self):
        with patch.dict(os.environ, {"REVIEWER_AUTH_REQUIRED": "off"}):
            with self.assertRaises(SystemExit):
                review._reviewer_id(args(reviewer=""), self.parser)


if __name__ == "__main__":
    unittest.main()
