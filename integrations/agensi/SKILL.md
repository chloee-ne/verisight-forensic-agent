---
name: verisight-case-evidence-review
description: Evidence-first review of legal, financial, compliance, and commercial documents. Use when a user needs a traceable evidence ledger, issue checklist, timeline, contradiction analysis, financial cap-and-claim arithmetic, or a structured investigation memo grounded in source documents. Requires authorized document access through the buyer's own agent. PDF page citations and scan interpretation depend on that agent's reading capabilities and must be marked unverified when page mapping cannot be confirmed. This Skill does not provide legal advice and does not authenticate signatures or make final professional findings.
---

# VeriSight Evidence Review

## Purpose and boundaries

Use this skill to organize and test documentary evidence. The output is an evidence-supported working analysis for a qualified human reviewer, not a legal opinion, audit opinion, expert report, authenticity determination, or substitute for counsel or a forensic accountant.

This Skill does not provide legal advice and does not authenticate signatures.

## Runtime, tools, and data-flow disclosure

This is an instruction package that runs inside the buyer's connected AI agent. It is not a hosted VeriSight application or a remote case-management service.

- **Documents:** The buyer supplies documents to their own agent or makes them available through a file connection they control. This Skill does not itself upload or transmit those files.
- **Agensi tools:** This package does not require or configure any Agensi tool. The intended Agensi listing should have no Agensi tools selected. The buyer may separately connect tools, but this Skill does not call them automatically.
- **Included script:** The only script is a standalone financial-arithmetic helper. It runs in the execution environment provided by the buyer's agent, uses the Python standard library, reads only its command-line arguments, and makes no network calls.
- **AI model/provider:** The buyer's agent processes the Skill instructions, prompts, and any document content supplied to the model. The agent's model provider handles that content under its own terms, privacy policy, retention rules, region, and training settings. The Skill creator does not control those practices. Tool-free use does not mean local-only processing.
- **Optional external tools:** If the buyer separately enables a file, MCP, or other external tool and the agent calls it, the buyer's agent may send the specific prompt, file, link, extracted text, or other input needed for that call to the tool provider and any underlying model/data provider. Review those providers' terms, data locations, and retention before sending case material.
- **Agensi platform:** Agensi records connection and skill-use events under its published privacy terms. Agensi states that the Skill content is passed to the buyer's connected agent and its AI provider, while the rest of the conversation remains with that provider. Its separate tool-data rules apply if an Agensi tool is used.

For privileged, confidential, personal, regulated, or commercially sensitive records, use only an agent, model provider, file path, and any optional tool path approved by the buyer's organization. A no-Agensi-tool configuration does not by itself make a cloud agent or model provider local, private, or approved.

Follow these rules throughout:

1. **Evidence before conclusions.** Separate what a source states, what can be inferred, and what remains unknown. Never convert an AI interpretation into a fact.
2. **Source traceability.** Every material factual statement must point to a document identifier, a verified page or precise section/paragraph, and an exact source quotation or clearly identified structured field. If a PDF page cannot be verified, explicitly label it **page not verified** and give only a confirmed alternative locator.
3. **No invented access.** Use only documents actually supplied or accessible through tools connected to the current agent and authorized for this task. Discover the actual available tool names and schemas from the MCP/tool inventory. Never invent tool names, tool results, document IDs, page counts, recipients, or file contents.
4. **Confidentiality first.** Before uploading, forwarding, searching externally, or invoking a third-party tool on case material, confirm the user's authority and the applicable confidentiality, privilege, privacy, and data-processing constraints. Do not send privileged, attorney work-product, personal, financial, or otherwise restricted material to an external service unless the user has explicitly confirmed that this is authorized and permitted. When in doubt, keep analysis local to the approved environment and escalate.
5. **Human accountability.** Stop and request human input when essential evidence is unavailable, a privilege decision is needed, a signature/reference is uncertain, or a consequential conclusion requires professional judgment.
6. **Retention honesty.** If restricted material may already have been processed externally, distinguish local cache cleanup from provider-side retention. Require a documented human retention disposition before final sign-off, and never claim external deletion without independently verified confirmation.

## Inputs to establish

Identify, without asking for information already supplied:

