# VeriSight Competition Edition 2027 — Build Plan

**Status:** Design baseline with batch-verification update (v0.2)  
**Prepared:** 29 December 2026  
**Working branch:** `feature/competition-edition-2027`  
**Base:** `feature/local-pdf-verification-core` at `d93dc127d05fdeb608713d59114b7c8235d0707d`

## 1. Objective

Build a small, testable competition project that demonstrates one clear capability:

> An AI model may propose a claim and citation; VeriSight independently checks whether the quoted text occurs on the specified page of the exact PDF snapshot, and clearly reports when it cannot verify the citation.

The project is for technical competitions and portfolio evidence. It is **not** being developed as a startup, commercial service, marketplace product, or production legal-forensics system.

## 2. Technical foundation and current guarantees

Use the standalone `local_verify` package from the base branch as the deterministic verification core.

The current package:
- snapshots a local PDF and computes SHA-256 over the snapshot;
- extracts the PDF's existing native text layer using pypdf;
- checks exact or normalized quote occurrence on a specified physical page;
- reports whether quote evaluation was performed, the verification basis, match count, and text-offset spans;
- supports JSON/CSV output and has a standalone CLI/module entry point;
- provides `verify_pdf_quotes()` for batches of 1–100 candidates, validating all candidates against one extracted PDF snapshot and returning a shared source SHA-256. This is currently a Python API; the CLI remains single-quote only.

The current package does **not** provide OCR, visual page coordinates, semantic entailment, signature authenticity, source authenticity, fraud detection, legal conclusions, or a complete chain-of-custody service. A successful quote match means only that the string occurs in the text extracted from the identified snapshot.

The product UI and demo must preserve those boundaries in their labels and output.

## 3. Competition Edition V1 — minimum end-to-end demo

### Judge flow

1. Open the demo with a preloaded, newly authored synthetic case PDF (no Meta workshop case materials).
2. Show the PDF's SHA-256, file size, page count, parser version, and per-page extraction status.
3. Ask the AI component to propose a short list of candidate facts/citations in a strict JSON schema. Each candidate must include a claim, physical page number, and exact quotation.
4. Submit the complete candidate list once to `verify_pdf_quotes()` with the source's previously inspected SHA-256. Each candidate must include a unique `candidate_id`, physical page number, and proposed quote. The API validates 1–100 candidates and evaluates them against one extracted PDF snapshot; do not call the single-quote API repeatedly for the same document.
5. Display the result for every candidate, preserving its `candidate_id` and the common source SHA-256:
   - `exact_match` or `normalized_match`: quotation found in extracted text;
   - `not_found`: evaluated, but the quotation was not found;
   - `page_not_readable` or `source_changed`: evaluation not performed.
6. Show the extracted text and match offsets, clearly labelled as text offsets rather than visual PDF coordinates.
7. Export a JSON/CSV verification report.

The AI output is an **unverified proposal**. The deterministic verifier may confirm text occurrence or reject the citation; it must never convert a text match into a claim that the underlying fact is true.

### Sample case

Create a small synthetic document set from scratch for this project. It should include:
- statements that can be quoted exactly;
- equivalent quotes with harmless Unicode/spacing differences;
- a plausible but fabricated quotation;
- a correct quotation paired with the wrong page number;
- at least one page without a native text layer, if that test fixture can be generated and safely handled;
- a documented expected-results manifest.

Do not reuse Meta workshop fictional matter names, case PDFs, screenshots, images, or report text. Mark all generated documents prominently as synthetic.

### Proposed implementation layout

Keep new competition-specific code separate from the reusable verification package. Proposed paths (final names may change after code review):

- `competition_demo/`: UI and orchestration for the judge flow;
- `competition_demo/samples/`: newly authored synthetic PDF and expected-results manifest;
- `competition_demo/benchmark/`: fixed test cases and benchmark runner;
- `tests/test_competition_demo.py`: schema, orchestration, and result-display tests;
- `docs/COMPETITION_EDITION_2027_PLAN.md`: this scope and acceptance record.

Avoid adding OCR, SAM, signature comparison, MCP, a multi-provider abstraction, identity-provider integrations, or cloud audit infrastructure to V1.

## 4. AI integration for a Nebius entry

If the Nebius route passes the eligibility and rights gates, use a direct runtime call to Nebius Token Factory for candidate extraction (not a third-party model router). Keep the API key server-side and out of source control.

The prompt and response schema should limit the model to:
- candidate claim text;
- a physical page number;
- a verbatim quote candidate;
- a concise uncertainty note.

The deterministic PDF verifier remains the final authority on **text occurrence only**. Do not describe this as semantic verification or proof of truth.

A local/offline mode must continue to work without a model API key for development and reproducible tests. A prerecorded replay may be used to explain the UI, but it must be visibly labelled as replay and must not be represented as a live model call.

## 5. Evaluation plan

Build a fixed, labelled synthetic evaluation set before tuning the workflow. Report raw counts and rates; do not publish a single vague "forensic accuracy" score.

