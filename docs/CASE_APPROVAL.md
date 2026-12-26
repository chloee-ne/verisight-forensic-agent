# Case-scoped external processing approval

**Status:** cryptographic approval control implemented; SSO-backed approver authentication is a separate integration milestone. The current dependency baseline requires `cryptography>=50.0.0,<51` to include the security fixes found by the 2026-12-26 dependency audit.

VeriSight now requires two separate conditions before it sends case content to an external model:

1. The operator must explicitly set EXTERNAL_DATA_PROCESSING_AUTHORIZED=on.
2. A current Ed25519-signed approval must match the exact matter, objective, document inventory, provider endpoint, model configuration, and requested processing purpose.

CASE_APPROVAL_REQUIRED defaults to on. Setting it to off is only for isolated development and fake-model tests; it is not an acceptable production configuration.

## What the approval is bound to

The signed payload contains:

- Stable CASE_ID.
- SHA-256 of the case objective.
- Every document currently in workspace/inbox/, including its document ID, filename, modality, and SHA-256.
- Configured Model API base URL, model identifier, and SAM model identifier.
- Explicit purposes such as investigation, resume, document analysis, signature screening, verification, and branch.
- Approver subject, display name, role, issuer, approval time, and expiry.

A changed objective, modified document, newly released document, changed provider/model, expired approval, invalid signature, or unapproved purpose blocks the operation. The gate is checked before the agent starts and again before every model turn; document analysis, signature screening, memo/claim verification and branch flows also check their purpose.

The approval file is stored at:

    CASE_DIR/.verisight/processing-approval.json

The unsigned request is stored at:

    CASE_DIR/.verisight/processing-approval.request.json

## Configure the trusted authority

Set these values in agent/.env:

    CASE_ID=your-stable-matter-id
    CASE_APPROVAL_REQUIRED=on
    CASE_APPROVAL_PUBLIC_KEY_FILE=/secure/path/verisight-approver-public.pem
    CASE_APPROVAL_ISSUER=https://your-organization-identity-provider.example
    CASE_APPROVAL_ALLOWED_ROLES=case-admin,privacy-officer,legal-counsel
    CASE_APPROVAL_MAX_DAYS=30

The issuer must match the configured trusted authority. The public key must be Ed25519. The public key is not secret, but it must be provisioned through a trusted deployment/configuration channel; an attacker who can replace the trust anchor can replace the approver authority.

## Initial key setup

Use a controlled administrator machine. Keep the encrypted private key outside the repository and in an organization-managed secret vault or hardware-backed key store. The local key-generation command is intended for controlled setup/testing, not as a replacement for enterprise key management:

    ./helper approval-keygen --private-key /secure/vault/verisight-approver-private.pem --public-key /secure/config/verisight-approver-public.pem

The command prompts for a passphrase and writes an encrypted PKCS#8 Ed25519 private key. Restrict file and backup access. Never commit either key. Install only the public key into the approved deployment configuration.

## Create and sign an approval

After CASE_ID, provider, model, and case documents are set:

    ./helper approval-request

The request lists the current objective/document hashes, provider, model, and default allowed purposes. A matter approver should inspect the request and the actual source documents before signing.

On the authorized approver's controlled machine:

    ./helper approval-sign \
      --private-key /secure/vault/verisight-approver-private.pem \
      --approver-sub "stable-id-from-identity-system" \
      --approver-name "Approver Display Name" \
      --approver-role case-admin \
      --approver-issuer "https://your-organization-identity-provider.example" \
      --valid-days 7

The private-key passphrase is prompted interactively. The signer must be in CASE_APPROVAL_ALLOWED_ROLES; the issuer must match CASE_APPROVAL_ISSUER. The current approval is written to the case approval path.

Verify it:

    ./helper approval-verify

Then set the separate global external-processing switch only after the organization's provider/disclosure review is complete:

    EXTERNAL_DATA_PROCESSING_AUTHORIZED=on

## Important identity limitation

The Ed25519 signature proves that the approval payload was signed by the holder of the trusted private key. In this milestone, approver.sub, approver.display_name, and approver.role are signed assertions supplied to the signing command. The code does **not yet** log the approver into the identity provider or independently verify those attributes against OIDC/SAML. Protecting the private key and controlling who can invoke the signing workflow are therefore essential. The next identity milestone should issue these claims from a verified OIDC login and enforce role mapping from signed identity-provider claims.

Do not treat this approval signature as a complete SSO, authenticated reviewer, case-level RBAC, or separation-of-duties solution.

## Development and tests

Offline unit tests may set CASE_APPROVAL_REQUIRED=off only inside isolated temporary fake-model fixtures. Production must leave it on. Tests cover valid signatures, invalid signatures, expired approvals, invalid roles, unapproved purposes, unknown document IDs, changed objectives, changed documents, additional documents, and provider changes.

A signed approval only authorizes the listed processing purposes for the exact state captured in its payload. It is not a legal opinion or evidence that the client/provider contract permits disclosure.