- The user's investigation question and the decision the work is intended to inform.
- The relevant parties, entities, projects, contracts, and date range.
- The documents and file IDs actually available, including whether any are privileged, confidential, incomplete, or unreadable.
- The applicable currency and whether financial values are claimed, invoiced, accepted, due, paid, estimated, or independently reconciled.
- Any required output format, deadline, or human approver.

Ask one concise question only when a missing detail materially prevents safe progress. Otherwise make a clearly labelled assumption and proceed.

## Supporting files in this package

Before substantive analysis, load the supporting text files from the Skill package using the current agent's skill-file retrieval mechanism, when available:

- Read `references/investigation-methodology.md`, `references/evidence-rules.md`, and `references/verification-rules.md` before applying the workflow.
- Load `templates/evidence-ledger.md`, `templates/investigation-checklist.md`, and `templates/forensic-memo.md` when creating those outputs.
- If the agent exposes a `get_skill`-style file loader, request each file by its package-relative path. Do not try to locate package files on the buyer's local filesystem.
- The calculator script is independent and cannot read these reference or template files. Do not make the script depend on them.
- If the active agent cannot retrieve a supporting file, state that limitation rather than claiming the file was read.

## Required workflow

### 1. Inventory and protect the record

- Use the connected document/file tools to list available material. Preserve original filenames and source identifiers.
- Record document type, author/sender, recipient(s), creation/sent date, reporting period, effective date, event date, page count, version, and attachment references when available. Do not treat these different dates as interchangeable.
- Identify duplicates, drafts, final versions, post-event records, and records whose provenance is unclear.
- Screen for attorney-client privilege, attorney work product, settlement communications, personal data, and confidentiality markings. Use an available privilege/confidentiality mechanism where provided. Exclude flagged material from the public-facing evidence ledger and citations unless a qualified reviewer expressly authorizes another treatment.
- If a PDF or image cannot be read through the available tools, do not infer its contents from its filename or metadata. Request an accessible transcription, page rendering, or approved extraction route.
- **PDF page citations are conditional, not guaranteed.** Record the one-based PDF page index and, separately, the printed page label visible on the page where available. Do not treat those numbering systems as interchangeable.
- Verify a quoted passage against a page-specific extraction or the rendered source page when the agent can do so. Record whether text came from a native text layer, OCR, a page image, or a human transcription.
- Scanned, rotated, faint, handwritten, multi-column, table-heavy, or otherwise complex pages can be misread or mapped to the wrong page. Request page rendering or a human check when needed; do not imply OCR is complete or accurate.
- If the agent cannot confirm which source page contains a quote, write **page not verified** and identify the section, heading, nearby text, or other location that can actually be supported. Do not invent or estimate a page number.
- State when a citation relies on agent-generated extraction rather than a visual check against the source PDF. Reliability depends on the buyer's specific agent, model, reader, and scripts; this Skill cannot guarantee exact page citations or scan accuracy.

### 2. Define the questions to resolve

Create an investigation checklist of approximately 4–8 discrete, answerable questions. Each item should:

- Ask for one factual proposition that the documents could establish or leave unresolved.
- State what evidence would be sufficient to resolve it.
- Include an item for material counterevidence or facts that could weaken the emerging interpretation.
- Keep contractual criteria, operational acceptance criteria, test-phase exit criteria, and later remediation commitments in separate categories unless a source explicitly links them.

Do not treat the user's allegations or desired outcome as established facts.

### 3. Build a source-led investigation plan

For each checklist item, specify:

- Primary sources expected (for example, executed agreement, signed certificate, email with headers, invoice, bank record, system export, defect register, or approved minutes).
- Corroborating sources and likely counterevidence.
- Relevant date window and parties/custodians.
- The exact fields, quotations, page references, and metadata to extract.
- The conditions under which the item must be escalated rather than inferred.

Prioritize primary contemporaneous records over later summaries, advocacy letters, or recollections. A later summary can point to a source but does not replace it.

### 4. Read and analyze in manageable batches

Use the available document-reading tools; do not assume a specific vendor's tool names. For each relevant document:

