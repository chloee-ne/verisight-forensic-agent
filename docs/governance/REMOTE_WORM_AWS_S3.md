# AWS S3 Object Lock remote audit storage

**Reference implementation:** Amazon S3 general-purpose bucket + Versioning + Object Lock COMPLIANCE + SSE-KMS.  
**Implementation status:** code, CloudFormation template, least-privilege writer policy and mocked tests are in this release branch. No AWS account, bucket, KMS key, IAM role or real-cloud write test has been provisioned by this repository change.

## 1. What is stored remotely

Each audit event is uploaded as its own deterministic object:

```text
s3://AUDIT_S3_BUCKET/AUDIT_S3_PREFIX/cases/<SHA256(run_id)>/events/<20-digit-sequence>.json
```

The object contains only the audit envelope: sequence, previous hash, actor identifier, action, timestamp, detail digest, case-state digest, event hash and optional HMAC. It does **not** contain source documents, extracted text, evidence quotes, memo contents or model prompts.

Every event is uploaded with:
- Object Lock mode `COMPLIANCE`.
- A retain-until date calculated from the S3 object creation time and the configured retention duration.
- SSE-KMS using the configured full customer-managed KMS key ARN.
- S3 conditional create (`If-None-Match: *`) so an existing event key cannot silently receive a new current version; the bucket policy rejects audit-prefix PUTs if the header is missing or differs from `*`.
- A deterministic sequence key and event-hash metadata for reconciliation.

The application checks the expected owner and actual AWS region, bucket Versioning, Object Lock and a default COMPLIANCE retention period exactly matching the configured number of days. On opening a case it inventories object versions and delete markers, then verifies every expected remote version's content, hash metadata, COMPLIANCE mode, retention date and KMS key. Remote verification fails closed if an unexpected version, duplicate sequence, delete marker, missing object or mismatched content is found.

Remote acknowledgement happens before the local JSONL journal is appended and before the case snapshot is replaced. If S3 is unavailable or rejects the write, the case write stops. If a process crashes after S3 accepts the immutable object but before the local files are updated, the next run detects the remote/local inventory mismatch and requires controlled recovery; it does not invent or discard an event.

## 2. Deploy the bucket and KMS key

Use [infra/aws/audit-bucket.yaml](../../infra/aws/audit-bucket.yaml). This creates:
- A new S3 bucket with versioning and Object Lock enabled.
- A bucket-level default COMPLIANCE retention period.
- A customer-managed KMS key with automatic key rotation.
- Public-access blocks and bucket-owner-enforced object ownership.
- Default SSE-KMS encryption.
- A bucket policy requiring TLS and the configured KMS key, denying object/version deletion to the application writer role and preventing it from changing bucket security configuration.
- A separate KMS administrator role and an application writer role.

**Retention is intentionally a required deployment parameter without a template default.** The organization must decide the retention period with legal, records-management, privacy and client-contract owners before deployment. S3 Object Lock COMPLIANCE retention is consequential: a protected object version cannot be deleted or have its retention shortened by an account root user before the retain-until date. Object Lock also requires versioning; once enabled, Object Lock cannot be disabled or versioning suspended. Review the intended bucket lifetime, account ownership, key custody, legal holds and backup/recovery strategy before creating it.

Example deployment (replace every placeholder with approved values):

```bash
aws cloudformation deploy \
  --template-file infra/aws/audit-bucket.yaml \
  --stack-name verisight-audit-worm \
  --region us-east-1 \
  --parameter-overrides \
    BucketName=REPLACE_WITH_GLOBALLY_UNIQUE_BUCKET_NAME \
    RetentionDays=REPLACE_WITH_LEGAL_APPROVED_DAYS \
    AuditWriterRoleArn=arn:aws:iam::123456789012:role/REPLACE_WITH_VERISIGHT_RUNTIME_ROLE \
    KeyAdministratorRoleArn=arn:aws:iam::123456789012:role/REPLACE_WITH_SEPARATE_KMS_ADMIN_ROLE
```

The writer role and KMS administrator role must exist before deployment. Use separate roles; do not give the application runtime role KMS key-administration permissions.

Retrieve the stack outputs:

```bash
aws cloudformation describe-stacks \
  --stack-name verisight-audit-worm \
  --region us-east-1 \
  --query 'Stacks[0].Outputs'
```

Record `AuditBucketName`, `AuditBucketRegion`, `AuditBucketOwnerAccount`, `AuditKmsKeyArn`, `AuditPrefix` and the retention outputs in the deployment record.

## 3. Attach the application writer policy

Use [infra/aws/audit-writer-policy.template.json](../../infra/aws/audit-writer-policy.template.json). Replace:
- `REPLACE_WITH_AUDIT_BUCKET`
- `REPLACE_WITH_AUDIT_PREFIX` (normally `verisight/audit`)
- `REPLACE_WITH_AUDIT_KMS_KEY_ARN`
- `REPLACE_WITH_REGION`

Attach the rendered policy as an inline policy to the existing application runtime role:

```bash
aws iam put-role-policy \
  --role-name REPLACE_WITH_VERISIGHT_RUNTIME_ROLE_NAME \
  --policy-name VeriSightAuditS3Writer \
  --policy-document file://audit-writer-policy.json
```

The application policy intentionally grants only bucket-location/configuration/version-inventory reads, event-object reads/writes, Object Lock retention on newly written objects, and KMS use through S3. It does not grant object deletion, retention bypass, bucket policy changes, lifecycle changes, versioning changes, KMS key rotation or KMS key deletion.

