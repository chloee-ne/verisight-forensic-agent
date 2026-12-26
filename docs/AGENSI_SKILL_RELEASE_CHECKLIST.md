# VeriSight Agensi Skill — release-readiness notes

**Audit date:** 2026-12-26  
**Canonical source package:** `integrations/agensi/`  
**Marketplace ZIP:** `dist/verisight-skill.zip`

## What this deliverable is

This is a portable, instruction-led evidence-review Skill with text references,
Markdown templates, and one dependency-free arithmetic script. It is separate
from the full VeriSight Python application.

The Skill package does **not** contain the agent loop, case-management database,
document transcription pipeline, Meta API client, verification engine, web UI,
or the full application's persistent run state. It is not a one-for-one
replacement for the VeriSight application and must not be marketed as a complete
forensic platform or autonomous case-management system.

## Agensi packaging requirements checked against public documentation

Checked on 2026-12-26:

- A ZIP submission needs a `SKILL.md` with non-empty `name` and `description` frontmatter.
- References and templates are text files; the ZIP places `SKILL.md` at its root.
- PDF/image files inside a Skill package are not served as readable document content; do not rely on embedded evidence files.
- Scripts execute independently in temporary environments and cannot read sibling files from the ZIP.
- Do not bundle virtual environments, dependency folders, or credentials.
- Marketplace tools are configured through the platform's tool flow; scripts in this package do not call MCP tools directly.
- Local tests do not guarantee marketplace approval; Agensi performs its own checks/review.

Official documentation:
- https://www.agensi.io/docs/packaging
- https://www.agensi.io/docs/what-you-can-sell
- https://www.agensi.io/docs/tools-in-skills
- https://www.agensi.io/docs/security
- https://www.agensi.io/docs/how-agents-load-skills

## Privacy and data handling

Agensi's public privacy materials describe retention and third-party processing
for different data paths. The connected AI agent/provider may also apply its
own data terms. Exact retention depends on the service and data type.

Do not upload client case documents, attorney-client communications, attorney
work product, personal data, or commercially confidential records to Agensi or
another external tool unless the user/client has authority to disclose them
and all required contractual, legal, privacy, and security approvals are in
place. Prefer a controlled environment for restricted matters.

Official materials:
- https://www.agensi.io/docs/privacy
- https://www.agensi.io/privacy

## Product positioning

Recommended description: **AI-assisted evidence review workflow**.

Do not imply that this package:
- Provides legal advice or a legal opinion.
- Determines whether fraud, negligence, breach, or liability has occurred.
- Authenticates signatures or identifies signers.
- Replaces a forensic accountant, lawyer, auditor, or expert.
- Has been independently validated for forensic accuracy.
- Reads PDFs/images embedded inside its own ZIP.
- Includes the full VeriSight Python application or its Meta API pipeline.

The Skill requires the buyer's agent to have authorized access to case
documents and suitable document-reading tools. Its calculator performs
arithmetic only.

## Release status

| Item | Status | Action before paid listing |
|---|---|---|
| `SKILL.md` metadata | Draft complete | Upload a test ZIP and confirm platform parsing |
| Three references and three templates | Draft complete | Test retrieval in the target agent |
| Standalone exposure calculator | Implemented; automated tests provided | Test in each supported runtime |
| Reproducible ZIP builder and tests | Implemented in repository root | Run root tests and rebuild for each release |
| No bundled dependencies or binaries | Enforced by package manifest | Keep scan clean on each release |
| Agensi availability of Meta Muse Spark 1.3 / SAM 3.1 | Not verified | Check live tool catalogue or ask support |
| Buyer document-reading capability | Agent-dependent | Test PDFs and scans in the target agent |
| Privacy / privilege workflow | Guidance included | Obtain legal/security review before real client data |
| Repository LICENSE | Not added | Rights holder must choose licensing/distribution terms |
| Legacy nested source tree `agent/agent/` | Not removed | Audit imports and history before deletion |
| Independent human-adjudicated evaluation | Not completed | Build representative test set and annotation protocol |
| Marketplace name availability and current listing terms | Not verified | Check before submission |
| Pricing and demand | Not validated | Conduct buyer interviews or a pilot |

## Technical test scope

The package test suite verifies:
- Required Skill frontmatter and expected source files.
- Flat ZIP manifest with `SKILL.md` at archive root.
- ZIP integrity and omission of repository-only README.
- Exposure arithmetic, including above-cap, below-cap, zero-cap, and negative-input cases.

GitHub Actions run [#51928020194](https://github.com/chloee-ne/verisight-forensic-agent/actions/runs/51928020194) completed successfully on commit `04fb9ccb4d955cabcab6d5f2f7df82bb2853f617`: root suite 85 total / 74 passed / 11 skipped, and agent suite 91 total / 80 passed / 11 skipped.

These tests validate package structure, arithmetic, and existing software behavior only. They do not independently validate investigation quality, source authenticity, legal conclusions, or live model performance.

## Legal and commercial decisions still required

No repository or package licence has been selected. Do not add an open-source
licence or claim exclusive ownership until the rights holder reviews authorship,
contributor history, third-party material, and intended commercial terms. A
public repository without a licence does not itself grant reuse permission.

Before paid publication, review the marketplace's current terms, creator
requirements, buyer licence, revenue/payout rules, refunds/chargebacks, and
rights granted in the uploaded Skill. Confirm the available tools and any
required agent permissions.

## Suggested acceptance tests before launch

1. Upload the ZIP to a test Skill listing and confirm frontmatter parsing.
2. Load the Skill in at least two supported agent clients and confirm references/templates can be retrieved.
3. Test a synthetic matter with primary records, missing evidence, conflicting dates, a restricted item, and an unclear signature page.
4. Confirm restricted items are not cited and missing records are not treated as proof of non-occurrence.
5. Confirm traceable quotations are not confused with semantic claim support.
6. Confirm calculations are reproducible and not presented as proof of payment or entitlement.
7. Have qualified reviewers independently adjudicate a representative test set.
8. Obtain privacy/security approval before using real client material with an external provider.
