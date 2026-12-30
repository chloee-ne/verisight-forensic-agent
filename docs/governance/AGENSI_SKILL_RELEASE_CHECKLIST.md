# VeriSight Agensi Skill — release-readiness notes

**Audit date:** 2026-12-27  
**Canonical source package:** integrations/agensi/  
**Marketplace ZIP:** dist/verisight-skill.zip

## What this deliverable is

This is a portable, instruction-led evidence-review Skill with text references, Markdown templates, and one dependency-free arithmetic script. It is separate from the full VeriSight Python application.

The Skill package does **not** contain the agent loop, case-management database, document transcription pipeline, Meta API client, verification engine, web UI, or the full application's persistent run state. It is not a one-for-one replacement for the VeriSight application and must not be marketed as a complete forensic platform or autonomous case-management system.

## Current Agensi package requirements

Checked against the public documentation on 2026-12-26:

- Submit a ZIP containing a valid SKILL.md with required frontmatter; each Skill needs a name and description.
- The package source currently contains one Skill with references, templates, and a standalone arithmetic utility.
- Agensi serves text content to agents; images and PDFs inside the ZIP are not readable as evidence by the agent.
- Scripts are written unchanged to temporary files and run independently. They cannot read sibling package files at runtime.
- Bundled dependency directories and executables are not allowed. The current standalone calculator uses only the Python standard library.
- Current website upload limits include 50 MB per ZIP and up to 1,000 files; uploads from an agent are limited to 100 files / 5 MB / text only.
- Test the Skill with a connected agent before submission. Agensi's automated checks and manual approval are separate from repository tests.

Official packaging documentation: https://www.agensi.io/docs/packaging

## Current marketplace terms that affect release

Terms reviewed on 2026-12-26. Re-check the live terms immediately before listing; the platform may change them.

- Creator eligibility requires an account and an enabled payout method. Paid listings cannot publish until Stripe Connect or Zoneless/USDC payout setup is complete.
- A submitted ZIP receives an 8-point security scan and a manual listing review. Agensi describes the automated scan as best-effort; it is not a security certification or a guarantee that a Skill is vulnerability-free.
- The creator represents that they are the original author or have all rights needed to distribute the Skill, that third-party intellectual property is not infringed, and that the package contains no malicious code.
- Listings and package text may not direct buyers off Agensi to a website, repository, package/download page, trial/free version, checkout page, or paid alternative. All live listings are distributed through the Agensi agent connection.
- Creator share is 70% of the net sale price excluding VAT/sales tax; Agensi retains 30%. Refunds under the platform guarantee, chargebacks, or fraud can reverse the creator's share.
- Creators retain ownership, but listing grants Agensi a non-exclusive worldwide license to display, distribute, and deliver the Skill through its platform and agent connection.
- Buyers receive a permanent, personal, non-transferable right to use an acquired Skill through their agent; they may not copy, export, redistribute, resell, sublicense, or share it.
- The Terms state that one-time purchases do not include a right to future updates. Model, external-tool, and third-party service changes can affect future operation.
- The seller must ensure the description accurately reflects what the files actually do. Paid claims and feature promises also interact with Agensi's money-back guarantee.

Official Terms of Service: https://www.agensi.io/terms  
Official packaging rules: https://www.agensi.io/docs/packaging

## Privacy and data handling — buyer-facing disclosure required

Separate these data paths; do not compress them into a vague statement such as "your files stay private":

1. **Buyer → agent:** the buyer gives files to their own connected agent or makes them available through a file integration. The Skill itself does not upload files or run a hosted VeriSight service.
2. **Agent → model provider:** the connected agent may send the Skill instructions, prompts, and the document content it reads to the model provider behind that agent. That provider processes the conversation/content under its own privacy, retention, region, and training terms. VeriSight and Agensi do not control the provider's handling of the buyer's conversation.
3. **Optional tool calls:** this package requires no Agensi tools; the listing should have none selected. If a buyer separately enables an Agensi or other external tool and the agent calls it, the request may include a prompt, text, link, file, search, or extracted content. Agensi says the request is sent to the tool provider and its underlying model/data provider. The buyer must review that provider path before use.
4. **Agensi platform records:** Agensi's privacy materials say it records agent connection and usage/skill-load events; they also describe separate retention and processing for Agensi tool requests and returned files. Do not claim that Agensi sees no usage metadata or that tool data is not retained.

The live Agensi Privacy Policy (last updated 2026-12-23) states, among other data-specific periods, agent usage logs and agent feedback are kept for up to 2 years; purchase/transaction records for 7 years; files uploaded to Agensi tools for 7 days; and files returned by those tools for 30 days. The policy also states that files/data sent to Agensi tools may be processed by the supplier and underlying model/data provider, potentially outside the EEA. These periods apply to the stated Agensi data categories, not to the buyer's independent agent/model provider, whose retention is governed separately. Re-check the policy before listing; do not promise a retention period for another provider.

