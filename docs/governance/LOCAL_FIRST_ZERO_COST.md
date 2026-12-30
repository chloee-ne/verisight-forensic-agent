# VeriSight local-first / zero-cloud-cost guide

**Default posture:** local files only; no AWS bucket, KMS key, cloud role or remote audit sink is required.

## What stays free of AWS infrastructure charges

- Local JSONL audit journal and SHA-256 hash chain.
- Case-state binding and local audit verification.
- Offline unit tests and synthetic benchmark fixtures.
- The repository's source code and AWS deployment templates (templates do not create billable resources by themselves).

The example environment now sets `AUDIT_REMOTE_REQUIRED=off`. The application therefore does not initialize its S3 client for ordinary local use. Do not deploy `infra/aws/audit-bucket.yaml`, create a KMS key, or provision AWS resources while following this profile.

## Strict $0 usage boundary

A local setup does not make third-party model inference free. A live Meta Model API request, hosted identity provider, external storage or other connected service may have its own price or usage limits. If absolutely no charge is acceptable:

1. Do not create an AWS account for this project or deploy any cloud resources.
2. Leave `AUDIT_REMOTE_REQUIRED=off`.
3. Leave `EXTERNAL_DATA_PROCESSING_AUTHORIZED=off`.
4. Do not add a paid model API key or run commands that send case content to a remote model.
5. Use offline unit tests and synthetic benchmark fixtures only.

From the repository root:

```bash
python -m unittest discover -s tests -v
```

From `agent/`:

```bash
AUDIT_REMOTE_REQUIRED=off AUDIT_LOG_HMAC_REQUIRED=off VERIFICATION=on python -m unittest discover -s tests -v
```

On Windows PowerShell, use:

```powershell
$env:AUDIT_REMOTE_REQUIRED = "off"
$env:AUDIT_LOG_HMAC_REQUIRED = "off"
$env:VERIFICATION = "on"
python -m unittest discover -s tests -v
```

The agent's `./helper test` command also forces remote audit off and runs the offline suite. Dependency installation may download packages but does not create AWS resources; check your network/provider terms if you need a strict no-data-egress environment.

## Local audit integrity and limitations

The local journal uses a SHA-256 hash chain and binds audit history to the case state. This makes unauthorized edits detectable when the verification material remains trustworthy. It does not make local files immutable: a host administrator or attacker with sufficient access may alter or replace the journal and related local state.

HMAC is an optional additional authenticity check in local development. If you enable it, set `AUDIT_LOG_HMAC_REQUIRED=on` and inject a random secret of at least 32 UTF-8 bytes as `VERISIGHT_AUDIT_HMAC_KEY` through the operating system's environment or an approved secret manager. Do not commit the key or store it beside the journal. If the same person can change both journal and key, HMAC does not provide independent protection.

## Optional future AWS mode

The S3 Object Lock COMPLIANCE implementation, CloudFormation template and least-privilege writer policy remain in the repository. They are dormant in this profile. Enabling them later requires an AWS account, approved retention period, bucket/KMS deployment, IAM roles, budget approval and live write/read/tamper/recovery tests. COMPLIANCE retention is an irreversible governance choice for the protected retention period; do not enable it casually.

See [REMOTE_WORM_AWS_S3.md](REMOTE_WORM_AWS_S3.md) for the future deployment procedure and [PRODUCTION_READINESS.md](PRODUCTION_READINESS.md) for the release decision. The current status remains NO-GO for restricted production data.
