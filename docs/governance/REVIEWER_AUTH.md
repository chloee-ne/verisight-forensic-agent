# Authenticated reviewer access with OIDC

**Status:** OIDC Authorization Code + PKCE authentication, ID-token validation, group-to-role mapping, and CLI role enforcement are implemented. A real deployment still needs an identity-provider application, admin-approved groups/claims, HTTPS issuer metadata, and an integration test with that organization.

## Security model

Every CLI human review action authenticates interactively against the configured OpenID Connect provider. VeriSight:

1. Reads OIDC discovery metadata from the configured issuer and requires exact issuer matching.
2. Generates a fresh state, nonce, and PKCE verifier/challenge for each login.
3. Opens the Authorization Code + PKCE authorization URL.
4. Receives the authorization code only on a local callback bound to 127.0.0.1.
5. Exchanges the code with the configured token endpoint.
6. Downloads the provider JWKS and verifies the ID-token signature (RS256 or ES256).
7. Verifies issuer, audience, authorized party when required, nonce, issue time, not-before, expiry, and maximum token age.
8. Maps only explicitly configured identity-provider groups to the small allowlist of VeriSight roles.
9. Checks the role required by the requested operation.
10. Writes the authenticated issuer and subject (issuer#subject) as the reviewer actor in the audit record.

Access and ID tokens are not written to disk or included in the case audit log. Callback requests are not logged, because the authorization code and state travel in the callback query string.

## Configure the identity provider

Register an OIDC client with Authorization Code flow and PKCE using S256. Set the exact redirect URI to:

    http://127.0.0.1:8765/callback

The redirect uses HTTP only on the loopback interface. Do not expose or proxy this callback port on a public interface. The client should be a native/desktop public client where possible; the implementation also supports a client secret for an organization-managed confidential client. Keep any client secret in a secret manager, not source control.

Set the following in agent/.env (or the deployment's secret/configuration manager):

    REVIEWER_AUTH_REQUIRED=on
    OIDC_ISSUER_URL=https://your-organization-idp.example
    OIDC_CLIENT_ID=your-verisight-client-id
    OIDC_CLIENT_SECRET=
    OIDC_REDIRECT_URI=http://127.0.0.1:8765/callback
    OIDC_SCOPE=openid profile email
    OIDC_AUDIENCE=your-verisight-client-id
    OIDC_ROLE_CLAIM=groups
    OIDC_ROLE_MAPPING=verisight-admins:case-admin,verisight-privacy:privacy-officer,verisight-counsel:legal-counsel,verisight-reviewers:reviewer,verisight-attorneys:attorney
    OIDC_MAX_ID_TOKEN_AGE_SECONDS=600

OIDC_ISSUER_URL must exactly match the iss value in discovery metadata and ID tokens. OIDC_AUDIENCE defaults to the client ID when blank. OIDC_ROLE_CLAIM names the signed ID-token claim containing group names. OIDC_ROLE_MAPPING is mandatory; only the canonical roles case-admin, privacy-officer, legal-counsel, attorney, and reviewer are accepted. An unrecognized group grants no VeriSight role.

For matter-level signature approval, set CASE_APPROVAL_ISSUER to the same issuer as OIDC_ISSUER_URL and provision CASE_APPROVAL_PUBLIC_KEY_FILE through a trusted configuration channel. The signing workflow requires the authenticated OIDC identity to have case-admin, privacy-officer, or legal-counsel.

## Operation-to-role matrix

| Human action | Required OIDC role (any one) |
|---|---|
| Answer an evidence request | reviewer, attorney, case-admin |
| Approve or reject the memo | case-admin, legal-counsel, attorney |
| Confirm or reject a privilege flag | case-admin, legal-counsel, privacy-officer |
| Retry local privilege cleanup | case-admin, privacy-officer |
| Delete a known Meta Files API upload | case-admin, privacy-officer |
| Record provider retention review | case-admin, privacy-officer |
| Review signature-reference provenance | case-admin, legal-counsel |
| Sign a case-specific external-processing approval | case-admin, privacy-officer, legal-counsel |

An authenticated user without the necessary role is denied before the case review action is executed. Do not give all roles to every user. The identity provider administrator should manage group membership and require MFA according to the organization's access policy.

## How login works

Run any human review command normally:

    ./helper review RUN_ID --approve --notes "Reviewed the final evidence memo."

A browser opens the identity-provider authorization page. After sign-in and consent, the loopback callback returns the authorization code and the CLI validates the resulting ID token. The --reviewer option is ignored when REVIEWER_AUTH_REQUIRED=on; the logged audit actor is the verified identity key.

The same authentication occurs for:

    ./helper review RUN_ID --confirm-privileged DOC_ID --notes "..."
    ./helper review RUN_ID --delete-provider-file DOC_ID
    ./helper review RUN_ID --review-provider-retention DOC_ID --notes "..."
    ./helper review RUN_ID --review-signature-reference REF_DOC --page 2 --signer "Signer" --decision confirmed

In local development only, an operator can set REVIEWER_AUTH_REQUIRED=off and supply --reviewer LABEL. This is not authenticated and must never be used for production or real customer data.

## Limitations and deployment requirements

- The actual issuer, client ID, client authentication method, redirect URI registration, group claim, role mapping and MFA policy must be configured by the organization's IdP administrator.
- The code supports RS256 and ES256 ID-token signing keys. If the IdP changes to another algorithm, login fails closed until support is reviewed.
- The implementation uses the ID token for identity/role decisions and does not use an access token to call downstream APIs.
- Role membership is based on signed ID-token claims. Configure the IdP to emit groups/roles in the ID token and test the exact claim shape.
- The local CLI is not a multi-user web server. Each operator signs in for each action; this avoids long-lived local token storage but is less convenient than a centrally hosted application.
- The loopback callback and local process are appropriate only for a controlled workstation workflow. A browser-hosted multi-user deployment should use a server-side OIDC relying party with secure session cookies, CSRF defenses, reverse-proxy TLS, session expiry/revocation, and per-request RBAC.
- OIDC login does not itself implement separation of duties. A later policy should prevent the same principal from preparing and approving the same memo, and enforce case-specific reviewer assignment.
- The implementation has unit tests with synthetic RSA/EC keys and claims. Before production, complete an integration test with the actual IdP, MFA, group claims, revocation/disablement, clock skew, user removal and audit export.

Do not disable REVIEWER_AUTH_REQUIRED to get around a broken identity-provider configuration in production.

 
## Signed assurance-claim enforcement (added 2026-12-26)

Authenticated review now requires at least one of the following environment settings when REVIEWER_AUTH_REQUIRED=on:

- OIDC_REQUIRED_ACR: comma-separated allow-list of exact acr values issued by the trusted IdP.
- OIDC_REQUIRED_AMR: comma-separated allow-list of exact amr values issued by the trusted IdP; the ID token must contain at least one configured method.

The application fails closed if neither allow-list is set, if the claim is missing, or if the value does not match. Configure the exact values with the IdP administrator; do not guess generic strings such as "mfa". Values differ by identity provider and authentication policy.

These checks validate signed claims only. They do not configure an IdP MFA policy. The IdP must still require the expected factor for all VeriSight users and supply sign-in-log evidence for successful and denied test accounts. Preserve the policy export, observed claim values, positive/negative test results and reviewer sign-off. See IDP_INTEGRATION_TEST_PLAN.md.

Example placeholders only:

    OIDC_REQUIRED_ACR=<exact-acr-value-from-idp>
    OIDC_REQUIRED_AMR=<exact-amr-value-from-idp>

At least one must be non-empty when authenticated review is enabled. If the IdP does not expose an assurance claim that can be validated, this control cannot be marked complete until the organization approves an alternative application-enforced control.
