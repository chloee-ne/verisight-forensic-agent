# VeriSight intellectual-property and Agensi launch decision

**Assessment date:** 2026-12-27
**Current repository status:** LICENSE_STATUS.md states no open-source license is granted; public visibility does not grant reuse rights.
**Decision:** no paid marketplace listing or public reuse license until ownership and distribution rights are confirmed by the rights holder.

## 1. Separate the products

| Product | What it contains | Rights decision needed |
|---|---|---|
| VeriSight Python application | Agent loop, document processing, verification, case record, CLI, UI and scripts | Repository license / proprietary distribution terms |
| Agensi VeriSight Skill | SKILL.md, text references, templates and standalone arithmetic script | Right to distribute this exact package under Agensi's platform license |
| Synthetic case/benchmark content | Demonstration documents, claim labels, sample cases and screenshots | Confirm original authorship and that no client or third-party material is embedded |
| Branding and name | VeriSight name, logo, screenshots, listing copy | Trademark/name availability and asset rights |

Do not assume the repository license (currently none) and the Skill marketplace license are the same decision.

## 2. Rights-chain review

The rights holder must complete the following before listing:
- Confirm every contributor, co-author, contractor, employer, school, hackathon, mentor or partner who contributed code, text, data, design or assets.
- Review Git commit history and repository contributors; obtain written assignments or permissions where required.
- Identify every third-party asset, quotation, logo, font, image, sample document, benchmark record and copied code fragment.
- Review dependency licenses and model/API terms; dependencies are not the same as ownership of the application.
- Confirm demonstration matter records are synthetic or otherwise authorized for public distribution.
- Confirm no client, employer, sponsor, educational institution or competition term restricts publication or monetization.
- Record who has authority to grant Agensi the license in Section 8.1 of its Terms.

**No license should be added to the full repository by automation.** Choosing MIT, Apache-2.0, GPL/AGPL or a proprietary license changes rights materially and must be a deliberate rights-holder decision.

## 3. Agensi terms reviewed on 2026-12-26

The live Agensi Terms of Service state (effective March 2, 2026; last updated December 17, 2026):
- Creator must have an account and enabled payout method before a paid listing can publish. Listed methods are Stripe Connect or Zoneless USDC on Solana.
- The creator warrants they are the original author or have all necessary rights to distribute the Skill and that the description accurately describes real functionality.
- Every upload is subject to an eight-point best-effort security scan and manual review. The scan is not a guarantee of security.
- Listing text may not send buyers off Agensi to a website, repository, package/download page, free/trial version or external checkout.
- Creator receives 70% and Agensi 30% of net sale price excluding VAT/sales tax. Refunds, chargebacks and fraud can reverse creator earnings.
- Creator retains ownership but grants Agensi a non-exclusive worldwide license to display, distribute and deliver the Skill through the platform and agent connection.
- Buyer receives a permanent, personal, non-transferable use license through their agent and may not copy, save, export, redistribute, resell, sublicense or share Skill contents.
- Agensi's Terms require account users to be at least 18 and have legal capacity to enter a binding contract.

Re-check the live terms immediately before submission; platform terms may change. This file is a product/commercial decision aid, not legal or tax advice.

## 4. Commercial model choices

| Option | Advantage | Trade-off / required decision |
|---|---|---|
| A. Keep full application proprietary; list only the Skill | Preserves control over the Python application while testing demand for the text workflow | Must prove ownership of every Skill file and accept Agensi's marketplace distribution license and buyer restrictions |
| B. Open-source the application | Easier external review and community contribution | Rights-holder must choose a license and accept that users may use/modify/redistribute within its terms |
| C. Dual-license | Possible commercial and community channels | Requires clean rights chain, careful contributor agreements and legal drafting |
| D. Private enterprise deployment only | Greater control over hosting, identity, data and client terms | Requires security/privacy maturity, support, contracting, incident response and deployment operations |

**Recommended interim path:** do not license the complete repository yet. Complete the rights-chain review first. If all contributors/assets are cleared, evaluate listing the standalone Skill as a limited AI-assisted evidence-review workflow, while keeping the application rights decision separate.

## 5. Draft listing copy (must be verified against the package)

**Working title:** VeriSight Case Evidence Review

**Summary:** Organize supplied documentary material into a traceable investigation workflow with human review and explicit uncertainty.

**Three capabilities the current Skill can support:**
1. Build an investigation checklist and source-led plan from an investigation question.
2. Organize source quotations and document/page references into an evidence ledger, timeline and contradiction review.
3. Draft a structured working memo that separates documented facts, inferences, unresolved evidence and human-review questions; perform arithmetic-only exposure calculations when the inputs are supplied and source-checked.

