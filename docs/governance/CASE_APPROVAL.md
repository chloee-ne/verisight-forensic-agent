# Case-scoped external processing approval

**Status:** cryptographic approval control and OIDC-authenticated signing are implemented for the local CLI; the real organizational IdP still requires configuration and integration testing. The current dependency baseline requires `cryptography>=50.0.0,<51` to include the security fixes found by the 2026-12-26 dependency audit.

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
      --valid-days 7

The private-key passphrase is prompted interactively. With REVIEWER_AUTH_REQUIRED=on (the default), the command launches an OIDC Authorization Code + PKCE login. The verified ID token supplies the subject, display name, issuer, and mapped role; the command requires case-admin, privacy-officer, or legal-counsel. CASE_APPROVAL_ISSUER must match OIDC_ISSUER_URL. The signed approval is written to the case approval path.

Configure the OIDC client and role mapping as described in [REVIEWER_AUTH.md](REVIEWER_AUTH.md).

Verify it:

    ./helper approval-verify

Then set the separate global external-processing switch only after the organization's provider/disclosure review is complete:

    EXTERNAL_DATA_PROCESSING_AUTHORIZED=on

## Identity and approval boundaries

The signing CLI now performs OIDC Authorization Code + PKCE authentication when REVIEWER_AUTH_REQUIRED=on. The subject, display name, issuer, and role are derived from a cryptographically verified ID token and the configured group-to-role mapping; they are not typed into the signing command. The Ed25519 signature then binds those verified claims to the exact case and document snapshot.

This provides authenticated identity for the local CLI workflow, but it is not a centrally hosted multi-user application. The organization must configure its real OIDC client, issuer, group claims, MFA policy, and key custody. Separation-of-duties enforcement, case assignment, revocation/session management, and tamper-evident audit storage remain separate deployment controls. See [REVIEWER_AUTH.md](REVIEWER_AUTH.md).

In local development only, REVIEWER_AUTH_REQUIRED=off permits manually supplied identity labels. Never use that mode for production or real customer data.

## Development and tests

Offline unit tests may set CASE_APPROVAL_REQUIRED=off only inside isolated temporary fake-model fixtures. Production must leave it on. Tests cover valid signatures, invalid signatures, expired approvals, invalid roles, unapproved purposes, unknown document IDs, changed objectives, changed documents, additional documents, and provider changes.

A signed approval only authorizes the listed processing purposes for the exact state captured in its payload. It is not a legal opinion or evidence that the client/provider contract permits disclosure.
