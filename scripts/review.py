#!/usr/bin/env python3
"""The reviewer's side of the case record (a person, not the agent).

    ./helper review RUN_ID --approve [--notes "..."]
    ./helper review RUN_ID --reject --notes "what to fix"
    ./helper review RUN_ID --answer R1 --notes "reply to the evidence request"
    ./helper review RUN_ID --review-signature-reference REF_DOC --page 2 --signer "Signer Name" --decision confirmed --reviewer "Reviewer Name" --notes "Verified against source register and original signed specimen"
    ./helper review RUN_ID --confirm-privileged DOC_ID --reviewer "Reviewer Name" --notes "Privilege confirmed"
    ./helper review RUN_ID --reject-privileged DOC_ID --reviewer "Reviewer Name" --notes "Privilege designation not supported; re-analysis required"
    ./helper review RUN_ID --retry-privileged-cleanup DOC_ID --reviewer "Reviewer Name"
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

from agent_kit.case_record import CaseError, CaseRecord  # noqa: E402


def main() -> None:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("run_id")
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--approve", action="store_true")
    group.add_argument("--reject", action="store_true")
    group.add_argument("--answer", metavar="REQUEST_ID")
    group.add_argument("--review-signature-reference", metavar="REFERENCE_DOCUMENT_ID")
    group.add_argument("--confirm-privileged", metavar="DOCUMENT_ID")
    group.add_argument("--reject-privileged", metavar="DOCUMENT_ID")
    group.add_argument("--retry-privileged-cleanup", metavar="DOCUMENT_ID")
    group.add_argument("--review-provider-retention", metavar="DOCUMENT_ID")
    parser.add_argument("--page", type=int, help="Reference page for --review-signature-reference")
    parser.add_argument("--signer", help="Signer attributed to the reference specimen")
    parser.add_argument("--reviewer", help="Human reviewer name or unique reviewer ID")
    parser.add_argument(
        "--decision",
        choices=("confirmed", "rejected"),
        help="Human provenance decision for the reference specimen",
    )
    parser.add_argument("--notes", default="")
    args = parser.parse_args()
    if not (ROOT / "workspace/case_records" / f"{args.run_id}.json").is_file():
        parser.error(f"no case record for {args.run_id}")
    case = CaseRecord(ROOT, args.run_id)
    try:
        if args.answer:
            result = case.answer_request(
                args.answer, args.notes or "Answered by reviewer."
            )
        elif args.confirm_privileged or args.reject_privileged:
            if not args.reviewer:
                parser.error("privilege review requires --reviewer")
            decision = "confirmed" if args.confirm_privileged else "rejected"
            document_id = args.confirm_privileged or args.reject_privileged
            if decision == "rejected" and not args.notes:
                parser.error("--reject-privileged requires explanatory --notes")
            result = case.review_privileged(
                document_id, decision, args.notes, args.reviewer
            )
        elif args.retry_privileged_cleanup:
            if not args.reviewer:
                parser.error("cache-purge retry requires --reviewer")
            if not case.flagged(args.retry_privileged_cleanup):
                parser.error(
                    f"{args.retry_privileged_cleanup} has no active privilege flag; "
                    "use --confirm-privileged or --reject-privileged for review"
                )
            result = case.flag_privileged(
                args.retry_privileged_cleanup,
                "operator-requested local cache purge retry",
                args.reviewer,
            )
        elif args.review_provider_retention:
            if not args.reviewer or not args.notes:
                parser.error("--review-provider-retention requires --reviewer and explanatory --notes")
            result = case.review_provider_retention(
                args.review_provider_retention, args.notes, args.reviewer
            )
        elif args.review_signature_reference:
            if args.page is None or not args.signer or not args.decision or not args.reviewer:
                parser.error(
                    "--review-signature-reference requires --page, --signer, "
                    "--decision, and --reviewer"
                )
            result = case.review_signature_reference(
                args.review_signature_reference,
                args.page,
                args.signer,
                args.decision,
                args.notes,
                args.reviewer,
            )
        else:
            if args.page is not None or args.signer or args.decision:
                parser.error("--page, --signer, and --decision are only valid with --review-signature-reference")
            if args.approve or args.reject:
                if not args.reviewer:
                    parser.error("memo approval/rejection requires --reviewer")
            if args.reject and not args.notes:
                parser.error("--reject needs --notes saying what to fix")
            result = case.review_memo(args.approve, args.notes, args.reviewer or "human")
    except CaseError as error:
        parser.error(str(error))
    if (
        args.review_signature_reference
        or args.confirm_privileged
        or args.reject_privileged
        or args.retry_privileged_cleanup
        or args.review_provider_retention
    ):
        print(json.dumps(result, indent=2))
    else:
        print(
            json.dumps(
                {
                    k: result.get(k)
                    for k in ("id", "status", "review", "response")
                    if k in result
                },
                indent=2,
            )
        )
    print(f"Now resume the same run: ./helper run --resume {args.run_id}")


if __name__ == "__main__":
    main()