**Limitations to disclose:** This is an instruction-led Skill, not the full VeriSight Python application. It does not independently authenticate a source, determine fraud/liability, provide legal advice, or replace counsel/auditors/forensic accountants. It does not authenticate signatures or identify signers. The buyer's connected agent must have suitable authorized file-reading capabilities. PDF page citation and scan quality are agent-dependent; unverified page mapping must be labelled, not guessed. Output requires qualified human review.

**Tools and data flow:** The package requires no Agensi tool and the intended listing should select none. The buyer supplies documents to their own connected agent; the agent/model provider processes the Skill, prompts, and document content under its own terms. The included calculator is a standalone Python script with no network calls. If a buyer separately enables an external tool, the agent may send the necessary prompt, file, link, search, or extracted content to that tool provider and any underlying model/data provider. Tool-free does not mean local-only, and the buyer must approve the model/file/tool path under their organization's rules.

**Agent compatibility:** Agensi seller support identifies Claude, ChatGPT, Claude Code, Cursor, and Codex as target clients. We have not independently tested all five for PDF reading, page mapping, reference retrieval, or script execution; describe them as intended Agensi-connected environments, not universally validated clients.

Do not include external repository, website, checkout, download, trial or off-platform service links in listing text. The final listing must describe only functionality that the exact ZIP contains.

## 6. Marketplace test and launch checklist

- [ ] Rights-holder approval and contribution/asset register complete.
- [ ] No client, privileged, personal or confidential material in the Skill ZIP.
- [ ] Exact release ZIP rebuilt from the approved commit and SHA-256 recorded.
- [ ] Upload to a test listing and confirm Agensi parses frontmatter and all required files.
- [ ] Agensi eight-point scan result reviewed; all warnings resolved or explicitly addressed.
- [ ] Manual platform review approved; listing is live only after approval.
- [ ] Test in the selected buyer-agent clients with synthetic data; record which clients actually pass file-reading, PDF-page mapping, reference retrieval, and calculator execution.
- [ ] Buyer-agent execution, model-provider processing, Agensi skill-load metadata, and optional external-tool data flows explained plainly.
- [ ] Listing copy has three accurate capabilities and clear limitations.
- [ ] Listing contains no prohibited off-platform links or upsells.
- [ ] Creator account eligibility and payout onboarding completed by the rights holder.
- [ ] Pricing, refund, chargeback, tax and support responsibilities reviewed.
- [ ] Privacy disclosure explains that tool-free is not necessarily local-only and that model-provider retention is governed separately.

## 6A. Proposed Agensi listing copy — working draft

**Title:** VeriSight Case Evidence Review

**Summary:** A human-reviewed evidence workflow for organizing buyer-supplied documents into source-linked ledgers, timelines, issue checklists, contradiction reviews, and draft investigation memos.

**Description:**

VeriSight Case Evidence Review runs inside your own connected AI agent. Give your agent the documents you are authorized to use, and the Skill guides it to create a neutral investigation checklist, evidence ledger, chronology, contradiction analysis, evidence-gap requests, arithmetic-only financial comparisons, and a draft memo for qualified human review.

**Tools and data:** No Agensi tools are required or selected for this Skill. The included calculator is a standalone Python script that reads only its input values and makes no network calls. Your agent reads files using its own document-reading capability or file connection. Your agent's model provider may process the Skill, prompts, and document content under its own privacy, retention, and data-location terms. Tool-free use is not necessarily local-only. If you separately enable an external tool, the prompt, file, link, or extracted text sent in that tool call may be processed by the tool provider and its underlying model/data provider.

**PDF limitations:** Page-level citations depend on your specific agent and document reader. The Skill records a page reference only when the page mapping can be checked; otherwise it labels the page as not verified. Scanned or complex PDFs may require page rendering, OCR, or human review. Exact page citation and scan accuracy are not guaranteed.

**Scope:** This Skill does not provide legal advice, does not authenticate signatures or identify signers, and does not make final legal, audit, expert, or forensic findings. It is not the full VeriSight application. Have a qualified professional review all material outputs.

**Intended agent clients:** Agensi-connected Claude, ChatGPT, Claude Code, Cursor, and Codex. File-reading and script-execution capabilities vary; test your chosen agent before relying on the workflow.

No model-specific claim or Agensi tool name should be added unless the exact capability is confirmed and deliberately configured.

## 7. Decision record

| Decision item | Current state |
|---|---|
| Repository license | No license; All Rights Reserved remains |
| Skill rights chain | Not evidenced by this technical review |
| Agensi platform license | Not accepted / not reviewed by rights holder |
| Payout onboarding | Not verified |
| Listing availability/name | Not verified |
| Security scan/manual review | Not submitted / not approved |
| Paid launch | NO-GO pending the checks above |

**Required signers:** rights holder/product owner, any required contributors or employer/sponsor, and legal/IP reviewer. Do not allow an AI agent to sign or assert the ownership warranty on the creator's behalf.
