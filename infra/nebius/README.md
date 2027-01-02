# Nebius AI Cloud Object Storage (WORM Audit Sink)

VeriSight AI seals HMAC-chained audit journals and `run_report.json` outputs to **Nebius Object Storage** via its S3-compatible API (`boto3`), pairing **Nebius Token Factory** inference with **Nebius AI Cloud** immutable storage at `< $0.10/month` (Standard storage `$0.0147/GiB-month`).

## Quick Setup
1. Create a bucket in Nebius Console (`eu-north1`) with **Versioning** and **Object Lock (WORM)** enabled.
2. Export credentials in `agent/.env`:
   ```bash
   NEBIUS_S3_ENDPOINT=https://storage.eu-north1.nebius.cloud
   NEBIUS_S3_REGION=eu-north1
   NEBIUS_S3_BUCKET=verisight-audit-worm
   NEBIUS_S3_ACCESS_KEY_ID=<your-access-key>
   NEBIUS_S3_SECRET_ACCESS_KEY=<your-secret-key>
   ```
3. Seal a run's report directly via `infra/nebius/audit_sink_nebius.py`.
