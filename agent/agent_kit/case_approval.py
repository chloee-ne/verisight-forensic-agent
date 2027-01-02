"""Cryptographically signed, case-scoped authorization for external model processing.

The signing key is held outside the application. VeriSight receives only a public
key and a signed approval manifest. A manifest is bound to the case objective,
every document currently in the inbox, provider endpoint, model, and allowed
processing purposes. Any material change invalidates the approval.
"""

from __future__ import annotations

import base64
import hashlib
import json
import os
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import (
    Ed25519PrivateKey,
    Ed25519PublicKey,
)

SCHEMA_VERSION = 1
APPROVAL_RELATIVE_PATH = Path(".verisight") / "processing-approval.json"
REQUEST_RELATIVE_PATH = Path(".verisight") / "processing-approval.request.json"
ALLOWED_PURPOSES = {
    "investigation",
    "resume",
    "document_analysis",
    "signature_screening",
    "verification",
    "branch",
}
DEFAULT_ALLOWED_ROLES = {"case-admin", "privacy-officer", "legal-counsel"}


class CaseApprovalError(PermissionError):
    """Raised when case-scoped authorization is missing, invalid, or stale."""

def nebius_governance_snapshot(provider_name: str, model_name: str) -> dict[str, Any]:
    """Capture Nebius ZDR attestation and effective data-residency region."""
    from .client import NEBIUS_MODEL_REGIONS

    zdr_attested = os.environ.get("NEBIUS_ZDR_ATTESTED", "off").strip().lower() in {"on", "1", "true", "yes"}
    residency = os.environ.get("DATA_RESIDENCY", "").strip().upper() or "ANY"
    dedicated_region = os.environ.get("NEBIUS_DEDICATED_ENDPOINT_REGION", "").strip().lower()
    effective_region = dedicated_region or NEBIUS_MODEL_REGIONS.get(model_name, "unknown")
    return {
        "nebius_zdr_attested": zdr_attested,
        "data_residency": residency,
        "model_processing_region": effective_region,
        "dedicated_endpoint": bool(dedicated_region),
    }


def enforce_nebius_data_residency(provider_name: str, model_name: str) -> dict[str, Any]:
    """Block EU_ONLY confidential matters from hitting US-hosted public serverless endpoints."""
    gov = nebius_governance_snapshot(provider_name, model_name)
    if gov["data_residency"] == "EU_ONLY" and provider_name == "nebius":
        region = gov["model_processing_region"]
        if not region.startswith("eu-"):
            raise CaseApprovalError(
                f"DATA_RESIDENCY=EU_ONLY blocks sending case files to {model_name!r} in region "
                f"{region!r}. Configure a Dedicated Endpoint in eu-north1 "
                "(NEBIUS_DEDICATED_ENDPOINT_REGION=eu-north1) or route to an EU-hosted model."
            )
    return gov



def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _parse_timestamp(value: Any, field: str) -> datetime:
    if not isinstance(value, str) or not value.strip():
        raise CaseApprovalError(f"case approval {field} is missing")
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as error:
        raise CaseApprovalError(f"case approval {field} is not a valid ISO-8601 timestamp") from error
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise CaseApprovalError(f"case approval {field} must include a timezone")
    return parsed.astimezone(timezone.utc)


def canonical_json(value: dict) -> bytes:
    """Stable UTF-8 representation; signatures cover this exact byte sequence."""
    return json.dumps(
        value,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    ).encode("utf-8")


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def approval_path(root: Path) -> Path:
    from .settings import case_dir

    return case_dir(Path(root)) / APPROVAL_RELATIVE_PATH


def request_path(root: Path) -> Path:
    from .settings import case_dir

    return case_dir(Path(root)) / REQUEST_RELATIVE_PATH


