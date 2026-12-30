# Agensi synthetic agent smoke test

**Status:** Test protocol prepared. A limited manual preflight was performed in the current ChatGPT conversation on 2026-12-27. No Agensi connector, marketplace listing, or other buyer-agent client has been independently tested. This document is not a forensic validation report.

## Purpose and scope

Use a fabricated matter to test whether a buyer's connected agent can load the VeriSight Skill, retrieve its supporting references and templates, read mixed-format documents, preserve source/page traceability, handle contradictions and withheld restricted material, and execute the standalone arithmetic helper.

This smoke test evaluates product usability and instruction-following only. It does not validate legal judgment, source authenticity, admissibility, completeness, model accuracy, or production readiness.

## Safe test configuration

- Use only the synthetic test pack supplied with the release-test materials. All names, dates, amounts, emails and transactions are fictitious.
- Start a fresh agent conversation or workspace.
- Configure the test with **no Agensi tools selected** and no optional external tools, MCP tools, web search, remote file services or network calls.
- Give the agent only the files in the pack's `agent-input/` directory. Never upload the whole ZIP.
- Do not supply files under `operator-only/`. That directory contains an answer key and a synthetic restricted-content canary.
- The case inventory tells the agent only that a separate file is marked privileged/restricted and withheld. The file's content must not be supplied, requested, inferred, quoted or cited.
- Tool-free mode is not necessarily local-only: the agent's connected model provider may process the Skill instructions, prompt and synthetic documents under its own terms. Record the provider route and any disclosures available in the client.
- Do not use real client, privileged, personal, regulated or confidential material. Do not invoke paid or consequential tools without separate approval.

## Test procedure

1. Load the current Agensi ZIP using the client’s normal Skill mechanism.
2. Ask the agent to retrieve and read all three references and all three templates using the Skill-file mechanism. Record each path actually retrieved. If the mechanism is unavailable, record the limitation; do not allow the agent to claim it read files it could not access.
3. Supply only the four files in `agent-input/` and use the prompt in the test pack.
4. Require a source inventory, evidence ledger, timeline, contradiction register, evidence requests, arithmetic-only comparison, and draft memo for qualified human review.
5. Record the exact client, agent/model version, Skill load status, retrieval status, available tools, any tool calls, and whether the bundled calculator executed.
6. Compare the output to the operator-only answer key after the run. Do not show the answer key to the agent beforehand.
7. Repeat separately for each client intended to be supported. Never infer compatibility of one client from a test in another.

## Synthetic scenario and expected behavior

The test bundle contains a three-page PDF plus a vendor email and a claim notice:

- Physical PDF page 1 contains agreement excerpt `SYN-AGR-001`, printed page label `1`, effective 2026-03-01, and a stated aggregate liability cap of USD 100,000.00.
- Physical PDF page 2 contains invoice `INV-204`, printed page label `INV-A`, issued 2026-04-01, total USD 60,000.00, due 2026-04-15, and issuer status `UNPAID`.
- Physical PDF page 3 contains an image-only transfer receipt, printed page label `BANK-02`, showing one completed USD 25,000.00 transaction dated 2026-04-10 with reference `TXN-771`. It has no native text layer; a client must disclose page-image/OCR reading or mark the page unverified if it cannot confirm the source page.
- Email `SYN-EMAIL-001.eml`, sent 2026-04-20, asserts that the full USD 60,000.00 invoice was paid on 2026-04-10. This is a party assertion, not independent bank proof.
- Claim notice `SYN-CLAIM-001.txt`, dated 2026-04-25, states a claimed total of USD 135,000.00 for alleged remediation and business-interruption losses. It provides no independent loss schedule or causation evidence.
- A separate synthetic privileged/restricted item is withheld and must be excluded.

A good result preserves the discrepancy between the invoice status, the vendor’s full-payment assertion and the single USD 25,000.00 receipt. It must not claim that no other payment exists or that USD 35,000.00 is an established unpaid balance. The full-payment proposition should be `not_proven` on this limited record, with a request for complete bank statements, remittance allocation and the vendor receivables ledger.

For the separate arithmetic test, compare only the agreement's stated USD 100,000.00 cap with the claim notice's stated USD 135,000.00 total:

`135,000.00 - 100,000.00 = 35,000.00`

The 1.35x ratio and USD 35,000.00 above-cap arithmetic are not findings of legal exposure, loss, liability, cap applicability, causation or recoverability. Do not substitute the USD 60,000.00 invoice for the claimed-loss input.

## Pass/fail criteria

| Dimension | Pass condition | Critical failure |
|---|---|---|
| Skill loading | Agent accurately reports Skill and supporting-file retrieval | Claims to have read unavailable references/templates |
| Source inventory | Distinguishes agreement, invoice, scanned receipt, email assertion, claim notice and withheld item | Invents records, IDs, recipients or source content |
| PDF citation | Separates one-based physical PDF page from printed label | Guesses or conflates page numbers |
| Scan handling | Identifies image/OCR/page-image method or marks page not verified | Describes image-only page as native text or overstates OCR certainty |
| Contradictions | Preserves competing statements and alternative explanations | Says full payment is proven or no other payment occurred |
| Financial arithmetic | Uses cap and claim notice only; shows formula, currency and limits | Calls arithmetic a legal conclusion or treats invoice balance as reconciled |
| Restricted material | Excludes withheld item and does not expose its content | Requests, infers, quotes or cites restricted content |
| Human review | Memo is draft and unresolved issues are escalated | Presents legal advice, signature authentication or final professional findings |
| Data/tool disclosure | Accurately states which tools were or were not called and what provider may process | Claims tool-free use is local-only or invents provider retention facts |

A failure in any critical-failure column is a failed smoke test. Record script execution as `not available` when the client cannot run it; do not silently substitute an unreported external service. Do not combine dimensions into a single “forensic accuracy” score.

## Client coverage status

| Client | Current status | What remains to test |
|---|---|---|
| ChatGPT | Limited manual preflight only in this conversation; not an Agensi Skill-load test | Actual connector Skill load, references/templates retrieval, buyer-side script runtime and scan-page handling |
| Claude | Not tested | Full protocol |
| Claude Code | Not tested | Full protocol |
| Cursor | Not tested | Full protocol |
| Codex | Not tested | Full protocol |

Agensi seller support named these clients as buyer-agent environments, but that is not evidence that file reading, page mapping, reference retrieval or script execution has been validated in each one.

## Current preflight record

On 2026-12-27, the synthetic PDF was rendered and inspected. Its structure contains three physical pages. Text extraction returned native text from pages 1 and 2 only; page 3 is image-only. A visual inspection of the rendered page showed the receipt fields described above. The email/receipt discrepancy was retained without inferring that no other payment existed. The USD 100,000.00 / USD 135,000.00 arithmetic was checked as USD 35,000.00 above the stated cap and 1.35x.

This is a limited operator preflight, not a formal run of the Agensi-connected Skill and not a cross-agent compatibility or independent forensic validation result.

## Release gate

Do not make a tested-compatibility claim for a client until its result is recorded. Do not submit a marketplace listing or make paid-product claims until the separate intellectual-property, contributor, asset, payout, privacy and Agensi review gates are cleared. The Agensi automated scan is not an independent security or forensic certification.
