#!/usr/bin/env python3
"""The reviewer's side of the case record (a person, not the agent).

    ./helper review RUN_ID --accept-preparation --notes "Reviewed the complete draft and cited evidence"
    ./helper review RUN_ID --approve --notes "Independent approval notes"
    ./helper review RUN_ID --reject --notes "what to fix"
    ./helper review RUN_ID --answer R1 --notes "reply to the evidence request"
    ./helper review RUN_ID --review-signature-reference REF_DOC --page 2 --signer "Signer Name" --decision confirmed --reviewer "Reviewer Name" (only when REVIEWER_AUTH_REQUIRED=off) --notes "Verified against source register and original signed specimen"
    ./helper review RUN_ID --confirm-privileged DOC_ID --reviewer "Reviewer Name" --notes "Privilege confirmed"
    ./helper review RUN_ID --reject-privileged DOC_ID --reviewer "Reviewer Name" --notes "Privilege designation not supported; re-analysis required"
    ./helper review RUN_ID --retry-privileged-cleanup DOC_ID --reviewer "Reviewer Name"
    ./helper review RUN_ID --delete-provider-file DOC_ID --reviewer "Reviewer Name"
    ./helper review RUN_ID --review-provider-retention DOC_ID --reviewer "Reviewer Name" --notes "Provider retention disposition reviewed"

A signature-reference confirmation is a human action. Confirm only after independently checking the reference document's provenance and signer attribution.
Then resume the same run: ./helper run --resume RUN_ID
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from agent_kit import document_text  # noqa: E402
from agent_kit.case_record import CaseError, CaseRecord  # noqa: E402
from agent_kit.identity import (  # noqa: E402
    IdentityError,
    authenticate_interactive,
    reviewer_auth_required,
)




def _required_roles(args: argparse.Namespace) -> set[str]:
    if getattr(args, "accept_preparation", False):
        return {"case-admin", "attorney"}
    if args.answer:
        return {"reviewer", "attorney", "case-admin"}
    if args.confirm_privileged or args.reject_privileged:
        return {"case-admin", "legal-counsel", "privacy-officer"}
    if args.retry_privileged_cleanup:
        return {"case-admin", "privacy-officer"}
    if args.delete_provider_file or args.review_provider_retention:
        return {"case-admin", "privacy-officer"}
    if args.review_signature_reference:
        return {"case-admin", "legal-counsel"}
    return {"case-admin", "legal-counsel", "attorney"}


def _reviewer_id(args: argparse.Namespace, parser: argparse.ArgumentParser) -> str:
    """Return a stable issuer/subject from verified OIDC claims in production."""
    if reviewer_auth_required():
        try:
            identity = authenticate_interactive(_required_roles(args))
        except IdentityError as error:
            parser.error(str(error))
        return identity.audit_id
    # Explicit local-development escape hatch. Never use for a production deployment.
    label = str(args.reviewer or "").strip()
    if not label:
        parser.error(
            "REVIEWER_AUTH_REQUIRED=off is development-only and requires --reviewer LABEL"
        )
    return "local-development:" + label


def main() -> None:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("run_id")
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument(
        "--accept-preparation",
        action="store_true",
        help="Acknowledge responsibility for a verified memo before a different person approves it",
    )
    group.add_argument("--approve", action="store_true")
    group.add_argument("--reject", action="store_true")
    group.add_argument("--answer", metavar="REQUEST_ID")
    group.add_argument("--review-signature-reference", metavar="REFERENCE_DOCUMENT_ID")
    group.add_argument("--confirm-privileged", metavar="DOCUMENT_ID")
    group.add_argument("--reject-privileged", metavar="DOCUMENT_ID")
    group.add_argument("--retry-privileged-cleanup", metavar="DOCUMENT_ID")
    group.add_argument("--review-provider-retention", metavar="DOCUMENT_ID")
    group.add_argument("--delete-provider-file", metavar="DOCUMENT_ID")
    parser.add_argument("--page", type=int, help="Reference page for --review-signature-reference")
    parser.add_argument("--signer", help="Signer attributed to the reference specimen")
    parser.add_argument(
        "--reviewer",
        help="Development-only audit label when REVIEWER_AUTH_REQUIRED=off; ignored after OIDC login",
    )
    parser.add_argument(
        "--decision",
        choices=("confirmed", "rejected"),
        help="Human provenance decision for the reference specimen",
    )
    parser.add_argument("--notes", default="")
    args = parser.parse_args()
    if not (ROOT / "workspace/case_records" / f"{args.run_id}.json").is_file():
        parser.error(f"no case record for {args.run_id}")
    reviewer = _reviewer_id(args, parser)
    case = CaseRecord(ROOT, args.run_id)
    try:
        if args.accept_preparation:
            if not args.notes:
                parser.error(
                    "--accept-preparation requires notes confirming review of the complete "
                    "draft and its cited evidence"
                )
            result = case.acknowledge_memo_preparation(args.notes, reviewer)
        elif args.answer:
            result = case.answer_request(
                args.answer, args.notes or "Answered by reviewer.", reviewer
            )
        elif args.confirm_privileged or args.reject_privileged:
            decision = "confirmed" if args.confirm_privileged else "rejected"
            document_id = args.confirm_privileged or args.reject_privileged
            if decision == "rejected" and not args.notes:
                parser.error("--reject-privileged requires explanatory --notes")
            result = case.review_privileged(
                document_id, decision, args.notes, reviewer
            )
        elif args.retry_privileged_cleanup:
            if not case.flagged(args.retry_privileged_cleanup):
                parser.error(
                    f"{args.retry_privileged_cleanup} has no active privilege flag; "
                    "use --confirm-privileged or --reject-privileged for review"
                )
            result = case.flag_privileged(
                args.retry_privileged_cleanup,
                "operator-requested local cache purge retry",
                reviewer,
            )
        elif args.delete_provider_file:
            if not case.flagged(args.delete_provider_file):
                parser.error(
                    f"{args.delete_provider_file} has no active privilege flag; "
                    "provider deletion is only exposed through the reviewed retention workflow"
                )
            file_id = document_text.provider_file_id(ROOT, args.delete_provider_file)
            if not file_id:
                parser.error(
                    f"no provider Files API upload ID is recorded for {args.delete_provider_file}; "
                    "review other possible external processing manually"
                )
            case.record_provider_file_deletion(
                args.delete_provider_file, file_id, "delete_requested", reviewer
            )
            from agent_kit.client import make_client

            try:
                response = make_client().files.delete(file_id)
            except Exception as error:
                case.record_provider_file_deletion(
                    args.delete_provider_file,
                    file_id,
                    "delete_failed",
                    reviewer,
                    type(error).__name__,
                )
                raise CaseError(
                    "Meta Files API deletion request failed; no remote deletion is claimed. "
                    "Check provider-side file status and retry after resolving the API error."
                ) from None

            confirmed = (
                getattr(response, "deleted", False) is True
                and getattr(response, "id", None) == file_id
            )
            if not confirmed:
                case.record_provider_file_deletion(
                    args.delete_provider_file,
                    file_id,
                    "delete_failed",
                    reviewer,
                    "UnconfirmedProviderResponse",
                )
                raise CaseError(
                    "Meta did not confirm deletion of the exact recorded file ID; "
                    "provider retention review remains blocked."
                )

            try:
                registry_cleared = document_text.clear_provider_file_id(
                    ROOT, args.delete_provider_file, file_id
                )
            except Exception:
                case.record_provider_file_deletion(
                    args.delete_provider_file,
                    file_id,
                    "deleted_from_files_api",
                    reviewer,
                    "LocalRegistryCleanupError",
                )
                raise CaseError(
                    "Meta confirmed deletion from Files API, but the local file registry "
                    "could not be cleared. Do not reprocess this document until the local "
                    "registry has been checked and corrected."
                ) from None

            case.record_provider_file_deletion(
                args.delete_provider_file,
                file_id,
                "deleted_from_files_api",
                reviewer,
                None if registry_cleared else "RegistryReferenceNotCleared",
            )
            if not registry_cleared:
                raise CaseError(
                    "Meta confirmed deletion from Files API, but the local registry no longer "
                    "matched the recorded ID. Inspect the registry before reprocessing."
                )
            result = {
                "document_id": args.delete_provider_file,
                "provider_file_id": file_id,
                "provider_deletion_status": "deleted_from_files_api",
                "complete_provider_erasure_proven": False,
                "note": (
                    "The upload was deleted from Meta Files API. This does not prove deletion "
                    "of inference requests, logs, backups, or other provider-side records."
                ),
            }
        elif args.review_provider_retention:
            if not args.notes:
                parser.error("--review-provider-retention requires explanatory --notes")
            result = case.review_provider_retention(
                args.review_provider_retention, args.notes, reviewer
            )
        elif args.review_signature_reference:
            if args.page is None or not args.signer or not args.decision:
                parser.error(
                    "--review-signature-reference requires --page, --signer, and --decision"
                )
            result = case.review_signature_reference(
                args.review_signature_reference,
                args.page,
                args.signer,
                args.decision,
                args.notes,
                reviewer,
            )
        else:
            if args.page is not None or args.signer or args.decision:
                parser.error("--page, --signer, and --decision are only valid with --review-signature-reference")
            if args.reject and not args.notes:
                parser.error("--reject needs --notes saying what to fix")
            result = case.review_memo(args.approve, args.notes, reviewer or "human")
    except CaseError as error:
        parser.error(str(error))
    if (
        args.accept_preparation
        or args.review_signature_reference
        or args.confirm_privileged
        or args.reject_privileged
        or args.retry_privileged_cleanup
        or args.review_provider_retention
        or args.delete_provider_file
    ):
        print(json.dumps(result, indent=2))
    else:
        print(
            json.dumps(
                {
                    k: result.get(k)
                    for k in ("id", "status", "review", "response", "preparation_review")
                    if k in result
                },
                indent=2,
            )
        )
    print(f"Now resume the same run: ./helper run --resume {args.run_id}")


if __name__ == "__main__":
    main()