def current_case_snapshot(root: Path) -> dict:
    """Snapshot the exact objective, current inbox files, endpoint, and model settings."""
    from . import document_text
    from .settings import case_dir, model, sam_model

    case_root = case_dir(Path(root))
    objective = case_root / "objective.md"
    if not objective.is_file():
        raise CaseApprovalError(f"case objective is missing: {objective}")
    case_id = os.environ.get("CASE_ID", "").strip()
    if not case_id:
        raise CaseApprovalError("CASE_ID must identify the matter before external processing is approved")

    documents = []
    inbox = Path(root) / "workspace/inbox"
    source_folder = case_root / "documents"
    for item in document_text.list_documents(Path(root)):
        source = inbox / item["file"]
        if not source.is_file():
            raise CaseApprovalError(f"case document is missing from the inbox: {item['file']}")
        source_copy = source_folder / item["file"]
        source_sha = _sha256(source_copy) if source_copy.is_file() else None
        inbox_sha = _sha256(source)
        if source_sha is not None and source_sha != inbox_sha:
            raise CaseApprovalError(
                f"source case file and inbox copy differ for {item['file']}; "
                "run the controlled case intake again before requesting approval"
            )
        document_record = {
            "id": item["id"],
            "file": item["file"],
            "modality": item["modality"],
            "sha256": inbox_sha,
            "pages": item["pages"],
            "page_count_verified": item["page_count_verified"],
            "source_sha256": source_sha,
        }
        if item["modality"] == "pdf":
            manifest_path = inbox / "pages" / f"{item['id']}.render.json"
            if manifest_path.is_file():
                manifest = document_text._verified_render_manifest(source)
                if manifest is None:
                    raise CaseApprovalError(
                        f"render manifest or page images are invalid for {item['id']}; "
                        "re-render before requesting case approval"
                    )
                document_record["render_manifest_sha256"] = _sha256(manifest_path)
                document_record["rendered_page_hashes"] = [
                    {
                        "page": page["page"],
                        "sha256": page["sha256"],
                    }
                    for page in manifest["pages"]
                ]
        documents.append(document_record)
    if not documents:
        raise CaseApprovalError("case approval cannot be issued for an empty document inbox")

    from .client import resolve_provider

    preset = resolve_provider()
    base_url = (os.environ.get("MODEL_API_BASE_URL") or preset.base_url).strip().rstrip("/")
    active_model = model()
    snapshot = {
        "schema_version": SCHEMA_VERSION,
        "case_id": case_id,
        "objective_sha256": _sha256(objective),
        "documents": sorted(documents, key=lambda item: (item["id"], item["file"])),
        "provider_base_url": base_url,
        "model": active_model,
        "sam_model": sam_model(),
    }
    if (
        preset.name == "nebius"
        or os.environ.get("NEBIUS_ZDR_ATTESTED", "").strip()
        or os.environ.get("DATA_RESIDENCY", "").strip()
    ):
        snapshot.update(nebius_governance_snapshot(preset.name, active_model))
    return snapshot


def create_approval_request(root: Path, purposes: list[str]) -> dict:
    """Create an unsigned request for a trusted approver; this does not authorize processing."""
    normalized = sorted(set(str(item).strip() for item in purposes if str(item).strip()))
    if not normalized:
        raise CaseApprovalError("at least one requested processing purpose is required")
    unknown = sorted(set(normalized) - ALLOWED_PURPOSES)
    if unknown:
        raise CaseApprovalError(f"unsupported processing purpose(s): {', '.join(unknown)}")
    return {
        **current_case_snapshot(root),
        "request_id": str(uuid.uuid4()),
        "requested_at": _utc_now().isoformat(),
        "purposes": normalized,
    }


def _approved_roles() -> set[str]:
    configured = os.environ.get("CASE_APPROVAL_ALLOWED_ROLES", "").strip()
    return {
        role.strip()
        for role in configured.split(",")
        if role.strip()
    } if configured else set(DEFAULT_ALLOWED_ROLES)


