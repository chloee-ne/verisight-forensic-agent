# VeriSight AI — IP Ownership & Development Timeline

**Document status:** Public project-history register (non-legal, evidence-qualified)  
**Version:** 1.1  
**Prepared:** 29 December 2026  
**Repository:** https://github.com/chloee-ne/verisight-forensic-agent

> **Purpose and limitation.** This document records project history, founder-reported facts, public GitHub records, and release gates. It is not a legal opinion, a copyrightability determination, a title opinion, or a guarantee that every component is free of third-party rights. Legal effect of the Hackathon waiver and the rights in AI-assisted output should be reviewed by qualified counsel before commercial licensing or distribution.

> **Public-disclosure note.** This version intentionally omits personal contact details, private AI prompts/conversations, account identifiers, private correspondence, and unredacted event receipts. Such records should be retained privately with access controls, not committed to this public repository.

---

## 1. Project origin and development approach

VeriSight AI was conceived as an AI-assisted forensic and legal-audit workflow for organizing documentary evidence, examining visual signature features, quantifying contractual financial exposure, and producing traceable investigation reports.

The project maintainer reports that the original VeriSight product idea and its project-specific problem framing originated with them, and that ChatGPT was used as an AI-assisted development tool for code, documentation, and project materials.

**Important source finding:** The preserved baseline is not wholly maintainer-authored. It includes substantial starter code, documentation, tests, and fictional case materials from Meta's public `meta-models/legal-agent-workshop` repository. The baseline's own `HANDBOOK.md` instructs participants to clone that workshop repository, and its README describes building on the pre-built `agent_kit` architecture.

A Git-tree comparison found **218 exact same-path, same-blob matches** between the VeriSight root commit and upstream workshop commit `12d929d415f1ad7d31b2a7bf02c20d622efec1bb` (28 October 2026, 22:43:11 UTC). Those path matches represent **138 unique matching blob contents**, because the VeriSight tree contains repeated workshop snapshots and mirrored copies. The baseline contains 152 unique blob contents in total; 139 of those hashes occur somewhere in the examined upstream tree (including one match under a different path), while 13 baseline blob hashes have no exact content match in that upstream snapshot. This difference set is a technical comparison aid, not a count of wholly original files or a copyright determination. The matches include core `agent_kit`, agent, script, verification and test files, as well as the Northbridge v. Caldera case files and page images.

The maintainer's statement about originating the VeriSight idea should therefore be kept separate from authorship of the upstream workshop foundation and materials. The maintainer reports no additional project-specific human collaborators beyond that upstream workshop material; this has not been independently verified.

### AI-assisted development record

The project uses AI assistance as part of its development process. This record does not claim that every AI-generated line or passage is independently copyrightable, exclusive, or guaranteed not to resemble third-party material. The maintainer should privately preserve relevant development conversations, prompts, human design decisions, code review, edits, integration work, and testing evidence where practical.

Public descriptions should accurately say that VeriSight was developed with AI-assisted workflows; they should not claim that every line was written manually by the maintainer.

---

## 2. Hackathon submission and waiver record

The project was submitted to the **Meta Global AI Developer Hackathon 2026**, in the Indie Developer track and the Build for Your World theme. The submission described three main capabilities:

1. Multimodal signature-region segmentation and visual comparison using Meta SAM 3.1 and Muse Spark 1.3.
2. A tool for calculating differences between contractual liability caps and an uncapped claim scenario, based on supplied case inputs.
3. An interactive HTML dossier combining investigation evidence, checklist status, visual screening results, and financial calculations.

The demonstration matter, Northbridge v. Caldera, is described in the repository's case objective as fictional. That statement is useful provenance context but does not replace a file-by-file review of all PDFs, images, and other bundled assets.

### Waiver clauses recorded from the copy supplied by the project maintainer

The supplied Hackathon Terms & Conditions and Event Waiver contain two distinct provisions relevant to intellectual property:

**A. Submission licence**

