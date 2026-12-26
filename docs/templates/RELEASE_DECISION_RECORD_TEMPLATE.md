# VeriSight release decision record

**Decision ID:** [unique ID]
**Release commit:** [SHA]
**Release artifact SHA-256:** [hash]
**Decision date:** [YYYY-MM-DD]
**Intended deployment:** [synthetic demo / internal non-sensitive / client restricted / hosted service]
**Decision:** [GO / CONDITIONAL GO / NO-GO]

## Scope approved

- Users and roles:
- Data categories:
- Permitted providers/endpoints:
- Permitted model and version:
- Intended tasks:
- Prohibited tasks/data:
- Deployment topology:

## Mandatory gate status

| Gate | Evidence reference | Status | Exceptions / expiry |
|---|---|---|---|
| Real IdP / MFA / RBAC | | OPEN | |
| Separation of duties | | OPEN | |
| Independent security assessment | | OPEN | |
| Audit integrity | | OPEN | |
| Provider DPA / retention / regions / deletion | | OPEN | |
| Client/controller data authority | | OPEN | |
| Independent model validation | | OPEN | |
| IP / license / marketplace rights | | OPEN | |
| Operations / incident response | | OPEN | |

## Residual risks and restrictions

[Enumerate each residual risk, owner, mitigation, expiry, and whether it blocks the intended use.]

## Required signatures

- Product owner:
- Independent security reviewer:
- Privacy/legal reviewer:
- Operations owner:
- Client/controller authorization (where applicable):

A release decision is valid only for the exact commit, artifact, provider/model configuration, scope and expiry recorded above. A later material change requires reassessment.