The S3 bucket policy explicitly denies object and version deletion to the application writer role; the writer's identity policy also omits those permissions. S3 COMPLIANCE retention prevents deletion of each protected version by any principal, including the account root user, before its retain-until date. After expiry, an authorized records administrator may dispose of data only under the approved retention/privacy policy. The KMS key policy blocks key disablement and scheduled deletion until a security administrator intentionally changes the key policy through a controlled change. Keep cloud administration and change events monitored by a separate security function.

## 4. Configure VeriSight

Set these variables in the runtime environment or a protected secret/configuration manager. Do not commit real values or cloud credentials. Remote audit mode also requires HMAC to be enabled; the application fails closed if `AUDIT_REMOTE_REQUIRED=on` and `AUDIT_LOG_HMAC_REQUIRED=off`.

```dotenv
AUDIT_LOG_HMAC_REQUIRED=on
VERISIGHT_AUDIT_HMAC_KEY=<32-or-more-random-bytes-from-secret-manager>
AUDIT_REMOTE_REQUIRED=on
AUDIT_S3_BUCKET=<AuditBucketName-output>
AUDIT_S3_REGION=<AuditBucketRegion-output>
AUDIT_S3_PREFIX=verisight/audit
AUDIT_S3_EXPECTED_BUCKET_OWNER=<AuditBucketOwnerAccount-output>
AUDIT_S3_KMS_KEY_ARN=<AuditKmsKeyArn-output>
AUDIT_S3_RETENTION_DAYS=<RetentionDays-used-at-stack-deployment>
```

AWS credentials are not accepted from application-specific static key variables. Boto3 uses the standard AWS credential provider chain: prefer an attached EC2/ECS/EKS/Lambda IAM role in production, or an approved IAM Identity Center/assume-role profile for local operations. Set `AWS_PROFILE` only in an approved local development environment. Never commit access keys, session tokens or the HMAC secret.

The runtime checks the bucket owner, actual bucket region, region-compatible KMS ARN, Versioning, Object Lock and exact default COMPLIANCE retention when a case is opened. A wrong account, missing permission, wrong KMS key, missing HMAC secret, unavailable S3 endpoint or changed bucket retention configuration blocks the case write.

## 5. Verify an existing case

After the first authenticated case operation, run:

```bash
./helper audit-verify RUN_ID
```

A successful remote result includes:
- `remote_backend: aws_s3_object_lock`
- `remote_bucket`
- `remote_retention_mode: COMPLIANCE`
- `remote_retention_days`
- `remote_verified_event_count`
- `remote_kms_encrypted: true`
- `external_worm_anchor: true`

The command downloads and verifies the expected immutable event versions against the local journal. It does not merely check that the bucket exists. The ordinary case workflow repeats remote chain verification when the case is opened, then uses the verified head for additional events in that process.

For a new test case, confirm the object properties using the AWS console or:

```bash
aws s3api list-object-versions \
  --bucket <AuditBucketName> \
  --prefix verisight/audit/cases/<SHA256_RUN_ID>/events/ \
  --expected-bucket-owner <AWS_ACCOUNT_ID>
```

Use `head-object` with the exact returned VersionId to inspect `ObjectLockMode`, `ObjectLockRetainUntilDate`, `ServerSideEncryption` and `SSEKMSKeyId`.

## 6. Operational and security boundaries

This is a real S3 Object Lock integration in code, but it becomes active only after an organization deploys the AWS resources and configures an authorized runtime identity. The current repository change has not performed a cloud deployment, live S3 PUT, KMS integration test, bucket policy review or recovery exercise.

Important residual work:
1. Provision and security-review the bucket/key in the organization's AWS account; preferably place audit storage in a separate security-controlled account from the application runtime.
2. Configure CloudTrail management events and S3 data events to an independently administered log destination. Do not configure this Object Lock bucket as an S3 server-access-log destination.
3. Alert on failed audit writes, S3/Object Lock/KMS policy changes, KMS key state changes, unexpected object versions/delete markers, AWS account compromise and retention-policy exceptions.
4. Test backup and recovery, including a process crash between remote write, local journal append and case snapshot replacement.
5. Test access revocation, key rotation procedures, cross-account recovery and restore to a clean host. This version deliberately does not implement transparent key rotation or alternate-key verification.
6. Define case closure, retention expiry, legal hold, privacy deletion and records-disposition procedures with legal and privacy owners. COMPLIANCE mode may keep audit metadata after a case is closed; do not assume deleting local files erases the remote record.
7. Independently review CloudFormation, KMS key policy, bucket policy, IAM, data residency, threat model and operational controls.

S3 Object Lock protects individual object versions during their configured retention period. It does not stop a compromised application role from writing misleading new events, stop an attacker from disabling the application, or protect the AWS account itself from every administrative risk. The writer role is intentionally unable to delete or alter existing events, while separate administrators manage the bucket and KMS key.

**Release status:** remote WORM backend implemented and testable; cloud resources not yet provisioned. Keep real-client/privileged data **NO-GO** until a named AWS owner deploys this stack, IAM and KMS policies are reviewed, a live write/read/tamper test is retained, recovery is exercised, and an independent security reviewer signs off.

## 7. AWS references

- [S3 Object Lock configuration and versioning prerequisites](https://docs.aws.amazon.com/AmazonS3/latest/userguide/object-lock-configure.html)
- [S3 Object Lock retention modes and WORM behavior](https://docs.aws.amazon.com/AmazonS3/latest/userguide/object-lock.html)
- [S3 conditional writes and If-None-Match](https://docs.aws.amazon.com/AmazonS3/latest/userguide/conditional-writes.html)
- [PutObject API, Object Lock and conditional headers](https://docs.aws.amazon.com/AmazonS3/latest/API/API_PutObject.html)
- [Required permissions for S3 API operations](https://docs.aws.amazon.com/AmazonS3/latest/userguide/using-with-s3-policy-actions.html)