Do not submit privileged, confidential, personal, regulated, or commercially sensitive material to an external provider without authority and appropriate contractual, legal, privacy, and security approvals. **Tool-free does not mean local-only.** For restricted matters, use only an agent/model/file path that the buyer's organization has approved; a controlled local/private environment may be more appropriate.

Official materials:
- https://www.agensi.io/docs/privacy
- https://www.agensi.io/privacy
- https://www.agensi.io/docs/tool-files
- https://www.agensi.io/docs/security

## Seller support clarification received 2026-12-27

Joeri's seller-support reply confirms the following for our listing work:

- He could not confirm Meta Muse Spark or SAM 3.1 as tools in Agensi's catalogue. Do not name either as an Agensi tool, marketplace model, or Skill dependency.
- The Skill runs in the buyer's own agent and can work with documents that the buyer supplies to that agent; no Agensi tool is required.
- Page-level PDF citations and scan reliability depend on the buyer's agent and our scripts. Do not promise exact page citations or accurate scan interpretation across agents.
- The buyer clients named by support are Claude, ChatGPT, Claude Code, Cursor, and Codex. No comparative file-reading/script-execution benchmark was supplied. These are target environments, not environments this repository has independently validated.
- Buyers should be told which steps occur in their agent, whether a tool is called, what data is sent to any tool, and that the buyer's connected model provider has its own processing terms.
- Support described review as an automated security scan plus manual review, usually within 24 hours. The public Sell page currently says review is usually 24–48 hours. Treat timing as indicative, not guaranteed.
- The listing should say plainly that the Skill gives no legal advice and does not authenticate signatures.

No external model or Agensi tool is required by the current package. Plan the Agensi listing with zero tools and keep the buyer tool-free path as the default.

## PDF and agent-compatibility disclosure

- The Skill can instruct the buyer's own agent to read buyer-supplied files; it does not bundle a PDF parser, OCR engine, document reader, or transcription pipeline.
- Exact page citations are conditional on page-aware extraction or a visible page check. Distinguish physical PDF page index from printed page label.
- Scans, rotated/faint pages, multi-column layouts, tables, handwriting, stamps, and complex pages can be misread. Mark a page **not verified** when the agent cannot confirm the source-page mapping.
- For a page with missing or weak native text, record **no native text extracted** rather than assuming it is blank. Render only the necessary page(s) with an already installed, approved local/offline renderer, and inspect them through an actual image/vision capability; a viewer launch or GUI permission prompt alone is not proof of inspection. Do not install PDF/OCR packages or use cloud OCR for this workflow by default.
- When direct agent image inspection is unavailable or incomplete, request an authorized human-supplied screenshot and record that provenance explicitly. Never present screenshot observations as the agent's own inspection of the original PDF.
- Run the Skill's final output-integrity gate before returning a memo: validate source IDs, physical page bounds, printed labels, exact quotations, extraction provenance, citation-to-claim mapping, consistent item statuses, counterevidence, restricted-source handling, financial labels, and requested-output completeness.
- Agent names listed by Agensi/support are not proof that the Skill has been tested in each client. Validate file access, PDF reading, page mapping, reference retrieval, and script execution separately for each target environment before making a tested-compatibility claim.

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

The Skill requires the buyer's agent to have authorized access to case documents and a suitable file-reading capability. Its calculator performs arithmetic only and makes no network calls. The Skill does not select or require an Agensi tool or a named model provider. The buyer's model provider still processes the content made available to it under its own terms.

## Release status

| Item | Status | Action before paid listing |
|---|---|---|
| SKILL.md metadata | Draft complete | Upload a test ZIP and confirm current platform parsing |
| References and templates | Draft complete | Test retrieval in at least two supported agent environments |
| Standalone exposure calculator | Implemented; automated tests provided | Test in each supported runtime |
| Reproducible ZIP builder and tests | Implemented in repository root | Run root tests and rebuild a clean ZIP for each release |
| No bundled dependencies or binaries | Enforced by package manifest | Keep the package scan clean |
| Agensi tools/model requirements | No tool required; no named model confirmed as a tool | Configure the listing with zero Agensi tools; do not name unsupported models |
| Buyer document-reading capability | Agent-dependent; not yet validated in all target clients | Test digital PDFs, scans, tables, page mapping, references, and scripts in each intended client |
| Privacy / privilege workflow | Buyer-agent/model-provider and optional-tool boundaries now disclosed | Confirm organizational approval for every external processing path; tool-free is not necessarily local-only |
| Repository license | No open-source license granted | Rights holder must decide ownership, license, and commercial distribution terms |
| Legacy nested source tree agent/agent/ | Not removed | Audit imports and history before deleting |
| Independent human-adjudicated evaluation | Not completed | Complete INDEPENDENT_VALIDATION_PROTOCOL.md |
| Marketplace name availability and current listing terms | Not verified for a submission | Check name availability and re-read terms at submission |
| Pricing, buyer demand and support burden | Not validated | Conduct buyer interviews and a controlled pilot |

## Technical test scope

The package test suite verifies:
- Required Skill frontmatter and expected source files.
- Flat ZIP manifest with SKILL.md at archive root.
- ZIP integrity and omission of repository-only README.
- Exposure arithmetic, including above-cap, below-cap, zero-cap, and negative-input cases.