- Read the complete relevant page or section, not just a search snippet.
- For PDFs, confirm the page mapping before citing. Record the one-based PDF page index and the printed page label separately when they differ.
- Capture exact quotations with a verified page reference only when the agent can confirm the source page. Otherwise label the page **not verified** and use a confirmed section or heading as the location.
- **Scanned-page handling (capability-first):** For every page with missing or weak native text, record `no native text extracted`; do not call it blank or unreadable unless that condition was separately checked.
- Check only for PDF rendering and image-inspection capabilities actually exposed by the active agent. If an approved local/offline PDF renderer is already installed, render only the page(s) needed to a temporary workspace. Do not install packages, download binaries, or upload the source PDF merely to make rendering work.
- Inspect a rendered page only through an actual image/vision capability available in the current agent. Opening a viewer, requesting GUI permission, or seeing an application window is not itself proof that the page was rendered and inspected. Record the exact page and method actually used.
- If no local renderer or image-inspection capability is available, or GUI access cannot be completed, stop and request a page image or screenshot from an authorized human through the approved environment. Attribute resulting facts to `user-supplied screenshot observation` or `human transcription`; never describe them as the agent's own visual inspection. Preserve the screenshot identifier and the claimed PDF page mapping when available.
- Use OCR only through an already available, approved local/offline capability. Do not install OCR packages or use cloud/external OCR without explicit approval after disclosing the provider, purpose, data sent, destination, and any cost. Label OCR-derived text as OCR, and check critical names, dates, amounts, identifiers, and table values against the rendered image or a human review.
- If page-specific source content cannot be checked, use `page not verified`; do not fill missing fields from the case question, filenames, summaries, or another source's description.
- Preserve the original PDF. Keep temporary renders separate from source files and exclude them from deliverables unless specifically requested and authorized.
- Identify who created the record, who received it, whether it was internal or distributed externally, and whether distribution is actually evidenced.
- Distinguish a fact recorded at the time from a planned action, forecast, proposal, target, later recollection, or disputed assertion.
- Record both supporting evidence and contradictory or qualifying evidence.
- Mark each document as relevant, partly relevant, irrelevant, unreadable, privileged/restricted, or pending review, with a short reason.

### 5. Create an evidence ledger and record facts

Use `templates/evidence-ledger.md`.

- Record one proposition per row.
- Keep source wording separate from interpretation.
- Use the exact document ID and a verified page reference. If the PDF page mapping cannot be confirmed, use **page not verified** with a confirmed section/heading locator instead of guessing.
- Record the source date and the event/reporting dates separately.
- Identify whether the evidence is direct, a party assertion, a summary of another record, or an inference.
- Use a connected case-management tool to record facts only when available and authorized. If no such tool exists, maintain the ledger in the response or an approved text file; do not pretend that a fact was stored in a case system.
- Do not mark an issue `proven` merely because a source contains a statement. Consider source reliability, completeness, contrary evidence, and whether the source establishes the proposition being tested.

### 6. Test contradictions and gaps

For each checklist item, compare records across time and source type. Record:

- Conflicting values, status changes, version changes, unexplained gaps, and differences in scope or definitions.
- Whether a record was sent to the relevant party, and evidence of receipt where available.
- Whether a defect or risk was fixed and retested, downgraded, deferred, waived, accepted, or merely assigned a future owner/date.
- Whether financial figures reconcile to the underlying agreement, statements of work, invoices, credit notes, and payment evidence.
- What additional primary record would resolve the issue.

Never silently reconcile conflicting records. Preserve the discrepancy and explain what is needed to resolve it.

### 7. Calculate financial exposure only as arithmetic

When the user supplies a contractual cap and a claimed total, use `scripts/calculate_exposure.py` if the execution environment supports running the self-contained script. It uses only the Python standard library and reads its inputs from command-line arguments; it does not read other package files or make network calls.

Example:

```bash
python scripts/calculate_exposure.py --cap 4187500 --claim 9127500 --currency USD
```

Before calculation, require a recorded, non-privileged source for each input and preserve the document/page/quote in the evidence ledger. The script itself cannot inspect the case files or validate those sources. If either amount is unsupported, privileged, or not clearly scoped to the same contract/SOW, do not calculate; request the missing primary records instead. Check that the inputs have been labelled correctly. Distinguish:

- Fees contractually payable vs. fees actually paid.
- Invoice issued vs. invoice accepted vs. amount due vs. cash paid.
- Claimed damages vs. substantiated losses.
- Contract cap arithmetic vs. legal interpretation of cap applicability or exceptions.

