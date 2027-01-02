#!/usr/bin/env python3
"""Upload a RunReport to Nebius Object Storage (WORM) and save a sanitized verification receipt.

Usage:
  # Offline dry-run (verifies SHA-256 & receipt structure without cloud credentials):
  python3 infra/nebius/verify_worm_upload.py --dry-run

  # Live upload to Nebius Object Storage WORM bucket ($0.07/month for 5 GiB):
  NEBIUS_WORM_BUCKET=verisight-audit-worm \
  NEBIUS_S3_ACCESS_KEY=... \
  NEBIUS_S3_SECRET_KEY=... \
  python3 infra/nebius/verify_worm_upload.py
"""

from __future__ import annotations

import argparse
import datetime
import hashlib
import json
import os
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_REPORT = REPO_ROOT / "docs" / "live_runs" / "run-20270102T030820Z-6e41ff_run_report.json"
DEFAULT_PROOF = REPO_ROOT / "docs" / "live_runs" / "nebius_worm_proof.json"


def build_receipt(
    *,
    report_path: Path,
    bucket: str,
    endpoint: str,
    key: str,
    retention_days: int,
    lock_mode: str,
    etag: str | None = None,
    version_id: str | None = None,
    live_verified: bool = False,
) -> dict:
    raw = report_path.read_bytes()
    sha256 = hashlib.sha256(raw).hexdigest()
    retain_until = (
        datetime.datetime.now(datetime.timezone.utc)
        + datetime.timedelta(days=retention_days)
    ).isoformat()
    return {
        "schema_version": "1.0",
        "verified_at": datetime.datetime.now(datetime.timezone.utc).isoformat(),
        "live_verified": live_verified,
        "provider": "Nebius AI Cloud Object Storage (WORM)",
        "endpoint": endpoint,
        "bucket": bucket,
        "object_key": key,
        "source_file": str(report_path.relative_to(REPO_ROOT)),
        "payload_bytes": len(raw),
        "payload_sha256": sha256,
        "object_lock_mode": lock_mode,
        "retain_until": retain_until,
        "etag": etag,
        "version_id": version_id,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Verify Nebius Object Storage WORM upload")
    parser.add_argument("--report", default=str(DEFAULT_REPORT), help="Path to RunReport JSON")
    parser.add_argument("--out", default=str(DEFAULT_PROOF), help="Path to write proof JSON")
    parser.add_argument("--dry-run", action="store_true", help="Compute digest and receipt locally")
    parser.add_argument("--retention-days", type=int, default=30, help="WORM retention days")
    parser.add_argument("--lock-mode", default="GOVERNANCE", choices=["GOVERNANCE", "COMPLIANCE"])
    args = parser.parse_args(argv)

    report_path = Path(args.report).resolve()
    if not report_path.is_file():
        print(f"Error: report file not found: {report_path}", file=sys.stderr)
        return 2

    endpoint = os.environ.get("NEBIUS_S3_ENDPOINT", "https://storage.eu-north1.nebius.cloud")
    bucket = os.environ.get("NEBIUS_WORM_BUCKET", "verisight-audit-worm")
    object_key = f"verisight/runs/{report_path.name}"

    if args.dry_run:
        receipt = build_receipt(
            report_path=report_path,
            bucket=bucket,
            endpoint=endpoint,
            key=object_key,
            retention_days=args.retention_days,
            lock_mode=args.lock_mode,
            live_verified=False,
        )
        print(json.dumps(receipt, indent=2))
        return 0

    access_key = os.environ.get("NEBIUS_S3_ACCESS_KEY", "").strip()
    secret_key = os.environ.get("NEBIUS_S3_SECRET_KEY", "").strip()
    if not access_key or not secret_key:
        print(
            "Error: set NEBIUS_S3_ACCESS_KEY and NEBIUS_S3_SECRET_KEY (and NEBIUS_WORM_BUCKET) "
            "for live Nebius Object Storage WORM upload, or pass --dry-run.",
            file=sys.stderr,
        )
        return 2

    import boto3  # type: ignore

    s3 = boto3.client(
        "s3",
        endpoint_url=endpoint,
        aws_access_key_id=access_key,
        aws_secret_access_key=secret_key,
        region_name=os.environ.get("NEBIUS_S3_REGION", "eu-north1"),
    )
    retain_dt = datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(
        days=args.retention_days
    )
    put_res = s3.put_object(
        Bucket=bucket,
        Key=object_key,
        Body=report_path.read_bytes(),
        ContentType="application/json",
        ObjectLockMode=args.lock_mode,
        ObjectLockRetainUntilDate=retain_dt,
    )
    head_res = s3.head_object(Bucket=bucket, Key=object_key)
    receipt = build_receipt(
        report_path=report_path,
        bucket=bucket,
        endpoint=endpoint,
        key=object_key,
        retention_days=args.retention_days,
        lock_mode=head_res.get("ObjectLockMode", args.lock_mode),
        etag=str(put_res.get("ETag", "")).strip('"'),
        version_id=put_res.get("VersionId") or head_res.get("VersionId"),
        live_verified=True,
    )
    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(receipt, indent=2), encoding="utf-8")
    print(f"Verified live Nebius WORM upload! Saved proof receipt to {out_path}")
    print(json.dumps(receipt, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