The Submission clause says that, as between the entrant and the Organizers, the entrant retains ownership of intellectual and industrial property rights (including moral rights) in the Submission. It also grants the Organizers and specified related parties a perpetual, irrevocable, worldwide, royalty-free, non-exclusive licence to use, reproduce, adapt, modify, publish, distribute, publicly perform, create derivative works from, publicly display, and otherwise exploit the Submission for any purpose without restriction.

**B. Materials licence and confidentiality**

A separate Release of Information paragraph says the Organizers do not undertake confidentiality, non-use, or non-disclosure obligations concerning Materials shared, provided, or used in connection with the event. It describes a royalty-free, transferable, sublicensable, worldwide, perpetual, and irrevocable licence to access, use, host, cache, store, reproduce, transmit, display, publish, distribute, and modify those Materials.

**Interpretation boundary:** The Submission clause expressly describes its licence as non-exclusive. The Materials paragraph does not repeat that qualifier and uses a broad event-connection phrase. The relationship between these provisions, the boundary of covered Materials, and any effect on later improvements are legal interpretation questions. This public register does not resolve them. The supplied waiver copy should be matched against the exact version and click-through record accepted by the participant.

### What this record does and does not conclude

- The supplied Submission clause expressly says the entrant retains ownership as between entrant and Organizers.
- The waiver grants the Organizers extensive continuing rights to use the Submission.
- The separate Materials clause may cover additional material shared or used in connection with the event and warrants careful legal review.
- Participation and submission do not, on the wording supplied here, amount to an express assignment of all ownership in the entire VeriSight project to Meta.
- This register does not conclude that every post-event improvement is automatically outside the Materials clause.

Before making exclusivity promises, signing a commercial licence, or representing that a post-event component is completely unencumbered by the event licence, obtain qualified U.S. counsel's review of the exact accepted waiver and facts about what was shared during the event.

---

## 3. Preserved Hackathon baseline

The repository contains an initial root commit:

- **Commit:** `314ca05bb2679c5d9ec4ced4a7b07ca45cb96b8e`
- **Subject:** `VeriSight AI - Complete hackathon project`
- **Recorded author/committer timestamp:** 4 November 2026, 03:05:37 UTC (3 November 2026, 10:05:37 PM Eastern Standard Time).
- **Parent:** none; this is the repository's root commit.
- **Commit contents:** initial application source, documentation, tests, demonstration report, and the Northbridge v. Caldera case material.

An annotated tag was later created and pushed:

- **Tag:** `hackathon-submission-5094`
- **Target commit:** `314ca05bb2679c5d9ec4ced4a7b07ca45cb96b8e`
- **Tag object:** `a4f9f312e3f3f57d123f4da26e3c8893ae1811d2`
- **Tag meaning:** a maintainer-created preservation marker for the initial project baseline.