def sign_approval_request(
    request: dict,
    private_key: Ed25519PrivateKey,
    *,
    approver_sub: str,
    approver_name: str,
    approver_role: str,
    approver_issuer: str,
    expires_at: str,
) -> dict:
    """Sign a request with an Ed25519 authority key held outside the repository."""
    purposes = request.get("purposes")
    if (
        not isinstance(purposes, list)
        or not purposes
        or any(not isinstance(item, str) or item not in ALLOWED_PURPOSES for item in purposes)
        or len(set(purposes)) != len(purposes)
    ):
        raise CaseApprovalError("approval request purposes are missing, duplicated, or unsupported")
    for name, value in (
        ("approver subject", approver_sub),
        ("approver display name", approver_name),
        ("approver role", approver_role),
        ("approver issuer", approver_issuer),
    ):
        if not str(value or "").strip():
            raise CaseApprovalError(f"{name} is required")
    if approver_role not in _approved_roles():
        raise CaseApprovalError(
            f"approver role {approver_role!r} is not in CASE_APPROVAL_ALLOWED_ROLES"
        )
    configured_issuer = os.environ.get("CASE_APPROVAL_ISSUER", "").strip()
    if not configured_issuer:
        raise CaseApprovalError("CASE_APPROVAL_ISSUER must name the trusted identity authority")
    if approver_issuer != configured_issuer:
        raise CaseApprovalError("approver issuer does not match CASE_APPROVAL_ISSUER")

    approved_at = _utc_now()
    expiry = _parse_timestamp(expires_at, "expires_at")
    if expiry <= approved_at:
        raise CaseApprovalError("approval expiry must be in the future")
    maximum_days = int(os.environ.get("CASE_APPROVAL_MAX_DAYS", "30"))
    if expiry - approved_at > timedelta(days=maximum_days):
        raise CaseApprovalError(
            f"approval lifetime exceeds CASE_APPROVAL_MAX_DAYS ({maximum_days})"
        )
    payload = dict(request)
    payload["approved_at"] = approved_at.isoformat()
    payload["expires_at"] = expiry.isoformat()
    payload["approver"] = {
        "sub": str(approver_sub).strip(),
        "display_name": str(approver_name).strip(),
        "role": approver_role,
        "issuer": str(approver_issuer).strip(),
    }
    signature = private_key.sign(canonical_json(payload))
    return {
        "payload": payload,
        "signature": base64.urlsafe_b64encode(signature).decode("ascii").rstrip("="),
        "signature_algorithm": "Ed25519",
    }


def _load_public_key() -> Ed25519PublicKey:
    path_value = os.environ.get("CASE_APPROVAL_PUBLIC_KEY_FILE", "").strip()
    if not path_value:
        raise CaseApprovalError(
            "CASE_APPROVAL_PUBLIC_KEY_FILE is not configured; external processing requires "
            "the organization's trusted approval public key"
        )
    path = Path(path_value).expanduser()
    try:
        key = serialization.load_pem_public_key(path.read_bytes())
    except (OSError, ValueError) as error:
        raise CaseApprovalError("could not load CASE_APPROVAL_PUBLIC_KEY_FILE") from error
    if not isinstance(key, Ed25519PublicKey):
        raise CaseApprovalError("case approval public key must be Ed25519")
    return key


def _decode_signature(value: Any) -> bytes:
    if not isinstance(value, str) or not value:
        raise CaseApprovalError("case approval signature is missing")
    try:
        padded = value + "=" * (-len(value) % 4)
        return base64.urlsafe_b64decode(padded.encode("ascii"))
    except (ValueError, UnicodeEncodeError) as error:
        raise CaseApprovalError("case approval signature is malformed") from error