The offline package tests validate structure and deterministic arithmetic only. They do not independently validate investigation quality, source authenticity, legal conclusions, live model performance, marketplace compatibility, or security.

## Legal and commercial decisions still required

No repository or package licence has been selected. Do not add an open-source licence or claim exclusive ownership until the rights holder reviews authorship, contributor history, third-party material, model/tool terms, and intended commercial terms. A public repository without a licence does not itself grant reuse permission.

Before paid publication:
1. Confirm ownership and the right to grant Agensi the platform license described in its Terms.
2. Confirm each bundled component, reference, template, logo, image, script, and third-party asset can be redistributed.
3. Confirm there is no client, hackathon, employer, or partner restriction on publication or monetization.
4. Decide whether the buyer's non-transferable use license is compatible with the intended commercial product.
5. Confirm pricing, update/support obligations, refund/chargeback exposure, payout eligibility, and tax handling.
6. Verify current agent compatibility and marketplace listing-name availability.
7. Complete the platform's upload, security scan, and manual review. Do not treat the platform's scan as an independent security audit.

## Suggested acceptance tests before launch

1. Upload the ZIP to a test Skill listing and confirm frontmatter parsing.
2. Load the Skill in at least two supported agent clients and confirm references/templates can be retrieved.
3. Run a synthetic matter with primary records, missing evidence, conflicting dates, a restricted item, and an unclear signature page.
4. Confirm restricted items are not cited and missing records are not treated as proof of non-occurrence.
5. Confirm traceable quotations are not confused with semantic claim support.
6. Confirm calculations are reproducible and not presented as proof of payment or entitlement.
7. Have qualified reviewers independently adjudicate a representative test set.
8. Obtain privacy/security approval before using real client material with an external provider.

## Sources reviewed

- Agensi Terms of Service (effective March 2, 2026; last updated December 17, 2026): https://www.agensi.io/terms
- Agensi Package your skill: https://www.agensi.io/docs/packaging
- Agensi privacy (last updated 2026-12-23): https://www.agensi.io/privacy
- Agensi privacy when using Skills: https://www.agensi.io/docs/privacy
- Agensi tool files and results: https://www.agensi.io/docs/tool-files
- Agensi security: https://www.agensi.io/docs/security


## 2026-12-27 terms, privacy, and seller-support clarification

The live Terms of Service page identifies an effective date of March 2, 2026 and last-updated date of December 17, 2026. Re-check it at submission. The creator eligibility, IP, listing and payout clauses have material implications:
- Agensi requires the user to be at least 18 and legally capable of entering a binding contract.
- A paid listing requires an account and an enabled payout method (Stripe Connect or Zoneless USDC on Solana).
- The creator warrants original authorship or all rights necessary to distribute; the creator must not upload a package that infringes third-party rights.
- Listing text may not direct buyers off Agensi to an external website, repository, hosted app/server, package/download page, trial/free version or checkout page.
- Agensi receives a non-exclusive worldwide license to display, distribute and deliver the Skill through its platform and agent connection; the creator retains ownership.
- The buyer's license is personal and non-transferable and prohibits saving/exporting/copying the Skill content.
- Creator share is 70% of net sale price excluding VAT/sales tax; refunds, chargebacks and fraud can reverse earnings.
- Agensi's security scan is best-effort and is followed by manual review; a pass is not an independent security certification.
- One-time purchases do not create a contractual right to future updates, even though the platform may load the creator's latest released version for an owned Skill.

Agensi's current privacy documentation says usage logs and agent feedback can be retained up to two years and orders/purchase IDs seven years. Tool prompts/requests and returned files/data may be sent to the tool provider and the model/data provider behind it, which may process outside the EEA (including the US or Asia). Agent feedback is on by default and can be disabled in Dashboard settings. The buyer's connected model provider remains a separate data-processing boundary.

The standalone Skill must not be positioned as a secure private client workspace. Do not put client evidence, privileged communications or confidential matter data into the Agensi listing, creator feedback or demonstration material. A buyer should only use the Skill with an agent/file/model path separately approved by their organization.

The public Sell page currently says review is usually 24–48 hours, while seller support's direct reply said usually within 24 hours. Do not promise either window. Use "subject to Agensi's scan and review" in our own planning.

## Current source-of-truth links

- Terms of Service (effective 2026-03-02; updated 2026-12-17): https://www.agensi.io/terms
- Package requirements: https://www.agensi.io/docs/packaging
- Review and approval: https://www.agensi.io/docs/review-and-approval
- Security and Trust & Safety: https://www.agensi.io/docs/security
- Privacy when using Skills: https://www.agensi.io/docs/privacy
- Privacy policy: https://www.agensi.io/privacy

Use [COMMERCIAL_IP_AND_AGENSI_LAUNCH_DECISION.md](COMMERCIAL_IP_AND_AGENSI_LAUNCH_DECISION.md) for the rights-chain review and listing decision. The current repository remains All Rights Reserved until the rights holder deliberately chooses a license.