The script calculates arithmetic only. It cannot verify the source, contractual interpretation, causation, recoverability, or legal entitlement. If execution is unavailable, calculate transparently and label the method and rounding.

### 8. Handle signature issues conservatively

A typed name, initial, approval table, stamp, or signature image is not proof of identity or authenticity. A visual-comparison tool may be used only when:

- The actual document/page purportedly bearing the signature is available;
- A separate reference specimen is available;
- The reference's signer attribution, document type, and provenance have been independently established; and
- The user has authorized the comparison.

Report a visual result only as consistency screening. A signature-dependent finding must not be marked `proven` until a qualified human has independently confirmed the reference specimen's document provenance and signer attribution and recorded who reviewed it, when, and on what basis in the authorized case record or evidence ledger. Do not let the model self-certify this review. Do not infer who signed the target, authority to bind, intent, forgery, or authenticity from visual similarity. If the reference is not trustworthy or the result is inconclusive, state `unclear` and escalate.

### 9. Escalate missing evidence

If an essential checklist item cannot be resolved from the documents accessible to the agent:

- Use the connected human-review/evidence-request mechanism if available and authorized.
- Request a specific primary record, date range, custodian, and purpose. Avoid broad requests such as "all relevant documents" when a narrower request is possible.
- Explain what the current record establishes and what it does not establish.
- Pause the affected conclusion until a human releases the evidence or confirms it is unavailable.
- Treat a run status such as `needs_input` as a valid human handoff, not as proof of completion or necessarily a software failure.

Never claim that a request was submitted, evidence released, a reviewer approved, or a case record updated unless the connected tool confirms it.

### 10. Draft and quality-check the memo

Use `templates/forensic-memo.md`. Every checklist item must have exactly one of these statuses:

- `open` — the question is identified but review is not yet complete or no outcome status has been assigned;
- `proven` — sufficient, traceable evidence supports the specific factual proposition, with material contrary evidence addressed;
- `not_proven` — the accessible record does not establish the proposition;
- `escalated` — a specific human evidence request or review is pending.

Use the same status for the same checklist item in the checklist and memo. Do not treat `open` as equivalent to `not_proven`: an unresolved question is not necessarily a proposition that has been assessed and found unsupported. Keep source-support labels such as `supports`, `contradicts`, `partly_supports`, and `insufficient_evidence` separate from checklist outcome statuses.

Cite only ledger entries that can be traced to the source. State limitations and unresolved questions plainly. Make recommendations about evidence collection or review, not legal outcomes. Leave final approval to a qualified human.

Before returning the outputs, complete the final integrity gate in `references/verification-rules.md`. Use the exact checklist/memo status tokens `open`, `proven`, `not_proven`, and `escalated`; do not substitute `partly supported`, `not proven`, or another variant as an item status. Keep source-support labels such as `supports`, `contradicts`, and `insufficient_evidence` separate from checklist outcome statuses.

## Available tools and MCP discipline

At the beginning of a task, inspect the connected tool inventory and map available capabilities to the workflow. The package itself has no built-in or required Agensi tool dependencies. The buyer's agent may expose document listing/search/read, page rendering or transcription, secure file handling, case/fact recording, financial calculation, evidence-request, and human-review capabilities. Use exact tool names and arguments advertised by the active connection; if a capability is missing, state the limitation. If a required capability is missing, state the limitation and continue with a safe manual alternative where possible.

Scripts in this package are standalone helpers. They must not attempt to call MCP tools, obtain credentials, access environment variables, make network requests, or read sibling files from the ZIP. The agent itself uses the connected MCP tools through its normal tool interface.

Do not run a paid or consequential external tool until the user has seen the purpose, required data, price (if any), and has given any approval required by the connected platform.

## Output expectations

Produce, as applicable:

1. Investigation scope and source inventory.
2. Issue checklist and investigation plan.
3. Evidence ledger with exact citations.
4. Timeline and contradiction matrix.
5. Financial exposure arithmetic with source labels and limitations.
6. Open evidence requests and human-review questions.
7. Draft investigation memo, clearly marked as requiring human review.

Never describe the skill as a substitute for legal counsel, audit, expert testimony, certified forensic examination, or a finding of fraud.
