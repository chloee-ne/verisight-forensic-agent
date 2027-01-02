"""S3-compatible WORM audit log uploader for Nebius AI Cloud Object Storage.

Seals HMAC-chained audit logs and RunReport JSON artifacts into a Nebius Object Storage
bucket (e.g. https://storage.eu-north1.nebius.cloud) using boto3 with optional
Object Lock COMPLIANCE retention and SHA-256 content integrity checks.
"""

from __future__ import annotations

import base64
import datetime
import hashlib
import os
from pathlib import Path
from typing import Any

import boto3

DEFAULT_NEBIUS_S3_ENDPOINT = "https://storage.eu-north1.nebius.cloud"
DEFAULT_NEBIUS_REGION = "eu-north1"


def make_nebius_s3_client(
    *,
    endpoint_url: str | None = None,
    region_name: str | None = None,
    access_key_id: str | None = None,
    secret_access_key: str | None = None,
) -> Any:
    return boto3.client(
        "s3",
        endpoint_url=(endpoint_url or os.environ.get("NEBIUS_S3_ENDPOINT") or DEFAULT_NEBIUS_S3_ENDPOINT).strip(),
        region_name=(region_name or os.environ.get("NEBIUS_S3_REGION") or DEFAULT_NEBIUS_REGION).strip(),
        aws_access_key_id=(access_key_id or os.environ.get("NEBIUS_S3_ACCESS_KEY_ID") or "").strip() or None,
        aws_secret_access_key=(secret_access_key or os.environ.get("NEBIUS_S3_SECRET_ACCESS_KEY") or "").strip() or None,
    )


def upload_sealed_audit_artifact(
    file_path: Path,
    *,
    bucket: str,
    object_key: str,
    s3_client: Any | None = None,
    retention_days: int = 365,
    enable_object_lock: bool = True,
) -> dict[str, Any]:
    """Upload an audit file to Nebius Object Storage with SHA-256 digest and WORM headers."""
    path = Path(file_path)
    if not path.is_file():
        raise FileNotFoundError(f"Audit artifact not found: {path}")
    payload = path.read_bytes()
    sha256_hex = hashlib.sha256(payload).hexdigest()
    md5_b64 = base64.b64encode(hashlib.md5(payload).digest()).decode("ascii")

    client = s3_client or make_nebius_s3_client()
    put_kwargs: dict[str, Any] = {
        "Bucket": bucket,
        "Key": object_key,
        "Body": payload,
        "ContentType": "application/json" if path.suffix == ".json" else "application/x-ndjson",
        "ContentMD5": md5_b64,
        "Metadata": {
            "verisight-sha256": sha256_hex,
            "verisight-source-file": path.name,
        },
    }
    if enable_object_lock and retention_days > 0:
        retain_until = datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(days=retention_days)
        put_kwargs["ObjectLockMode"] = "COMPLIANCE"
        put_kwargs["ObjectLockRetainUntilDate"] = retain_until

    response = client.put_object(**put_kwargs)
    return {
        "bucket": bucket,
        "key": object_key,
        "sha256": sha256_hex,
        "etag": response.get("ETag", ""),
        "version_id": response.get("VersionId", ""),
        "object_lock_mode": put_kwargs.get("ObjectLockMode"),
    }