Minimum measures:
- correct acceptance of quotations that genuinely occur on the stated page;
- correct rejection of fabricated or absent quotations;
- wrong-page detection;
- normalized-match behaviour;
- correct non-evaluation when the page is unreadable or the source hash changes;
- end-to-end latency and failure count on the documented test machine.

If measuring AI-generated citation quality, separately report:
- the number of candidate citations produced;
- how many were present on the cited page;
- how many were absent or assigned to the wrong page;
- how many were blocked by the deterministic verifier.

Do not claim a general reduction in hallucinations from a small synthetic set. Publish the test-set construction, model/provider identifier, run date, and all failed cases.

## 6. Non-goals for V1

The first competition build will not attempt to:
- become a legal research or legal advice product;
- prove document authenticity or factual truth;
- conduct handwriting or signature authentication;
- perform OCR or visual tamper detection;
- infer intent, fraud, liability, or damages;
- support confidential, privileged, or real client documents;
- obtain customers, revenue, LOIs, pilots, marketplace sales, or investment;
- establish production readiness.

## 7. Competition fit and external gates

### DeveloperWeek 2027 — optional rehearsal / early submission

Official event page: https://www.developerweek.com/hackathon/  
The official page lists the online/in-person period as 25 January–11 February 2027, a submission deadline of 11 February at 10:00 AM Pacific Time, and judging based on progress, problem concept, and feasibility (including whether the project could become a startup/company). This is a useful demo rehearsal, but its feasibility criterion is not the central goal of this project.

### Nebius AI Builder Hackathon — primary technical target, conditional

Official rules: https://nebiusaibuilderhackathon.devpost.com/rules  
As checked on 29 December 2026, the rules list a submission deadline of 11 March 2027 at 12:00 PM Pacific Time. The submission must use Nebius AI Cloud or make a direct runtime call to Nebius Token Factory; existing projects must be significantly updated during the submission period; the code repository must be public and include an OSI-approved license at the repository root; and the demo video must be under three minutes.

The rules also require the entrant to represent that the submission is original work, solely owned by the entrant/team/organization, and does not infringe third-party rights. They allow open-source components where the entrant complies with the applicable licenses and adds an enhancement to the underlying product.

**Do not make the current mixed-source repository globally MIT/Apache licensed to satisfy this rule.** The repository contains Meta workshop-derived materials and separate VeriSight-specific material. Before an entry, assess whether a clean, separate competition repository can contain only components whose rights and licenses are clear. A repository split and a license choice are separate decisions; neither is approved by this plan.

Eligibility also requires an individual to be of the age of majority and a resident of an eligible country. The United States is listed. Because physical presence as an international student does not by itself settle the event's meaning of "resident", obtain written confirmation from the organizer/Devpost before relying on eligibility.

If the rights, repository-license, or eligibility gates cannot be cleared, skip Nebius rather than make an unsupported ownership or licensing representation.

### ICAIL 2027 — not a V1 delivery target

Official call: https://icail-vienna-2027.org/call-for-papers/  
The 28 January 2027 deadline is for original research submissions, including demonstrations. This is a different work product from a hackathon demo; do not divert V1 time to a paper unless a distinct research contribution and a defensible evaluation are ready.

## 8. Rights, release, and repository safeguards

- This branch is based on the standalone PDF verification branch, not on `main`.
- Do not merge PR #53 or PR #54 as part of this work.
- Do not change the repository-wide license, publish a package, publish a marketplace Skill, or create a new public repository without a separate decision.
- Keep API keys, private prompts, portal receipts, waiver records, and personal information out of the repository.
- Use only newly authored synthetic case materials for the judge demo.
- Keep third-party dependencies and their licenses clearly listed.
- Preserve attribution and license notices for any permitted third-party or upstream material.

## 9. Acceptance gates before a competition submission

A submission is not ready until all of the following are true:

- [ ] A fresh synthetic PDF case and expected-results manifest are committed.
- [ ] A judge can run the demo from documented instructions without using real or privileged case data.
- [ ] The demo shows at least one accepted citation and one rejected citation.
- [ ] It shows the difference between `performed` and `not_evaluated`.
- [ ] It displays snapshot SHA-256 and accurately labels text offsets.
- [ ] The full automated test suite passes; all skips and failures are explained.
- [ ] Benchmark results are reproducible and include failures, denominators, model/provider, and run date.
- [ ] A sub-three-minute English demo video shows the actual working project.
- [ ] The target competition's eligibility, platform-use, IP, repository, and license rules are satisfied.
- [ ] No submission claims OCR, visual coordinates, semantic verification, authenticity, fraud detection, or legal conclusions unless separately implemented and tested.

**Current decision (29 December 2026):** The reusable batch PDF quote-verification API is implemented on this branch in commit `61c66fad00f0c3e7575b14449620a52f910e27c4`, with a separate README correction in `2b4501ee4584164f716daf4a2ec4ba640de15ed1`. The root `tests/` suite passed 310 tests with 18 skipped before the documentation-only correction. The separate `agent/` test suite has not been re-run as part of this milestone. Competition-demo orchestration, synthetic case assets, model integration, release, repository-wide license change, PR merge, and competition submission remain subject to their respective design, rights, and eligibility gates.
