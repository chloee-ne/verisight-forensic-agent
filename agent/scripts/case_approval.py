#!/usr/bin/env python3
"""Create and verify signed, case-scoped approvals for external model processing.

The signing private key must be controlled by the organization and kept outside
the application repository. `request` creates a request only;
`sign` requires an authorized approver's signing key.
"""

from __future__ import annotations

import argparse
import getpass
import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from agent_kit import case_approval  # noqa: E402
from agent_kit.identity import (  # noqa: E402
    IdentityError,
    authenticate_interactive,
    reviewer_auth_required,
)


def _read_request(path: Path) -> dict:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        raise case_approval.CaseApprovalError("approval request file is missing or invalid") from error
    if not isinstance(value, dict):
        raise case_approval.CaseApprovalError("approval request must be a JSON object")
    current = case_approval.current_case_snapshot(ROOT)
    for field, expected in current.items():
        if value.get(field) != expected:
            raise case_approval.CaseApprovalError(
                f"approval request is stale ({field} changed); generate a new request"
            )
    return value


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)

    request = commands.add_parser("request", help="create an unsigned case approval request")
    request.add_argument(
        "--purpose",
        action="append",
        choices=sorted(case_approval.ALLOWED_PURPOSES),
        default=None,
        help="repeat for each permitted processing purpose; default: investigation and document_analysis",
    )

    sign = commands.add_parser("sign", help="sign an approval request with the organization's private key")
    sign.add_argument("--request", type=Path, default=None)
    sign.add_argument("--private-key", type=Path, required=True)
    sign.add_argument("--approver-sub", help="development-only subject when OIDC is explicitly disabled")
    sign.add_argument("--approver-name", help="development-only name when OIDC is explicitly disabled")
    sign.add_argument("--approver-role", help="development-only role when OIDC is explicitly disabled")
    sign.add_argument("--approver-issuer", help="development-only issuer when OIDC is explicitly disabled")
    sign.add_argument("--valid-days", type=int, default=7)

    commands.add_parser("verify", help="verify the current signed approval")
    keygen = commands.add_parser("keygen", help="generate an encrypted Ed25519 keypair for controlled setup")
    keygen.add_argument("--private-key", type=Path, required=True)
    keygen.add_argument("--public-key", type=Path, required=True)

    args = parser.parse_args()
    try:
        if args.command == "request":
            purposes = args.purpose or sorted(case_approval.ALLOWED_PURPOSES)
            value = case_approval.create_approval_request(ROOT, purposes)
            destination = case_approval.request_path(ROOT)
            destination.parent.mkdir(parents=True, exist_ok=True)
            destination.write_text(json.dumps(value, indent=2, ensure_ascii=False), encoding="utf-8")
            print(json.dumps({"request": str(destination), "case_id": value["case_id"], "documents": len(value["documents"]), "purposes": value["purposes"]}, indent=2))
        elif args.command == "sign":
            if args.valid_days < 1 or args.valid_days > int(__import__("os").environ.get("CASE_APPROVAL_MAX_DAYS", "30")):
                parser.error("--valid-days must be within CASE_APPROVAL_MAX_DAYS")
            request_path = args.request or case_approval.request_path(ROOT)
            value = _read_request(request_path)
            password = getpass.getpass("Approval private-key passphrase: ").encode("utf-8")
            private_key = case_approval.load_private_key(args.private_key, password=password)
            expiry = (datetime.now(timezone.utc) + timedelta(days=args.valid_days)).isoformat()
            if reviewer_auth_required():
                approver = authenticate_interactive(
                    {"case-admin", "privacy-officer", "legal-counsel"}
                )
                configured_issuer = __import__("os").environ.get(
                    "CASE_APPROVAL_ISSUER", ""
                ).strip()
                if approver.issuer != configured_issuer:
                    raise case_approval.CaseApprovalError(
                        "authenticated OIDC issuer does not match CASE_APPROVAL_ISSUER"
                    )
                approver_role = next(
                    role for role in ("case-admin", "privacy-officer", "legal-counsel")
                    if role in approver.roles
                )
                approver_fields = {
                    "approver_sub": approver.subject,
                    "approver_name": approver.display_name,
                    "approver_role": approver_role,
                    "approver_issuer": approver.issuer,
                }
            else:
                if not all((
                    args.approver_sub, args.approver_name,
                    args.approver_role, args.approver_issuer,
                )):
                    parser.error(
                        "development signing with REVIEWER_AUTH_REQUIRED=off requires "
                        "--approver-sub, --approver-name, --approver-role, and --approver-issuer"
                    )
                approver_fields = {
                    "approver_sub": args.approver_sub,
                    "approver_name": args.approver_name,
                    "approver_role": args.approver_role,
                    "approver_issuer": args.approver_issuer,
                }
            envelope = case_approval.sign_approval_request(
                value,
                private_key,
                **approver_fields,
                expires_at=expiry,
            )
            destination = case_approval.write_signed_approval(ROOT, envelope)
            print(json.dumps({"approval": str(destination), "case_id": value["case_id"], "expires_at": envelope["payload"]["expires_at"], "approver": envelope["payload"]["approver"]}, indent=2))
        elif args.command == "verify":
            result = case_approval.verify_case_approval(ROOT, purpose="investigation")
            print(json.dumps(result, indent=2))
        elif args.command == "keygen":
            first = getpass.getpass("Create approval private-key passphrase: ").encode("utf-8")
            second = getpass.getpass("Confirm passphrase: ").encode("utf-8")
            if not first or first != second:
                parser.error("passphrases must be non-empty and match")
            public_path = case_approval.generate_keypair(
                args.private_key, args.public_key, first
            )
            print(json.dumps({
                "private_key": str(args.private_key.resolve()),
                "public_key_file": public_path,
                "warning": "Store the encrypted private key in an organization-controlled vault. Never commit it.",
            }, indent=2))
    except (case_approval.CaseApprovalError, IdentityError) as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()