def verify_case_approval(
    root: Path,
    *,
    purpose: str,
    document_ids: list[str] | None = None,
) -> dict:
    """Fail closed unless the signed approval exactly matches the current case state."""
    if purpose not in ALLOWED_PURPOSES:
        raise CaseApprovalError(f"unsupported external processing purpose: {purpose}")
    path = approval_path(Path(root))
    try:
        envelope = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        raise CaseApprovalError(
            f"no valid signed case approval found at {path}; create an approval request "
            "and have an authorized approver sign it before sending case content externally"
        ) from error

    if not isinstance(envelope, dict) or envelope.get("signature_algorithm") != "Ed25519":
        raise CaseApprovalError("case approval envelope is invalid or uses an unsupported signature algorithm")
    payload = envelope.get("payload")
    if not isinstance(payload, dict):
        raise CaseApprovalError("case approval payload is missing or invalid")

    try:
        _load_public_key().verify(_decode_signature(envelope.get("signature")), canonical_json(payload))
    except InvalidSignature as error:
        raise CaseApprovalError("case approval signature is invalid") from error

    from .client import resolve_provider
    from .settings import model as active_model_fn

    enforce_nebius_data_residency(resolve_provider().name, active_model_fn())
    current = current_case_snapshot(Path(root))
    for field, expected in current.items():
        if payload.get(field) != expected:
            raise CaseApprovalError(
                f"case approval is stale or does not match this matter ({field} changed); "
                "create and sign a new approval request"
            )

    purposes = payload.get("purposes")
    if not isinstance(purposes, list) or purpose not in purposes:
        raise CaseApprovalError(f"case approval does not authorize purpose: {purpose}")

    approved_at = _parse_timestamp(payload.get("approved_at"), "approved_at")
    expires_at = _parse_timestamp(payload.get("expires_at"), "expires_at")
    now = _utc_now()
    if approved_at > now + timedelta(minutes=2):
        raise CaseApprovalError("case approval approval time is in the future")
    if expires_at <= now:
        raise CaseApprovalError("case approval has expired; obtain a renewed approval")
    maximum_days = int(os.environ.get("CASE_APPROVAL_MAX_DAYS", "30"))
    if expires_at - approved_at > timedelta(days=maximum_days):
        raise CaseApprovalError("case approval lifetime exceeds the configured maximum")

    approver = payload.get("approver")
    if not isinstance(approver, dict):
        raise CaseApprovalError("case approval approver identity is missing")
    for field in ("sub", "display_name", "role", "issuer"):
        if not isinstance(approver.get(field), str) or not approver[field].strip():
            raise CaseApprovalError(f"case approval approver {field} is missing")
    if approver["role"] not in _approved_roles():
        raise CaseApprovalError("case approval was signed by a role not authorized for case approval")
    configured_issuer = os.environ.get("CASE_APPROVAL_ISSUER", "").strip()
    if not configured_issuer or approver["issuer"] != configured_issuer:
        raise CaseApprovalError("case approval issuer does not match the configured authority")

    if document_ids is not None:
        approved_ids = {item["id"] for item in payload["documents"]}
        missing = sorted(set(document_ids) - approved_ids)
        if missing:
            raise CaseApprovalError(
                "requested document(s) are not covered by the signed case approval: "
                + ", ".join(missing)
            )

    return {
        "case_id": payload["case_id"],
        "approval_id": payload.get("request_id"),
        "approved_at": payload["approved_at"],
        "expires_at": payload["expires_at"],
        "approver": dict(approver),
        "purposes": list(purposes),
        "documents": len(payload["documents"]),
    }


def write_signed_approval(root: Path, envelope: dict) -> Path:
    destination = approval_path(Path(root))
    destination.parent.mkdir(parents=True, exist_ok=True)
    temporary = destination.with_suffix(destination.suffix + ".tmp")
    temporary.write_text(json.dumps(envelope, indent=2, ensure_ascii=False), encoding="utf-8")
    temporary.replace(destination)
    return destination


def load_private_key(path: Path, password: bytes | None = None) -> Ed25519PrivateKey:
    try:
        key = serialization.load_pem_private_key(path.read_bytes(), password=password)
    except (OSError, ValueError, TypeError) as error:
        raise CaseApprovalError("could not load the approval signing key") from error
    if not isinstance(key, Ed25519PrivateKey):
        raise CaseApprovalError("case approval signing key must be Ed25519")
    return key


def generate_keypair(private_path: Path, public_path: Path, password: bytes) -> str:
    """Generate an encrypted offline keypair. Keep the private key in an organization-controlled vault."""
    if not password:
        raise CaseApprovalError("a non-empty passphrase is required to protect the private key")
    if private_path.exists() or public_path.exists():
        raise CaseApprovalError("refusing to overwrite an existing case approval key")
    private_path.parent.mkdir(parents=True, exist_ok=True)
    public_path.parent.mkdir(parents=True, exist_ok=True)
    private_key = Ed25519PrivateKey.generate()
    private_bytes = private_key.private_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PrivateFormat.PKCS8,
        encryption_algorithm=serialization.BestAvailableEncryption(password),
    )
    public_bytes = private_key.public_key().public_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PublicFormat.SubjectPublicKeyInfo,
    )
    private_path.write_bytes(private_bytes)
    public_path.write_bytes(public_bytes)
    try:
        os.chmod(private_path, 0o600)
    except OSError:
        pass
    return str(public_path.resolve())
