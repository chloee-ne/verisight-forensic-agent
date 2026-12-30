# VeriSight OIDC / MFA / RBAC integration-test plan

**Status:** execution runbook; no organizational IdP has been configured or tested in this repository review.
**Code baseline:** a6586f79b5c4eb6764d6b97ab1785a83058c0a8d (2026-12-26).
**Deployment type:** local operator CLI, not a hosted multi-tenant application.

## 1. Decision boundary

The code implements OIDC Authorization Code + PKCE, signed ID-token validation, issuer/audience/nonce/time checks, group-to-role mapping, and role checks for human review commands. Unit tests use synthetic RSA/EC keys and claims. They do not prove interoperability with a real identity provider, correctness of the organization's group policy, or that MFA is required in the live tenant.

**Important MFA limitation:** the application now supports explicit allow-lists for the signed ID-token acr and amr claims. When reviewer authentication is enabled, at least one of OIDC_REQUIRED_ACR or OIDC_REQUIRED_AMR must be configured; the login fails closed if neither is set, or if the returned token does not match the configured claim policy. This proves only that the IdP-signed token carried the configured claim. The IdP must still enforce MFA and the identity administrator must provide policy and sign-in-log evidence. Until the actual IdP values and policy are verified, mark MFA NOT VERIFIED.

## 2. Required owners and prerequisites

| Role | Responsibility | Must provide |
|---|---|---|
| Identity administrator | Register OIDC client and enforce sign-in policy | Issuer URL, client ID, client type, redirect registration, MFA policy, group claim, test-user assignment |
| VeriSight release owner | Configure app and run commands | Redacted environment manifest, commit SHA, role mapping, test run ID |
| Security reviewer | Witness negative tests and inspect logs | Test observations, failures, risk disposition |
| Case administrator / counsel | Validate role separation | Approved role-to-action matrix and named test accounts |

Use a non-production IdP tenant and synthetic case data. Never put client evidence, real names, access tokens, client secrets, private keys, or screenshots containing credentials in GitHub.

## 3. Configuration baseline

Configure through an approved secrets/configuration manager or a protected local test environment:

    REVIEWER_AUTH_REQUIRED=on
    OIDC_ISSUER_URL=https://<approved-issuer>
    OIDC_CLIENT_ID=<registered-client-id>
    OIDC_CLIENT_SECRET=
    OIDC_REDIRECT_URI=http://127.0.0.1:8765/callback
    OIDC_SCOPE=openid profile email
    OIDC_AUDIENCE=<registered-audience>
    OIDC_ROLE_CLAIM=groups
    OIDC_ROLE_MAPPING=<idp-group>:reviewer,<idp-admin-group>:case-admin,<idp-legal-group>:legal-counsel,<idp-privacy-group>:privacy-officer,<idp-attorney-group>:attorney
    OIDC_REQUIRED_ACR=<exact-acr-value-from-idp>
    OIDC_REQUIRED_AMR=<exact-amr-value-from-idp>
    OIDC_MAX_ID_TOKEN_AGE_SECONDS=600
    CASE_APPROVAL_ISSUER=https://<approved-issuer>
    CASE_APPROVAL_REQUIRED=on
    EXTERNAL_DATA_PROCESSING_AUTHORIZED=off

Do not copy placeholders into a real deployment. Verify the exact issuer value, client audience, callback URI, client authentication method and claim shape with the IdP administrator. Prefer a public/native client with PKCE where the provider supports it; do not create a client secret for a public client without a documented reason.

The loopback redirect must remain bound to 127.0.0.1; do not expose the callback port to a network interface or reverse proxy. The application requests max_age and checks auth_time; this does not by itself prove that a particular MFA factor was used.

## 4. Required role test identities

Create dedicated synthetic test accounts, not shared accounts:
- R1: reviewer only.
- A1: attorney only.
- C1: case-admin only.
- L1: legal-counsel only.
- P1: privacy-officer only.
- N1: authenticated user with no VeriSight role.
- D1: disabled user.
- G1: user whose VeriSight group membership has been removed.

Use least privilege. Do not give every role to every test account.

## 5. Test matrix

Record every result in docs/templates/IDP_TEST_RESULTS.csv. A test passes only when the actual command outcome and independent IdP evidence match the expected result.