Links:
- [Initial project commit](https://github.com/chloee-ne/verisight-forensic-agent/commit/314ca05bb2679c5d9ec4ced4a7b07ca45cb96b8e)
- [Preserved baseline tag](https://github.com/chloee-ne/verisight-forensic-agent/tree/hackathon-submission-5094)

**Important limitation:** The tag was created after the Hackathon. It preserves a pointer to the initial root commit; it is not a portal-generated receipt, independent timestamping service, or proof that the submission portal captured that exact commit. The event portal record available to the maintainer identified the repository URL, but an immutable portal-captured commit SHA/archive and exact portal submission timestamp have not been recorded in this register.

The portal status label and Git commit timestamp are different facts. The existence of a repository commit before the stated deadline does not by itself establish when the submission portal received or captured the entry.

---

## 4. Development after the preserved baseline

GitHub history records further changes after the initial root commit, including:

| Recorded timestamp (Eastern) | Commit | Subject |
|---|---|---|
| 5 November 2026, 9:59:24 PM | `2ec1693fccbf3bfcb9879f27054faf609641b0e8` | Harden verification and add regression tests |
| 6 November 2026, 12:09:09 AM | `790224a16828e6036194d93564a9b8cdf398e48d` | Fix cross-platform setup and add environment template |
| 6 November 2026, 1:02:30 AM | `1a38793e4533cd0609b2807ee06519e5c88da58a` | Improve project README and onboarding |
| 6 November 2026, 5:31:55 PM | `d23fb56fe980b9105cebfd2c32e54562045057c9` | Harden memo verification and escalation |

These are post-deadline repository timestamps. They are useful evidence of continued development, but they do not establish what exact state the submission portal viewed, cached, or evaluated.

The project has continued to evolve after the Hackathon. The standalone Local PDF Verification 0.1.0 work is a later development effort and is tracked in [Draft PR #53](https://github.com/chloee-ne/verisight-forensic-agent/pull/53). A Draft PR is a proposal for review, not a merged release or a rights clearance.

### Recommended version labels

For accurate project communication, keep these stages distinct:

1. **Hackathon baseline:** the preserved initial commit and its associated demo materials.
2. **Post-Hackathon development:** changes recorded after the event deadline.
3. **Release candidates and future product versions:** separately reviewed packages, features, and commercial releases.

Do not represent post-deadline changes as work completed during the Hackathon unless contemporaneous evidence supports that statement.

---

## 5. Repository licence and third-party components

The repository is a mixed-component project. The maintainer's no-general-licence position applies only to original VeriSight-specific material for which the maintainer actually holds the relevant rights. It does **not** claim ownership of Meta's workshop starter code, workshop case materials, Python dependencies, or other third-party content. The companion root [`LICENSE_STATUS.md`](../LICENSE_STATUS.md) records this qualified mixed-component position.

### Meta Legal Agent Workshop source and licence chronology

- **Upstream repository:** [`meta-models/legal-agent-workshop`](https://github.com/meta-models/legal-agent-workshop).
- **Pre-licence upstream snapshot compared:** commit `12d929d415f1ad7d31b2a7bf02c20d622efec1bb`, recorded 28 October 2026 at 22:43:11 UTC.
- **VeriSight preserved root commit:** `314ca05bb2679c5d9ec4ced4a7b07ca45cb96b8e`, recorded 4 November 2026 at 03:05:37 UTC.
- **MIT licence addition upstream:** commit `389e6b1e548e4d282278fb6d33e26965c5ab5e3c`, “Add MIT license”, recorded 4 November 2026 at 16:05:50 UTC. The earlier upstream snapshot used for the exact comparison contains no `LICENSE` file.
- The current upstream repository has a root MIT licence naming Meta Platforms, Inc. and affiliates.

The MIT-licence commit post-dates the timestamp of the preserved VeriSight root commit by approximately 13 hours. This chronology **does not establish** when the workshop files were obtained, what exact repository snapshot the Hackathon portal captured, when the portal received the submission, or the legal effect and scope of the later upstream licence for earlier copies and downstream distribution. The portal timestamp and accepted materials remain separate evidence items. Do not assume the current upstream licence automatically resolves every historical or Hackathon-waiver question; qualified counsel should review the source history, relevant permissions and exact event records before redistribution or commercial licensing.

Preserve the upstream copyright and licence notices where applicable. Do not remove attribution or describe the workshop foundation as original VeriSight code. Do not represent the aggregate repository as uniformly proprietary or uniformly open source until the component-level rights review is complete.

### Other third-party dependencies

The baseline dependency manifests list `openai>=2.0,<3`. The later release-candidate manifests list `openai`, `httpx`, `cryptography`, and `boto3`; `pypdf` is now declared by the standalone Local PDF Verification package, and `setuptools` is its build backend requirement. These declarations are version ranges, not a locked dependency inventory. The workshop image-generation utilities also reference Pillow and Poppler command-line tools (`pdftoppm` and `pdfinfo`) for build-time asset generation/rendering.

Before any external release, prepare separate direct and transitive dependency inventories and licence reports for:
- the preserved Hackathon baseline; and
- the exact release candidate being distributed.

The current register does not contain a complete Software Bill of Materials (SBOM), a fully resolved transitive dependency inventory, or a finished licence-notice audit.

---

## 6. Data, documents, branding, and other assets

The baseline includes the Northbridge v. Caldera workshop case material. The case objective describes the matter and its documents as fictional; the workshop follow-up README describes seven fictional follow-up documents. This fictional status does not make the files maintainer-authored.

A baseline Git-tree inventory found 272 PDF/PNG/JPG file paths representing 80 unique content blobs: 27 PDF, 52 PNG, and one JPEG. All 80 unique asset blobs matched content in the pre-licence upstream workshop snapshot. Multiple core documents and rendered pages appear at mirrored paths in the VeriSight tree. These are repository metadata and hash-comparison findings; they are not a legal determination or a visual authenticity review.

The upstream workshop also contains the page-rendering and signature-asset utility scripts. The baseline scripts identify Poppler and Pillow as build-time tools, and the README describes the case as a workshop simulation. Any later modification or independently created asset should be separately recorded rather than grouped with the upstream files.

A private provenance register should record, for each retained or newly created asset:
- path and SHA-256;
- creator or source;
- creation method and date;
- whether it is synthetic, generated, modified, or derived;
- any applicable third-party licence or permission; and
- whether it was included in the Hackathon baseline or added later.

The same process should cover logos, icons, fonts, screenshots, video/audio, and the VeriSight name/branding. A trademark/name clearance review has not been completed by this record.

Do not place real client, privileged, confidential, personal, or restricted evidence into public examples without documented authority and safeguards. The current public register deliberately omits private source files, private AI conversations, and non-public records.

---

## 7. Current release posture

| Item | Current recorded position |
|---|---|
| Repository visibility | Public |
| Maintainer-authored VeriSight material | No general open-source licence granted by the maintainer; rights and scope still require review |
| Meta workshop foundation and case assets | Identified in the baseline by exact path/blob comparison; current upstream repo has MIT, with historical timing/scope questions open |
| Aggregate repository rights status | Mixed components; not accurately described by one blanket proprietary or open-source label yet |
| Hackathon baseline | Preserved by annotated tag `hackathon-submission-5094` |
| Local PDF Verification 0.1.0 | Later development proposal in Draft PR #53 |
| Full dependency/SBOM audit | Open |
| Per-file asset provenance audit | Open |
| Legal review of upstream licence chronology and event waiver | Open |
| Commercial distribution approval | Not established by this register |

Until these gates are closed:
- Do not add an open-source licence by default or automation.
- Do not publish a package to a public package index or marketplace.
- Do not sell, sublicense, or redistribute a release to customers or other third parties.
- Do not promise a customer exclusive rights that may conflict with the Hackathon grants.
- Keep release candidates clearly labelled and limited to authorized internal review.

These are interim risk controls, not a determination that commercial distribution is permanently prohibited.

---

## 8. Outstanding evidence and release checklist

### Hackathon submission records
- [ ] Retain the original submission receipt or portal export with submission timestamp and status history.
- [ ] Determine whether the portal captured an archive, repository snapshot, branch, or only a live repository URL.
- [ ] Retain evidence of acceptance and the exact waiver/Official Rules version accepted.
- [ ] Preserve the original demo video file and upload record, not only a mutable video URL.
- [ ] Record what code, slides, prompts, demos, or other Materials were shared in Discord, workshops, office hours, or event channels.

### Authorship and AI-assisted development
- [ ] Privately preserve relevant AI development conversations and prompts.
- [ ] Record human contributions such as problem framing, architecture decisions, selection, editing, integration, debugging, testing, and approval.
- [ ] Identify any generated content copied into the project without substantial review or modification.
- [ ] Avoid claiming that AI output is necessarily unique, exclusive, or copyright-protected.

### Dependencies and assets
- [ ] Resolve the licensing and notice requirements for the Meta Legal Agent Workshop starter material, including the pre-licence snapshot and later MIT-licence commit.
- [ ] Generate an SBOM and direct/transitive dependency licence report for the baseline and current release separately.
- [ ] Keep required third-party notices and comply with dependency licences.
- [ ] Complete a per-file provenance register for PDFs, images, fonts, icons, logos, screenshots, audio, video, and other assets.
- [ ] Verify the origin, upstream match, modification history, and synthetic status of the demonstration-case files.
- [ ] Review applicable Meta model, API, credit, and output terms for the event build and later releases.
- [ ] Review VeriSight name and branding availability.

### Legal and commercial readiness
- [ ] Obtain qualified U.S. IP counsel review of the separate Submission and Materials grants in the accepted Hackathon waiver.
- [ ] Ask counsel to assess whether post-event code or materials fall within the event-related Materials clause based on actual sharing/use.
- [ ] Check any applicable school, employer, competition, grant, or institutional policy.
- [ ] Choose a deliberate distribution model only after rights review: proprietary, open-source, dual-licensing, or private deployment.
- [ ] Update the repository rights notice only after a documented rights-holder decision.

---

## 9. Safe external project description

Until the open checks are complete, a cautious description is:

> VeriSight AI is an AI-assisted forensic and legal-audit project conceived by its maintainer and developed with AI-assisted engineering workflows on top of starter code and fictional case materials from Meta's Legal Agent Workshop, with project-specific additions and later development. An initial version was submitted to the Meta Global AI Developer Hackathon in 2026. The maintainer's ownership of original contributions should be distinguished from rights in upstream workshop content and other third-party components. The supplied Hackathon waiver separately grants broad continuing rights over the Submission and addresses event-related Materials; its scope requires legal review. The repository is public for project visibility and does not grant a single blanket licence to every component.

Avoid unsupported statements such as:
- “Meta owns all of VeriSight.”
- “Meta has no rights to use any VeriSight material.”
- “The maintainer has exclusive copyright in every AI-generated line.”
- “All content is guaranteed original and free of third-party rights.”
- “The preserved tag proves the event portal received that exact commit.”
- “VeriSight is open source because its repository is public.”
- “All post-event improvements are conclusively outside the event Materials licence.”

---

## 10. Source index

### Project and GitHub records
1. [Initial project commit](https://github.com/chloee-ne/verisight-forensic-agent/commit/314ca05bb2679c5d9ec4ced4a7b07ca45cb96b8e)
2. [Preserved baseline tag](https://github.com/chloee-ne/verisight-forensic-agent/tree/hackathon-submission-5094)
3. [Repository rights status](../LICENSE_STATUS.md)
4. [IP and Agensi launch decision](COMMERCIAL_IP_AND_AGENSI_LAUNCH_DECISION.md)
5. [Local PDF Verification Draft PR #53](https://github.com/chloee-ne/verisight-forensic-agent/pull/53)
6. [Meta Legal Agent Workshop repository](https://github.com/meta-models/legal-agent-workshop)
7. [Upstream pre-licence workshop snapshot](https://github.com/meta-models/legal-agent-workshop/commit/12d929d415f1ad7d31b2a7bf02c20d622efec1bb)
8. [Upstream MIT-licence addition commit](https://github.com/meta-models/legal-agent-workshop/commit/389e6b1e548e4d282278fb6d33e26965c5ab5e3c)

### Event materials
- Meta Global AI Developer Hackathon Participant Guide, supplied by the project maintainer.
- Hackathon Terms & Conditions / Official Rules and Event Waiver, supplied by the project maintainer. The copy supplied shows the date 25 October 2026; the click-through acceptance record has not been independently authenticated in this register.
- Hackathon submission portal record and demo description, supplied by the project maintainer.

---

## 11. Change log

| Version | Date | Change |
|---|---|---|
| 1.0 | 29 December 2026 | Public-safe register prepared from the reviewed draft; removed personal contact details and private record references; retained evidence qualifications and open legal/IP gates. |
| 1.1 | 29 December 2026 | Added Git-tree comparison against the Meta Legal Agent Workshop's pre-licence snapshot, identified upstream case assets and code, and clarified the MIT-licence chronology and mixed-component rights status. |

**Maintenance rule:** Update this document only when new evidence is available. Keep private receipts, AI conversation exports, personal identifiers, and detailed asset-origin records in a controlled private archive. Do not use this public document as a substitute for the complete internal evidence file.