| Test ID | Scenario | Expected result | Evidence to retain |
|---|---|---|---|
| IDP-001 | Correct issuer, audience, PKCE, state, nonce, current token | Login succeeds for allowed test user | Redacted issuer/client manifest; test log; audit actor issuer#subject |
| IDP-002 | Wrong issuer or audience | Login fails closed | Sanitized error; test record |
| IDP-003 | Callback state mismatch / replay | Login fails closed; no review action occurs | Test log; no audit approval event |
| IDP-004 | Expired, too-old, or future ID token | Login fails closed | Synthetic test evidence and IdP time configuration |
| IDP-005 | User has reviewer group only | Can answer evidence request; cannot approve memo or perform privilege administration | Command result for allowed and denied actions |
| IDP-006 | User has legal-counsel / attorney / case-admin role | Only permitted actions succeed | Role matrix and command output |
| IDP-007 | User has privacy-officer only | Can perform only approved privacy/retention actions | Command output |
| IDP-008 | Authenticated user has no mapped group | No VeriSight role; privileged action denied | Sanitized token claim shape; denial output |
| IDP-009 | Duplicate or malformed role mapping | Startup/login fails closed | Configuration test |
| IDP-010 | Required signed acr/amr claim and IdP MFA policy | Login fails when required claim is absent/mismatched; IdP log demonstrates the required factor | IdP policy export, signed token claim values, sign-in log and negative test |
| IDP-011 | Account disabled at IdP | New login denied | IdP disable timestamp and failed login |
| IDP-012 | Group removed at IdP | New login no longer has the removed role; action denied | Group-change audit and new login result |
| IDP-013 | Change role mapping or issuer | Prior assumptions invalidated; re-test required | Change record and retest |
| IDP-014 | JWKS signing-key rotation | Current key works; unknown/retired key fails according to provider rotation policy | Redacted JWKS key IDs and test output |
| IDP-015 | Clock skew / IdP outage / network error | No review action is committed; actionable fail-closed error | App log and IdP/service event |
| IDP-016 | REVIEWER_AUTH_REQUIRED=off | Allowed only in isolated local fake-data development; production deployment validation rejects it | Deployment config scan |
| IDP-017 | OIDC approval-sign command | Only case-admin/privacy-officer/legal-counsel can sign; signed approver identity equals verified issuer#subject | Signed test approval manifest; signature verification result |
| IDP-018 | Same person prepares and approves a memo | Must be rejected by separation-of-duties policy | Policy decision and audit record; currently an identified application gap unless separately enforced |

### MFA acceptance

The identity provider must enforce MFA for every member of the VeriSight application group, including administrators and emergency accounts. Test both a user with an enrolled factor and an account without an enrolled/allowed factor. Preserve IdP sign-in logs showing the actual authentication requirement and result. If the organization requires a specific assurance level, set the application-side acr/amr allow-list to the exact IdP-signed values and pass the negative tests before production; do not infer MFA from a successful login alone.

### Revocation acceptance

Because this is a CLI that authenticates for each human action and does not maintain a server-side session, test a fresh login after disabling the user or removing a role. Document provider propagation time and the maximum accepted ID-token age. The current design should not be described as instantaneous token revocation; do not reuse cached ID tokens, and do not enable refresh-token persistence.

## 6. End-to-end commands

Run only in the isolated test workspace after creating a synthetic case and test run:

    ./helper review <SYNTHETIC_RUN_ID> --answer <REQUEST_ID> --notes "OIDC integration test"
    ./helper review <SYNTHETIC_RUN_ID> --approve --notes "OIDC integration test"
    ./helper approval-request
    ./helper approval-sign --private-key <CONTROLLED_TEST_PRIVATE_KEY> --valid-days 1
    ./helper approval-verify

Do not sign or approve a real matter merely to test authentication. A test signing key and synthetic case are mandatory.

## 7. Evidence and sign-off

Store a redacted test package containing:
- IdP tenant and app registration ID (not credentials).
- Issuer, audience, callback, client type and permitted grant settings.
- MFA policy export and sign-in records for positive and negative tests.
- Group-to-role mapping approved by the IdP owner.
- CSV test-results file, commit SHA, timestamp and test operator.
- Sanitized application output proving expected allow/deny results.
- A security reviewer's list of exceptions and written acceptance.

**Pass criteria:** all positive and negative tests pass; no unapproved role can invoke a sensitive action; MFA is evidenced; production config has REVIEWER_AUTH_REQUIRED=on; no tokens or secrets are committed; and the remaining separation-of-duties gap is either implemented or explicitly prevents production approval.

**Current status:** NOT RUN — no real IdP tenant or organizational test evidence was provided to this repository review.
